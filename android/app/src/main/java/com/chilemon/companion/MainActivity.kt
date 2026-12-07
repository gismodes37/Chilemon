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
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.chilemon.companion.service.PttService
import java.net.URLEncoder

class MainActivity : AppCompatActivity(), PttService.StatusCallback {

    private var service: PttService? = null
    private var bound = false

    /** True while the walkie-talkie is keyed, so we never leave the radio transmitting. */
    private var pttActive = false

    private lateinit var statusText: TextView
    private lateinit var hostInput: EditText
    private lateinit var tokenInput: EditText

    private val binderConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
            val local = binder as? PttService.LocalBinder ?: return
            service = local.service()
            service?.setStatusCallback(this@MainActivity)
            bound = true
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

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusText = findViewById(R.id.statusText)
        hostInput = findViewById(R.id.hostInput)
        tokenInput = findViewById(R.id.tokenInput)

        val prefs = getSharedPreferences("companion", MODE_PRIVATE)
        hostInput.setText(prefs.getString("host", ""))
        tokenInput.setText(prefs.getString("token", ""))

        findViewById<Button>(R.id.connectButton).setOnClickListener {
            val host = hostInput.text.toString().trim()
            val token = tokenInput.text.toString().trim()
            prefs.edit().putString("host", host).putString("token", token).apply()
            ensurePermissionsAndConnect()
        }

        // Press-and-hold PTT, made touchscreen-friendly: haptic + pressed feedback on
        // the whole button, and a guaranteed release if the touch never ends cleanly.
        val pttButton = findViewById<Button>(R.id.pttButton)
        @SuppressLint("ClickableViewAccessibility")
        pttButton.setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    view.isPressed = true
                    view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
                    pttPress()
                    true
                }
                MotionEvent.ACTION_UP -> {
                    view.isPressed = false
                    view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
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
        pttActive = true
        service?.pttDown()
    }

    private fun pttRelease() {
        if (!pttActive) return
        pttActive = false
        service?.pttUp()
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
        val url = buildWsUrl(
            hostInput.text.toString().trim(),
            tokenInput.text.toString().trim()
        )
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

    override fun onDestroy() {
        if (bound) {
            unbindService(binderConnection)
            bound = false
        }
        super.onDestroy()
    }
}
