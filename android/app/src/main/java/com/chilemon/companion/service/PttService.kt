package com.chilemon.companion.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.os.Binder
import android.os.Build
import android.os.IBinder
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.app.NotificationCompat
import com.chilemon.companion.R
import com.chilemon.companion.audio.AudioEngine
import com.chilemon.companion.audio.AudioOutput
import com.chilemon.companion.net.BridgeClient
import com.chilemon.companion.net.BridgeMessage

/**
 * Foreground service (type microphone) that owns the WebSocket client and the
 * audio engine, so radio audio keeps running with the screen off.
 *
 * The Activity starts it with ACTION_CONNECT + EXTRA_URL and binds to drive
 * PTT and receive status updates.
 */
class PttService : Service(), BridgeClient.Listener {

    inner class LocalBinder : Binder() {
        fun service(): PttService = this@PttService
    }

    interface StatusCallback {
        /** Free-text feedback about the last link request; null clears it. */
        fun onLinkMessage(text: String?)

        /** Node links the bridge last observed (empty = nothing linked). */
        fun onLinks(links: List<String>)

        /** True while the WebSocket to the bridge is open. */
        fun onConnection(connected: Boolean)

        /** Why the session is not usable: network error, closed socket or no audio. */
        fun onProblem(problem: Problem, detail: String?)

        /** True while Asterisk holds the audio call; without it nothing goes on air. */
        fun onCall(inCall: Boolean)

        /** Meter level, 0..1. Called from audio threads. */
        fun onLevel(level: Float)

        /** The audio moved to another output, or the outputs on offer changed. */
        fun onOutput()
    }

    enum class Problem { NETWORK, AUDIO }

    private val binder = LocalBinder()
    private var client: BridgeClient? = null
    private var audio: AudioEngine? = null
    private var callback: StatusCallback? = null

    private var inForeground = false

    @Volatile
    private var connected = false

    @Volatile
    private var inCall = false

    @Volatile
    private var links: List<String> = emptyList()

    override fun onBind(intent: Intent?): IBinder = binder

    override fun onCreate() {
        super.onCreate()
        running = true
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_CONNECT -> {
                startForegroundWithMic()
                intent.getStringExtra(EXTRA_URL)?.let { connect(it) }
            }
            ACTION_STOP -> disconnect()
        }
        return START_NOT_STICKY
    }

    fun setStatusCallback(cb: StatusCallback?) {
        callback = cb
    }

    fun isConnected(): Boolean = connected

    fun isInCall(): Boolean = inCall

    fun currentLinks(): List<String> = links

    /** Outputs the operator can pick; empty without audio or where Android decides. */
    fun outputs(): List<AudioOutput> = audio?.outputs().orEmpty()

    fun output(): AudioOutput = audio?.output() ?: AudioOutput.SPEAKER

    /** Where the audio really goes, for support; empty without audio. */
    fun audioDiagnosis(): String = audio?.diagnosis().orEmpty()

    fun chooseOutput(output: AudioOutput) {
        val engine = audio ?: return
        if (!engine.chooseOutput(output)) return
        prefs().edit().putString(PREF_OUTPUT, engine.preferredOutput().name).apply()
    }

    private fun prefs() = getSharedPreferences("companion", MODE_PRIVATE)

    private fun savedOutput(): AudioOutput {
        val name = prefs().getString(PREF_OUTPUT, null)
        return AudioOutput.values().firstOrNull { it.name == name } ?: AudioOutput.SPEAKER
    }

    private fun connect(url: String) {
        markClosed()
        audio?.stop()
        client?.close()

        val engine = AudioEngine(
            this,
            savedOutput(),
            onTx = { hex -> client?.sendAudioTx(hex) },
            onLevel = { level -> callback?.onLevel(level) },
            onOutput = { callback?.onOutput() }
        )
        audio = engine
        client = BridgeClient(this).also { it.connect(url) }
    }

    /** Keys the radio. Returns false, keying nothing, when there is no call to carry it. */
    fun pttDown(): Boolean {
        if (!connected || !inCall) return false
        client?.pttKey()
        audio?.setTransmitting(true)
        return true
    }

    fun pttUp() {
        client?.pttUnkey()
        audio?.setTransmitting(false)
    }

    /**
     * Asks the bridge to link or unlink [node]. Returns false when there is no
     * connection to carry the request.
     */
    fun link(action: String, node: String): Boolean {
        val current = client
        if (current == null || !connected) return false
        return current.sendLink(action, node)
    }

    fun disconnect() {
        markClosed()
        audio?.stop()
        audio = null
        client?.close()
        client = null
        inForeground = false
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun markClosed() {
        connected = false
        inCall = false
        links = emptyList()
        callback?.onConnection(false)
    }

    // -- BridgeClient.Listener --

    override fun onOpen() {
        connected = true
        callback?.onConnection(true)
        if (audio?.start() != true) callback?.onProblem(Problem.AUDIO, null)
        // Learn the links the bridge already has; status broadcasts keep them fresh.
        client?.sendLink("status", "")
    }

    override fun onClosed(code: Int, reason: String) {
        markClosed()
        audio?.stop()
        callback?.onProblem(Problem.NETWORK, text(R.string.error_cierre, code))
    }

    override fun onFailure(t: Throwable) {
        markClosed()
        audio?.stop()
        callback?.onProblem(Problem.NETWORK, t.message ?: t.javaClass.simpleName)
    }

    override fun onMessage(text: String) {
        when (val message = BridgeMessage.parse(text)) {
            is BridgeMessage.Audio -> audio?.playFrame(message.data)

            is BridgeMessage.Status -> {
                updateLinks(message.links)
                if (message.inCall != inCall) {
                    inCall = message.inCall
                    callback?.onCall(inCall)
                }
            }

            is BridgeMessage.LinkResult -> {
                updateLinks(message.links)
                // A status probe is bookkeeping, not operator feedback.
                if (message.action != "status") {
                    callback?.onLinkMessage(
                        if (message.ok) null
                        else text(R.string.nodo_fallo, message.error ?: message.node)
                    )
                }
            }

            BridgeMessage.Pong -> Unit

            is BridgeMessage.Unknown -> Unit
        }
    }

    private fun updateLinks(observed: List<String>) {
        links = observed
        callback?.onLinks(observed)
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "PTT",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    /**
     * Text in the language chosen in the app. Before Android 13 only activities
     * get it by themselves; a service would answer in the phone's language.
     */
    private fun text(id: Int, vararg args: Any): String {
        if (Build.VERSION.SDK_INT >= 33) return getString(id, *args)
        val locale = AppCompatDelegate.getApplicationLocales().get(0)
            ?: return getString(id, *args)
        val config = Configuration(resources.configuration).apply { setLocale(locale) }
        return createConfigurationContext(config).getString(id, *args)
    }

    private fun buildNotification(): Notification =
        NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(text(R.string.notif_text))
            .setSmallIcon(R.drawable.ic_notificacion)
            .setOngoing(true)
            .build()

    /** Rewrites the ongoing notification after a language change. */
    fun refreshNotification() {
        if (!inForeground) return
        getSystemService(NotificationManager::class.java).notify(NOTIF_ID, buildNotification())
    }

    private fun startForegroundWithMic() {
        val notification = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIF_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            )
        } else {
            startForeground(NOTIF_ID, notification)
        }
        inForeground = true
    }

    override fun onDestroy() {
        disconnect()
        running = false
        super.onDestroy()
    }

    companion object {
        const val ACTION_CONNECT = "com.chilemon.companion.CONNECT"
        const val ACTION_STOP = "com.chilemon.companion.STOP"
        const val EXTRA_URL = "url"

        /** True while the service lives, so a reopened screen joins it instead of redialing. */
        @Volatile
        var running = false
            private set

        private const val PREF_OUTPUT = "output"
        private const val CHANNEL_ID = "ptt"
        private const val NOTIF_ID = 1001
    }
}
