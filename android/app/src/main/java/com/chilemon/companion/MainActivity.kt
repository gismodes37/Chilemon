package com.chilemon.companion

import android.Manifest
import android.annotation.SuppressLint
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.MotionEvent
import android.content.pm.PackageInfo
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.widget.doAfterTextChanged
import com.chilemon.companion.pairing.PairingUri
import com.chilemon.companion.service.PttService
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanIntentResult
import com.journeyapps.barcodescanner.ScanOptions
import java.net.URLEncoder

class MainActivity : AppCompatActivity(), PttService.StatusCallback {

    private var service: PttService? = null
    private var bound = false

    /** True while the walkie-talkie is keyed, so we never leave the radio transmitting. */
    private var pttActive = false

    private lateinit var statusText: TextView
    private lateinit var hostInput: EditText
    private lateinit var tokenInput: EditText
    private lateinit var nodeInput: EditText
    private lateinit var connectButton: Button
    private lateinit var linkButton: Button
    private lateinit var linkText: TextView
    private lateinit var versionText: TextView

    /** Links the bridge reported; the button follows what was actually observed. */
    private var linkedNodes: List<String> = emptyList()

    /** True while the WebSocket to the bridge is open (from the service). */
    private var bridgeConnected = false

    private val prefs by lazy { getSharedPreferences(PREFS, MODE_PRIVATE) }

    private val binderConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
            val local = binder as? PttService.LocalBinder ?: return
            service = local.service()
            service?.setStatusCallback(this@MainActivity)
            bound = true
            // The service may already be connected (activity recreated); sync the UI.
            applyConnection(service?.isConnected() == true)
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            service = null
            bound = false
        }
    }

    private val permsLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { _ ->
            if (ContextCompat.checkSelfPermission(
                    this, Manifest.permission.RECORD_AUDIO
                ) == PackageManager.PERMISSION_GRANTED
            ) {
                startCompanion()
            } else {
                setStatus(getString(R.string.status_mic_denied))
            }
        }

    /** Camera permission is requested only for the one-time QR pairing. */
    private val cameraLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) {
                launchScanner()
            } else {
                setStatus(getString(R.string.status_camera_denied))
            }
        }

    private val scanLauncher =
        registerForActivityResult(ScanContract()) { result: ScanIntentResult ->
            onScanResult(result.contents)
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusText = findViewById(R.id.statusText)
        hostInput = findViewById(R.id.hostInput)
        tokenInput = findViewById(R.id.tokenInput)
        nodeInput = findViewById(R.id.nodeInput)
        connectButton = findViewById(R.id.connectButton)
        linkButton = findViewById(R.id.linkButton)
        linkText = findViewById(R.id.linkText)
        versionText = findViewById(R.id.versionText)
        versionText.text = "ChileMon Companion v${getAppVersionName()}"

        hostInput.setText(prefs.getString("host", ""))
        tokenInput.setText(prefs.getString("token", ""))
        nodeInput.setText(prefs.getString("node", ""))
        if (hostInput.text.isNullOrBlank() || tokenInput.text.isNullOrBlank()) {
            setStatus(getString(R.string.status_not_paired))
        }
        renderLinks(emptyList())
        applyConnection(false)

        // A pairing link handed over by the system camera / Lens.
        handlePairingIntent(intent)

        findViewById<Button>(R.id.pairButton).setOnClickListener {
            startPairingScan()
        }

        connectButton.setOnClickListener {
            if (bridgeConnected) {
                disconnectBridge()
            } else {
                val host = hostInput.text.toString().trim()
                val token = tokenInput.text.toString().trim()
                prefs.edit().putString("host", host).putString("token", token).apply()
                ensurePermissionsAndConnect()
            }
        }

        linkButton.setOnClickListener { toggleLink() }
        nodeInput.doAfterTextChanged { renderLinks(linkedNodes) }

        // Press-and-hold PTT, made touchscreen-friendly: haptic + pressed feedback on
        // the whole button, and a guaranteed release if the touch never ends cleanly.
        val pttButton = findViewById<Button>(R.id.pttButton)
        @SuppressLint("ClickableViewAccessibility")
        pttButton.setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    view.isPressed = true
                    buzz(40)
                    pttPress()
                    true
                }
                MotionEvent.ACTION_UP -> {
                    view.isPressed = false
                    buzz(20)
                    view.performClick()
                    pttRelease()
                    true
                }
                MotionEvent.ACTION_CANCEL -> {
                    view.isPressed = false
                    pttRelease()
                    true
                }
                else -> false
            }
        }
    }

    private fun pttPress() {
        if (pttActive) return
        val svc = service
        if (svc == null || !svc.isConnected()) {
            setStatus(getString(R.string.status_not_connected))
            return
        }
        pttActive = true
        svc.pttDown()
    }

    private fun pttRelease() {
        if (!pttActive) return
        pttActive = false
        service?.pttUp()
    }

    /**
     * Connect or disconnect the node typed in the field. The direction follows
     * what the bridge last reported, so pressing the button again unlinks
     * instead of re-linking something already linked.
     */
    private fun toggleLink() {
        val node = nodeInput.text.toString().trim()
        if (node.isEmpty() || !node.all { it in '0'..'9' }) {
            setStatus(getString(R.string.status_node_invalid))
            return
        }
        prefs.edit().putString("node", node).apply()

        val action = if (linkedNodes.contains(node)) "disconnect" else "connect"
        setStatus(
            getString(
                if (action == "connect") R.string.link_connecting else R.string.link_disconnecting,
                node
            )
        )
        val svc = service
        if (svc == null || !svc.link(action, node)) {
            setStatus(getString(R.string.status_not_connected))
        }
    }

    /** Renders what the bridge observed, never what we merely asked for. */
    private fun renderLinks(links: List<String>) {
        linkedNodes = links
        linkText.text = if (links.isEmpty()) {
            getString(R.string.link_none)
        } else {
            getString(R.string.link_linked, links.joinToString(", "))
        }
        val node = nodeInput.text.toString().trim()
        linkButton.text = if (node.isNotEmpty() && links.contains(node)) {
            getString(R.string.link_disconnect)
        } else {
            getString(R.string.link_connect)
        }
    }

    /**
     * Drives the Connect/Disconnect toggle and the controls that only make
     * sense while the bridge WebSocket is open.
     */
    private fun applyConnection(connected: Boolean) {
        bridgeConnected = connected
        connectButton.text = getString(if (connected) R.string.disconnect else R.string.connect)
        linkButton.isEnabled = connected
        if (!connected) renderLinks(emptyList())
    }

    /** Tears down the bridge session (WS + audio) from an explicit user action. */
    private fun disconnectBridge() {
        pttRelease()
        setStatus(getString(R.string.status_disconnecting))
        applyConnection(false)
        service?.disconnect()
        setStatus(getString(R.string.status_idle))
    }

    private fun startPairingScan() {
        if (ContextCompat.checkSelfPermission(
                this, Manifest.permission.CAMERA
            ) == PackageManager.PERMISSION_GRANTED
        ) {
            launchScanner()
        } else {
            cameraLauncher.launch(Manifest.permission.CAMERA)
        }
    }

    private fun launchScanner() {
        val options = ScanOptions().apply {
            setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            setPrompt(getString(R.string.scan_prompt))
            setBeepEnabled(false)
            setOrientationLocked(false)
        }
        scanLauncher.launch(options)
    }

    /** Consumes the `chilemon://pair?...` payload produced by the dashboard. */
    private fun onScanResult(contents: String?) {
        if (contents.isNullOrBlank()) {
            setStatus(getString(R.string.status_scan_cancelled))
            return
        }
        // Scanned inside our own capture screen: the user already pointed the
        // camera at this code, so no extra confirmation is needed.
        applyPairing(contents, confirm = false)
    }

    /**
     * The manifest accepts `chilemon://pair` links so the system camera or Lens
     * can hand the QR over. Any web page can also fire such a link, so an
     * external pairing is shown for confirmation instead of silently repointing
     * the radio at another host.
     */
    private fun handlePairingIntent(intent: Intent?) {
        if (intent?.action != Intent.ACTION_VIEW) return
        val raw = intent.dataString ?: return
        if (!raw.startsWith("chilemon://", ignoreCase = true)) return
        applyPairing(raw, confirm = true)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handlePairingIntent(intent)
    }

    private fun applyPairing(raw: String, confirm: Boolean) {
        val pairing = PairingUri.parse(raw)
        if (pairing == null) {
            setStatus(getString(R.string.status_pairing_invalid))
            return
        }
        if (!confirm) {
            commitPairing(pairing)
            return
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.pair_confirm_title)
            .setMessage(getString(R.string.pair_confirm_message, pairing.host))
            .setPositiveButton(R.string.pair_confirm_ok) { _, _ -> commitPairing(pairing) }
            .setNegativeButton(R.string.pair_confirm_cancel) { _, _ ->
                setStatus(getString(R.string.status_scan_cancelled))
            }
            .show()
    }

    private fun commitPairing(pairing: PairingUri.Pairing) {
        hostInput.setText(pairing.host)
        tokenInput.setText(pairing.token)
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putString("host", pairing.host)
            .putString("token", pairing.token)
            .apply()
        setStatus(getString(R.string.status_paired))
        ensurePermissionsAndConnect()
    }

    /** Explicit vibration so feedback does not depend on the system haptic setting. */
    private fun buzz(millis: Long) {
        val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            (getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager)?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        } ?: return
        if (!vibrator.hasVibrator()) return
        vibrator.vibrate(VibrationEffect.createOneShot(millis, VibrationEffect.DEFAULT_AMPLITUDE))
    }

    /**
     * A call, the notification shade or screen-off can steal focus mid-press and we
     * would never receive ACTION_UP. Release the PTT so the channel is never jammed.
     */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus) pttRelease()
    }

    override fun onStop() {
        pttRelease()
        super.onStop()
    }

    private fun ensurePermissionsAndConnect() {
        val needed = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = needed.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isEmpty()) {
            startCompanion()
        } else {
            permsLauncher.launch(missing.toTypedArray())
        }
    }

    private fun startCompanion() {
        val host = hostInput.text.toString().trim()
        val token = tokenInput.text.toString().trim()
        if (host.isEmpty() || token.isEmpty()) {
            setStatus(getString(R.string.status_not_paired))
            return
        }
        val url = buildWsUrl(host, token)
        val intent = Intent(this, PttService::class.java)
            .setAction(PttService.ACTION_CONNECT)
            .putExtra(PttService.EXTRA_URL, url)
        ContextCompat.startForegroundService(this, intent)
        if (!bound) {
            bindService(Intent(this, PttService::class.java), binderConnection, Context.BIND_AUTO_CREATE)
        }
        setStatus(getString(R.string.status_connecting))
    }

    /**
     * Normalizes what the operator types into an http(s):// URL OkHttp accepts.
     * Accepts "192.168.1.50", "192.168.1.50:9091", "ws://...", "wss://...",
     * "http(s)://...".
     */
    private fun buildWsUrl(host: String, token: String): String {
        val encoded = URLEncoder.encode(token, "UTF-8")
        return when {
            host.startsWith("ws://") ->
                "http://" + host.removePrefix("ws://") + "/ws?token=$encoded"
            host.startsWith("wss://") ->
                "https://" + host.removePrefix("wss://") + "/ws?token=$encoded"
            host.startsWith("http://") || host.startsWith("https://") ->
                "$host/ws?token=$encoded"
            host.contains(":") -> "http://$host/ws?token=$encoded"
            else -> "http://$host:9091/ws?token=$encoded"
        }
    }

    private fun setStatus(text: String) {
        runOnUiThread { statusText.text = text }
    }

    override fun onStatus(text: String) {
        setStatus(text)
    }

    /**
     * Link state comes from a WebSocket thread, so the views must be touched on
     * the UI thread. What is rendered is what the bridge observed.
     */
    override fun onLinks(links: List<String>) {
        runOnUiThread { renderLinks(links) }
    }

    override fun onConnection(connected: Boolean) {
        runOnUiThread { applyConnection(connected) }
    }

    override fun onDestroy() {
        if (bound) {
            unbindService(binderConnection)
            bound = false
        }
        super.onDestroy()
    }

    private companion object {
        const val PREFS = "companion"
    }

    private fun getAppVersionName(): String {
        return try {
            val info: PackageInfo = packageManager.getPackageInfo(packageName, 0)
            info.versionName ?: "unknown"
        } catch (e: android.content.pm.PackageManager.NameNotFoundException) {
            "unknown"
        }
    }
}
