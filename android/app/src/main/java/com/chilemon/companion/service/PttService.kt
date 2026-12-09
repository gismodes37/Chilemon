package com.chilemon.companion.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Binder
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.chilemon.companion.R
import com.chilemon.companion.audio.AudioEngine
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
        fun onStatus(text: String)

        /** Node links the bridge last observed (empty = nothing linked). */
        fun onLinks(links: List<String>)

        /** True while the WebSocket to the bridge is open. */
        fun onConnection(connected: Boolean)
    }

    private val binder = LocalBinder()
    private var client: BridgeClient? = null
    private var audio: AudioEngine? = null
    private var callback: StatusCallback? = null

    @Volatile
    private var connected = false

    override fun onBind(intent: Intent?): IBinder = binder

    override fun onCreate() {
        super.onCreate()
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

    private fun connect(url: String) {
        connected = false
        callback?.onConnection(false)
        audio?.stop()
        client?.close()

        val engine = AudioEngine(this) { hex -> client?.sendAudioTx(hex) }
        audio = engine
        client = BridgeClient(this).also { it.connect(url) }
        notifyStatus(getString(R.string.status_connecting))
    }

    fun pttDown() {
        if (!connected) {
            notifyStatus(getString(R.string.status_not_connected))
            return
        }
        client?.pttKey()
        audio?.setTransmitting(true)
        notifyStatus(getString(R.string.status_tx))
    }

    fun pttUp() {
        client?.pttUnkey()
        audio?.setTransmitting(false)
        notifyStatus(getString(R.string.status_connected))
    }

    /**
     * Asks the bridge to link or unlink [node]. Returns false when there is no
     * connection to carry the request.
     */
    fun link(action: String, node: String): Boolean {
        val current = client
        if (current == null || !connected) {
            notifyStatus(getString(R.string.status_not_connected))
            return false
        }
        return current.sendLink(action, node)
    }

    fun disconnect() {
        connected = false
        callback?.onConnection(false)
        audio?.stop()
        audio = null
        client?.close()
        client = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    // -- BridgeClient.Listener --

    override fun onOpen() {
        connected = true
        callback?.onConnection(true)
        val audioOk = audio?.start() ?: false
        notifyStatus(
            getString(if (audioOk) R.string.status_connected else R.string.status_audio_unavailable)
        )
        // Learn the links the bridge already has; status broadcasts keep them fresh.
        client?.sendLink("status", "")
    }

    override fun onClosed(code: Int, reason: String) {
        connected = false
        callback?.onConnection(false)
        audio?.stop()
        notifyStatus(getString(R.string.status_closed, code))
    }

    override fun onFailure(t: Throwable) {
        connected = false
        callback?.onConnection(false)
        audio?.stop()
        notifyStatus(getString(R.string.status_error, t.message ?: t.javaClass.simpleName))
    }

    override fun onMessage(text: String) {
        when (val message = BridgeMessage.parse(text)) {
            is BridgeMessage.Audio -> audio?.playFrame(message.data)

            is BridgeMessage.Status -> callback?.onLinks(message.links)

            is BridgeMessage.LinkResult -> {
                callback?.onLinks(message.links)
                when {
                    // A status probe is bookkeeping, not operator feedback.
                    message.action == "status" -> Unit
                    message.ok && message.action == "connect" ->
                        notifyStatus(getString(R.string.link_result_ok, message.node))
                    message.ok ->
                        notifyStatus(getString(R.string.link_result_off, message.node))
                    else -> notifyStatus(
                        getString(R.string.link_result_failed, message.error ?: message.node)
                    )
                }
            }

            BridgeMessage.Pong -> notifyStatus(getString(R.string.status_connected))

            is BridgeMessage.Unknown -> Unit
        }
    }

    private fun notifyStatus(text: String) {
        callback?.onStatus(text)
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

    private fun startForegroundWithMic() {
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.notif_text))
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setOngoing(true)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIF_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            )
        } else {
            startForeground(NOTIF_ID, notification)
        }
    }

    override fun onDestroy() {
        disconnect()
        super.onDestroy()
    }

    companion object {
        const val ACTION_CONNECT = "com.chilemon.companion.CONNECT"
        const val ACTION_STOP = "com.chilemon.companion.STOP"
        const val EXTRA_URL = "url"
        private const val CHANNEL_ID = "ptt"
        private const val NOTIF_ID = 1001
    }
}
