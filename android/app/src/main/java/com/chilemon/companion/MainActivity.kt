package com.chilemon.companion

import android.Manifest
import android.annotation.SuppressLint
import android.app.Dialog
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.text.method.PasswordTransformationMethod
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.Chronometer
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.content.ContextCompat
import androidx.core.os.LocaleListCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.view.updatePadding
import com.chilemon.companion.audio.AudioOutput
import com.chilemon.companion.pairing.PairingUri
import com.chilemon.companion.service.PttService
import com.chilemon.companion.ui.LevelMeterView
import com.chilemon.companion.ui.RecentNodes
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanIntentResult
import com.journeyapps.barcodescanner.ScanOptions
import java.net.URLEncoder

class MainActivity : AppCompatActivity(), PttService.StatusCallback {

    private enum class Screen { OPERATE, PAIR, NODE, SETTINGS }

    /** What the operating screen tells the operator. Only [READY] can key the radio. */
    private enum class Link { OFF, CONNECTING, CALLING, READY, NO_CALL, NO_NETWORK, NO_AUDIO, NO_MIC }

    private var service: PttService? = null
    private var bound = false

    /** True while the walkie-talkie is keyed, so we never leave the radio transmitting. */
    private var pttActive = false

    private var screen = Screen.OPERATE
    @Volatile
    private var link = Link.OFF
    private var problemDetail: String? = null

    /** Opening the app is asking to operate: a paired phone connects by itself. */
    private var connectOnResume = false

    /** Links the bridge reported: what was observed, never what was merely asked for. */
    private var linkedNodes: List<String> = emptyList()

    /** Node whose link/unlink request is waiting for the bridge's answer. */
    private var pendingNode: String? = null

    private var resumed = false

    /** Open output picker, closed if the outputs change under it. */
    private var outputSheet: Dialog? = null

    /** Turns the screen off against the ear, so the cheek cannot key the radio. */
    private val earLock: PowerManager.WakeLock? by lazy {
        val power = getSystemService(Context.POWER_SERVICE) as PowerManager
        if (power.isWakeLockLevelSupported(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK)) {
            power.newWakeLock(PowerManager.PROXIMITY_SCREEN_OFF_WAKE_LOCK, "chilemon:ear")
                .apply { setReferenceCounted(false) }
        } else {
            null
        }
    }

    private val ui = Handler(Looper.getMainLooper())
    private val callTimeout = Runnable { if (link == Link.CALLING) showLink(Link.NO_CALL) }

    private val prefs by lazy { getSharedPreferences(PREFS, MODE_PRIVATE) }

    private lateinit var screens: Map<Screen, View>
    private lateinit var statusText: TextView
    private lateinit var settingsButton: View
    private lateinit var liveBlock: View
    private lateinit var nodeLabel: TextView
    private lateinit var nodeText: TextView
    private lateinit var nodeButton: Button
    private lateinit var levelLabel: TextView
    private lateinit var outputButton: Button
    private lateinit var levelMeter: LevelMeterView
    private lateinit var levelScale: LinearLayout
    private lateinit var txClock: Chronometer
    private lateinit var noticeBlock: View
    private lateinit var noticeTitle: TextView
    private lateinit var noticeText: TextView
    private lateinit var noticeDetail: TextView
    private lateinit var noticeButton: Button
    private lateinit var pttButton: View
    private lateinit var pttIcon: ImageView
    private lateinit var pttTitle: TextView
    private lateinit var pttHelp: TextView
    private lateinit var pairMessage: TextView
    private lateinit var nodeInput: EditText
    private lateinit var nodeMessage: TextView
    private lateinit var recentLabel: TextView
    private lateinit var recentList: LinearLayout
    private lateinit var hostInput: EditText
    private lateinit var tokenInput: EditText
    private lateinit var settingsMessage: TextView
    private lateinit var disconnectButton: View

    /** Language buttons by tag; an empty tag follows the phone. */
    private lateinit var languageButtons: Map<String, View>

    private val backToOperate = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() = leaveSubscreen()
    }

    private val binderConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
            val svc = (binder as? PttService.LocalBinder)?.service() ?: return
            service = svc
            svc.setStatusCallback(this@MainActivity)
            // This screen is rebuilt when the language changes; the notification is not.
            svc.refreshNotification()
            // The service may already be on a call (screen reopened): show it as it is.
            if (svc.isConnected()) {
                renderLinks(svc.currentLinks())
                applyCall(svc.isInCall())
            }
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            service = null
        }
    }

    private val permsLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { _ ->
            if (granted(Manifest.permission.RECORD_AUDIO)) startCompanion()
            else showLink(Link.NO_MIC)
        }

    /** Camera permission is requested only for the one-time QR pairing. */
    private val cameraLauncher =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
            if (ok) launchScanner() else showPairingMessage(getString(R.string.camara_denegada))
        }

    private val scanLauncher =
        registerForActivityResult(ScanContract()) { result: ScanIntentResult ->
            // Scanned inside our own capture screen: the user already pointed the
            // camera at this code, so no extra confirmation is needed.
            result.contents?.takeIf { it.isNotBlank() }?.let { applyPairing(it, confirm = false) }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        // Newer Android always draws behind the system bars; do the same everywhere.
        enableEdgeToEdge(
            SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT)
        )
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        bindViews()
        screens.values.forEach(::keepClearOfSystemBars)
        wireActions()
        onBackPressedDispatcher.addCallback(this, backToOperate)

        hostInput.setText(prefs.getString("host", ""))
        tokenInput.setText(prefs.getString("token", ""))
        findViewById<TextView>(R.id.versionText).text =
            getString(R.string.version, getAppVersionName())
        renderLinks(emptyList())
        showLink(Link.OFF)
        show(
            when {
                savedInstanceState?.getBoolean(STATE_SETTINGS) == true -> Screen.SETTINGS
                isPaired() -> Screen.OPERATE
                else -> Screen.PAIR
            }
        )

        if (PttService.running) {
            bindToService()
        } else {
            connectOnResume = savedInstanceState == null && isPaired() && !isPairingLink(intent)
        }

        // A pairing link handed over by the system camera / Lens.
        if (savedInstanceState == null) handlePairingIntent(intent)
    }

    /** Changing the language rebuilds the screen: come back to where it was chosen. */
    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_SETTINGS, screen == Screen.SETTINGS)
    }

    /** Android only lets a visible app start a service that uses the microphone. */
    override fun onPostResume() {
        super.onPostResume()
        if (connectOnResume) {
            connectOnResume = false
            ensurePermissionsAndConnect()
        }
    }

    private fun bindViews() {
        screens = mapOf(
            Screen.OPERATE to findViewById(R.id.screenOperate),
            Screen.PAIR to findViewById(R.id.screenPair),
            Screen.NODE to findViewById(R.id.screenNode),
            Screen.SETTINGS to findViewById(R.id.screenSettings)
        )
        statusText = findViewById(R.id.statusText)
        settingsButton = findViewById(R.id.settingsButton)
        liveBlock = findViewById(R.id.liveBlock)
        nodeLabel = findViewById(R.id.nodeLabel)
        nodeText = findViewById(R.id.nodeText)
        nodeButton = findViewById(R.id.nodeButton)
        levelLabel = findViewById(R.id.levelLabel)
        outputButton = findViewById(R.id.outputButton)
        levelMeter = findViewById(R.id.levelMeter)
        levelScale = findViewById(R.id.levelScale)
        txClock = findViewById(R.id.txClock)
        noticeBlock = findViewById(R.id.noticeBlock)
        noticeTitle = findViewById(R.id.noticeTitle)
        noticeText = findViewById(R.id.noticeText)
        noticeDetail = findViewById(R.id.noticeDetail)
        noticeButton = findViewById(R.id.noticeButton)
        pttButton = findViewById(R.id.pttButton)
        pttIcon = findViewById(R.id.pttIcon)
        pttTitle = findViewById(R.id.pttTitle)
        pttHelp = findViewById(R.id.pttHelp)
        pairMessage = findViewById(R.id.pairMessage)
        nodeInput = findViewById(R.id.nodeInput)
        nodeMessage = findViewById(R.id.nodeMessage)
        recentLabel = findViewById(R.id.recentLabel)
        recentList = findViewById(R.id.recentList)
        hostInput = findViewById(R.id.hostInput)
        tokenInput = findViewById(R.id.tokenInput)
        settingsMessage = findViewById(R.id.settingsMessage)
        disconnectButton = findViewById(R.id.disconnectButton)
        languageButtons = mapOf(
            "" to findViewById(R.id.languageAuto),
            "es" to findViewById(R.id.languageSpanish),
            "en" to findViewById(R.id.languageEnglish)
        )
    }

    /**
     * Keeps the content clear of the system bars, the camera cutout and the
     * keyboard, while the background still fills the whole screen.
     */
    private fun keepClearOfSystemBars(view: View) {
        val left = view.paddingLeft
        val top = view.paddingTop
        val right = view.paddingRight
        val bottom = view.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(view) { target, insets ->
            val edges = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.ime()
            )
            target.updatePadding(
                left + edges.left, top + edges.top, right + edges.right, bottom + edges.bottom
            )
            insets
        }
    }

    private fun wireActions() {
        settingsButton.setOnClickListener { show(Screen.SETTINGS) }
        nodeButton.setOnClickListener { show(Screen.NODE) }
        outputButton.setOnClickListener { pickOutput() }
        noticeButton.setOnClickListener { ensurePermissionsAndConnect() }

        findViewById<View>(R.id.pairButton).setOnClickListener { startPairingScan() }
        findViewById<View>(R.id.manualButton).setOnClickListener { show(Screen.SETTINGS) }

        findViewById<View>(R.id.nodeBack).setOnClickListener { leaveSubscreen() }
        findViewById<View>(R.id.linkButton).setOnClickListener { linkTypedNode() }
        nodeInput.setOnEditorActionListener { _, _, _ -> linkTypedNode(); true }

        findViewById<View>(R.id.settingsBack).setOnClickListener { leaveSubscreen() }
        findViewById<View>(R.id.scanButton).setOnClickListener { startPairingScan() }
        findViewById<View>(R.id.saveButton).setOnClickListener { saveAndConnect() }
        disconnectButton.setOnClickListener {
            disconnectBridge()
            show(Screen.OPERATE)
        }
        languageButtons.forEach { (tag, button) ->
            button.setOnClickListener { chooseLanguage(tag) }
        }
        val toggle = findViewById<Button>(R.id.tokenToggle)
        toggle.setOnClickListener {
            val hide = tokenInput.transformationMethod == null
            tokenInput.transformationMethod =
                if (hide) PasswordTransformationMethod.getInstance() else null
            tokenInput.setSelection(tokenInput.text.length)
            toggle.setText(if (hide) R.string.mostrar else R.string.ocultar)
        }

        // Press-and-hold PTT, made touchscreen-friendly: haptic feedback on the
        // whole button, and a guaranteed release if the touch never ends cleanly.
        @SuppressLint("ClickableViewAccessibility")
        pttButton.setOnTouchListener { view, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> pttPress()
                MotionEvent.ACTION_UP -> {
                    if (pttActive) buzz(20)
                    view.performClick()
                    pttRelease()
                }
                // The finger that keyed is gone; a cheek on the screen must not hold it.
                MotionEvent.ACTION_POINTER_UP ->
                    if (event.getPointerId(event.actionIndex) == 0) pttRelease()
                MotionEvent.ACTION_CANCEL -> pttRelease()
            }
            true
        }
    }

    // -- Screens --

    private fun show(next: Screen) {
        if (next != Screen.OPERATE) pttRelease()
        screen = next
        screens.forEach { (key, view) -> view.isVisible = key == next }
        backToOperate.isEnabled = next == Screen.NODE || next == Screen.SETTINGS
        hideKeyboard()
        when (next) {
            Screen.NODE -> {
                pendingNode = null
                nodeInput.text.clear()
                showNodeMessage(null)
                renderRecentNodes()
            }
            Screen.SETTINGS -> {
                settingsMessage.isVisible = false
                disconnectButton.isVisible = PttService.running
                renderLanguage()
                renderDiagnosis()
            }
            else -> Unit
        }
    }

    private fun leaveSubscreen() = show(if (isPaired()) Screen.OPERATE else Screen.PAIR)

    private fun hideKeyboard() {
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
            .hideSoftInputFromWindow(window.decorView.windowToken, 0)
    }

    /** Renders the operating screen for [next]. */
    private fun showLink(next: Link) {
        link = next
        ui.removeCallbacks(callTimeout)
        if (next == Link.CALLING) ui.postDelayed(callTimeout, CALL_TIMEOUT_MS)
        if (next != Link.READY) pttRelease()

        val host = prefs.getString("host", "").orEmpty()
        statusText.text = when (next) {
            Link.CONNECTING -> getString(R.string.estado_conectando, host)
            Link.CALLING -> getString(R.string.estado_llamando)
            Link.READY -> getString(R.string.estado_conectado, host)
            Link.NO_CALL, Link.NO_AUDIO -> getString(R.string.estado_sin_audio, host)
            Link.OFF, Link.NO_NETWORK, Link.NO_MIC -> getString(R.string.estado_desconectado)
        }
        val warning = next == Link.NO_CALL || next == Link.NO_AUDIO ||
            next == Link.NO_NETWORK || next == Link.NO_MIC
        statusText.setTextColor(color(if (warning) R.color.aviso else R.color.texto_suave))

        when (next) {
            Link.OFF -> notice(
                R.string.aviso_desconectado_titulo, R.string.aviso_desconectado,
                R.string.aviso_conectar
            )
            Link.NO_NETWORK -> notice(
                R.string.aviso_sin_conexion_titulo, R.string.aviso_sin_conexion,
                R.string.aviso_conectar
            )
            Link.NO_CALL -> notice(
                R.string.aviso_sin_llamada_titulo, R.string.aviso_sin_llamada,
                R.string.aviso_sin_llamada_boton
            )
            Link.NO_AUDIO -> notice(
                R.string.aviso_audio_titulo, R.string.aviso_audio, R.string.aviso_conectar
            )
            Link.NO_MIC -> notice(
                R.string.aviso_microfono_titulo, R.string.aviso_microfono, R.string.aviso_conectar
            )
            Link.CONNECTING, Link.CALLING, Link.READY -> noticeBlock.isVisible = false
        }
        liveBlock.isVisible = !noticeBlock.isVisible
        nodeButton.isEnabled = next == Link.READY || next == Link.CALLING
        nodeButton.alpha = if (nodeButton.isEnabled) 1f else 0.5f
        if (next != Link.READY) levelMeter.setLevel(0f)
        renderPtt()
    }

    private fun notice(title: Int, text: Int, button: Int) {
        noticeBlock.isVisible = true
        noticeTitle.setText(title)
        noticeText.setText(text)
        noticeButton.setText(button)
        noticeDetail.isVisible = problemDetail != null
        noticeDetail.text = problemDetail?.let { getString(R.string.error_detalle, it) }
    }

    /** Red floods the screen while keyed and appears nowhere else. */
    private fun renderPtt() {
        val tx = pttActive
        val ready = link == Link.READY
        val soft = color(if (tx) R.color.tx_suave else R.color.texto_suave)

        // The screen reaches behind the system bars, so this tints them too.
        screens.getValue(Screen.OPERATE)
            .setBackgroundColor(color(if (tx) R.color.tx_fondo else R.color.noche))

        if (ready) statusText.setTextColor(soft)
        nodeLabel.setTextColor(soft)
        for (i in 0 until levelScale.childCount) {
            (levelScale.getChildAt(i) as TextView).setTextColor(soft)
        }
        renderNodeLabel()
        levelLabel.setText(if (tx) R.string.tu_microfono else R.string.escuchando)
        settingsButton.isVisible = !tx
        nodeButton.isVisible = !tx
        renderOutput()

        val ink = color(
            when {
                tx -> R.color.blanco
                ready -> R.color.noche
                else -> R.color.texto_suave
            }
        )
        pttButton.setBackgroundResource(
            when {
                tx -> R.drawable.bg_ptt_tx
                ready -> R.drawable.bg_ptt
                else -> R.drawable.bg_ptt_bloqueado
            }
        )
        pttIcon.setImageResource(if (ready) R.drawable.ic_microfono else R.drawable.ic_microfono_no)
        pttIcon.imageTintList = ColorStateList.valueOf(ink)
        pttTitle.setTextColor(ink)
        pttTitle.setText(
            when {
                tx -> R.string.ptt_transmitiendo
                ready -> R.string.ptt_mantener
                else -> R.string.ptt_bloqueado
            }
        )
        pttHelp.isVisible = ready
        pttHelp.setTextColor(ink)
        pttHelp.setText(if (tx) R.string.ptt_soltar else R.string.ptt_ayuda)
    }

    // -- Audio output --

    private fun renderOutput() {
        val outputs = service?.outputs().orEmpty()
        val output = service?.output() ?: AudioOutput.SPEAKER
        outputButton.isVisible = !pttActive && outputs.size > 1
        outputButton.setText(outputName(output))
        outputButton.contentDescription =
            getString(R.string.salida_boton, getString(outputName(output)))
        outputButton.setCompoundDrawablesRelativeWithIntrinsicBounds(outputIcon(output), 0, 0, 0)

        // While keyed the screen stays on: turning it off would cut the transmission.
        val atEar = resumed && link == Link.READY && !pttActive &&
            output == AudioOutput.EARPIECE && output in outputs
        val lock = earLock ?: return
        @SuppressLint("WakelockTimeout") // Released on pause, unlink or output change.
        if (atEar && !lock.isHeld) lock.acquire()
        if (!atEar && lock.isHeld) lock.release()
    }

    /** Lets the operator report where Android sends the audio on this phone. */
    private fun renderDiagnosis() {
        val audio = service?.audioDiagnosis().orEmpty()
        findViewById<TextView>(R.id.audioDiagnosis).apply {
            isVisible = audio.isNotEmpty()
            text = getString(
                R.string.diagnostico_audio,
                "${Build.MANUFACTURER} ${Build.MODEL}", Build.VERSION.RELEASE, audio
            )
        }
    }

    private fun outputName(output: AudioOutput): Int = when (output) {
        AudioOutput.SPEAKER -> R.string.salida_parlante
        AudioOutput.EARPIECE -> R.string.salida_auricular
        AudioOutput.HEADPHONES -> R.string.salida_audifonos
        AudioOutput.BLUETOOTH -> R.string.salida_bluetooth
    }

    private fun outputIcon(output: AudioOutput): Int = when (output) {
        AudioOutput.SPEAKER -> R.drawable.ic_parlante
        AudioOutput.EARPIECE -> R.drawable.ic_auricular
        AudioOutput.HEADPHONES -> R.drawable.ic_audifonos
        AudioOutput.BLUETOOTH -> R.drawable.ic_bluetooth
    }

    private fun pickOutput() {
        val svc = service ?: return
        val outputs = svc.outputs()
        if (outputs.size < 2) return
        val sheet = Dialog(this, R.style.Theme_ChileMonCompanion_Hoja)
        sheet.setContentView(R.layout.sheet_output)
        mapOf(
            AudioOutput.SPEAKER to R.id.outputSpeaker,
            AudioOutput.EARPIECE to R.id.outputEarpiece,
            AudioOutput.HEADPHONES to R.id.outputHeadphones,
            AudioOutput.BLUETOOTH to R.id.outputBluetooth
        ).forEach { (output, id) ->
            val option = sheet.findViewById<Button>(id)
            option.isVisible = output in outputs
            option.isSelected = output == svc.output()
            option.setOnClickListener {
                sheet.dismiss()
                svc.chooseOutput(output)
            }
        }
        sheet.setOnDismissListener { if (outputSheet === sheet) outputSheet = null }
        outputSheet = sheet
        showAtBottom(sheet)
    }

    private fun showAtBottom(sheet: Dialog) {
        sheet.window?.apply {
            setGravity(Gravity.BOTTOM)
            setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
        sheet.show()
    }

    // -- PTT --

    private fun pttPress() {
        if (pttActive || link != Link.READY) return
        if (service?.pttDown() != true) return
        pttActive = true
        buzz(40)
        txClock.base = SystemClock.elapsedRealtime()
        txClock.visibility = View.VISIBLE
        txClock.start()
        levelMeter.setTransmitting(true)
        renderPtt()
    }

    private fun pttRelease() {
        if (!pttActive) return
        pttActive = false
        service?.pttUp()
        txClock.stop()
        txClock.visibility = View.GONE
        levelMeter.setTransmitting(false)
        renderPtt()
    }

    /**
     * A call, the notification shade or screen-off can steal focus mid-press and we
     * would never receive ACTION_UP. Release the PTT so the channel is never jammed.
     */
    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (!hasFocus) pttRelease()
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        renderOutput()
    }

    override fun onPause() {
        resumed = false
        renderOutput()
        super.onPause()
    }

    override fun onStop() {
        pttRelease()
        super.onStop()
    }

    // -- Nodes --

    private fun renderLinks(links: List<String>) {
        linkedNodes = links
        nodeText.text =
            if (links.isEmpty()) getString(R.string.nodo_ninguno) else links.joinToString(", ")
        nodeButton.setText(if (links.isEmpty()) R.string.enlazar else R.string.nodos)
        renderNodeLabel()
        if (screen == Screen.NODE) renderRecentNodes()
    }

    private fun renderNodeLabel() {
        nodeLabel.setText(
            when {
                pttActive -> R.string.al_aire_en
                linkedNodes.size > 1 -> R.string.nodos_enlazados
                else -> R.string.nodo_enlazado
            }
        )
    }

    private fun renderRecentNodes() {
        recentList.removeAllViews()
        val nodes = RecentNodes.rows(prefs.getString("recent", ""), linkedNodes)
        recentLabel.isVisible = nodes.isNotEmpty()
        recentLabel.setText(
            when {
                linkedNodes.isEmpty() -> R.string.nodo_recientes
                nodes.all { it in linkedNodes } -> R.string.nodo_lista_enlazados
                else -> R.string.nodo_lista_mixta
            }
        )
        for (node in nodes) {
            val linked = node in linkedNodes
            val row = layoutInflater.inflate(R.layout.row_node, recentList, false)
            row.findViewById<TextView>(R.id.rowNode).text = node
            row.findViewById<View>(R.id.rowState).isVisible = linked
            row.findViewById<Button>(R.id.rowAction).apply {
                setText(if (linked) R.string.desconectar else R.string.enlazar)
                contentDescription = "$text $node"
                setOnClickListener {
                    if (linked) confirmUnlink(node) else requestLink("connect", node)
                }
            }
            recentList.addView(row)
        }
    }

    private fun linkTypedNode() {
        val node = nodeInput.text.toString().trim()
        when {
            !RecentNodes.isNode(node) -> showNodeMessage(getString(R.string.nodo_solo_numeros))
            node in linkedNodes -> leaveSubscreen()
            else -> requestLink("connect", node)
        }
    }

    private fun requestLink(action: String, node: String) {
        hideKeyboard()
        if (service?.link(action, node) != true) {
            showNodeMessage(getString(R.string.nodo_sin_conexion))
            return
        }
        pendingNode = node
        if (action == "connect") {
            prefs.edit()
                .putString("recent", RecentNodes.add(prefs.getString("recent", ""), node))
                .apply()
        }
        showNodeMessage(
            getString(
                if (action == "connect") R.string.nodo_enlazando else R.string.nodo_desenlazando,
                node
            )
        )
    }

    /** Unlinking drops the node for everyone on it, so it is never a single tap. */
    private fun confirmUnlink(node: String) {
        val sheet = Dialog(this, R.style.Theme_ChileMonCompanion_Hoja)
        sheet.setContentView(R.layout.sheet_unlink)
        sheet.findViewById<TextView>(R.id.sheetTitle).text =
            getString(R.string.desenlazar_titulo, node)
        sheet.findViewById<View>(R.id.sheetConfirm).setOnClickListener {
            sheet.dismiss()
            requestLink("disconnect", node)
        }
        sheet.findViewById<View>(R.id.sheetCancel).setOnClickListener { sheet.dismiss() }
        showAtBottom(sheet)
    }

    private fun showNodeMessage(text: String?) {
        nodeMessage.isVisible = text != null
        nodeMessage.text = text
    }

    // -- Connection --

    private fun ensurePermissionsAndConnect() {
        val needed = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= 33) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        val missing = needed.filterNot { granted(it) }
        // Notifications are optional: having been refused must not ask on every connect.
        if (granted(Manifest.permission.RECORD_AUDIO) &&
            (missing.isEmpty() || prefs.getBoolean("asked", false))
        ) {
            startCompanion()
        } else {
            prefs.edit().putBoolean("asked", true).apply()
            permsLauncher.launch(missing.toTypedArray())
        }
    }

    private fun startCompanion() {
        val host = prefs.getString("host", "").orEmpty()
        val token = prefs.getString("token", "").orEmpty()
        if (host.isEmpty() || token.isEmpty()) {
            show(Screen.PAIR)
            return
        }
        problemDetail = null
        showLink(Link.CONNECTING)
        val intent = Intent(this, PttService::class.java)
            .setAction(PttService.ACTION_CONNECT)
            .putExtra(PttService.EXTRA_URL, buildWsUrl(host, token))
        ContextCompat.startForegroundService(this, intent)
        bindToService()
    }

    private fun bindToService() {
        if (bound) return
        bound = bindService(
            Intent(this, PttService::class.java), binderConnection, Context.BIND_AUTO_CREATE
        )
    }

    /** Tears down the bridge session (WS + audio) from an explicit user action. */
    private fun disconnectBridge() {
        pttRelease()
        service?.disconnect()
        unbindFromService()
        // Also covers disconnecting before the service finished binding.
        stopService(Intent(this, PttService::class.java))
        problemDetail = null
        renderLinks(emptyList())
        showLink(Link.OFF)
    }

    /** A bound service outlives stopSelf(), so letting go is part of disconnecting. */
    private fun unbindFromService() {
        service?.setStatusCallback(null)
        service = null
        if (bound) {
            unbindService(binderConnection)
            bound = false
        }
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

    private fun saveAndConnect() {
        val host = hostInput.text.toString().trim()
        val token = tokenInput.text.toString().trim()
        if (host.isEmpty() || token.isEmpty()) {
            settingsMessage.isVisible = true
            settingsMessage.setText(R.string.faltan_datos)
            return
        }
        prefs.edit().putString("host", host).putString("token", token).apply()
        show(Screen.OPERATE)
        ensurePermissionsAndConnect()
    }

    // -- Language --

    /** Saves the choice; Android rebuilds the screen with it and the call goes on. */
    private fun chooseLanguage(tag: String) {
        AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))
        renderLanguage()
    }

    private fun renderLanguage() {
        val current = AppCompatDelegate.getApplicationLocales().get(0)?.language.orEmpty()
        languageButtons.forEach { (tag, button) -> button.isSelected = tag == current }
    }

    // -- PttService.StatusCallback: network and audio threads, so hop to the UI --

    override fun onConnection(connected: Boolean) = onUi {
        if (connected) {
            applyCall(service?.isInCall() == true)
        } else {
            renderLinks(emptyList())
            // A problem that already explains itself must not be replaced by a bare "off".
            if (link == Link.READY || link == Link.CALLING || link == Link.NO_CALL) {
                showLink(Link.CONNECTING)
            }
        }
    }

    override fun onCall(inCall: Boolean) = onUi { applyCall(inCall) }

    private fun applyCall(inCall: Boolean) {
        if (link == Link.NO_AUDIO) return
        when {
            inCall -> {
                problemDetail = null
                showLink(Link.READY)
            }
            link != Link.CALLING && link != Link.NO_CALL -> showLink(Link.CALLING)
        }
    }

    override fun onProblem(problem: PttService.Problem, detail: String?) = onUi {
        problemDetail = detail
        showLink(if (problem == PttService.Problem.AUDIO) Link.NO_AUDIO else Link.NO_NETWORK)
    }

    override fun onLinks(links: List<String>) = onUi {
        renderLinks(links)
        val node = pendingNode
        if (screen == Screen.NODE && node != null && node in links) leaveSubscreen()
    }

    override fun onLinkMessage(text: String?) = onUi {
        pendingNode = null
        if (screen == Screen.NODE) showNodeMessage(text)
    }

    override fun onLevel(level: Float) {
        if (link == Link.READY) levelMeter.setLevel(level)
    }

    override fun onOutput() = onUi {
        outputSheet?.dismiss()
        renderOutput()
    }

    private fun onUi(block: () -> Unit) {
        runOnUiThread { if (!isDestroyed) block() }
    }

    // -- Pairing --

    private fun isPaired() =
        !prefs.getString("host", "").isNullOrBlank() && !prefs.getString("token", "").isNullOrBlank()

    private fun startPairingScan() {
        if (granted(Manifest.permission.CAMERA)) launchScanner()
        else cameraLauncher.launch(Manifest.permission.CAMERA)
    }

    private fun launchScanner() {
        val options = ScanOptions().apply {
            setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            setPrompt(getString(R.string.escaner_indicacion))
            setBeepEnabled(false)
            setOrientationLocked(false)
        }
        scanLauncher.launch(options)
    }

    private fun isPairingLink(intent: Intent?): Boolean =
        intent?.action == Intent.ACTION_VIEW &&
            intent.dataString?.startsWith("chilemon://", ignoreCase = true) == true

    /**
     * The manifest accepts `chilemon://pair` links so the system camera or Lens
     * can hand the QR over. Any web page can also fire such a link, so an
     * external pairing is shown for confirmation instead of silently repointing
     * the radio at another host.
     */
    private fun handlePairingIntent(intent: Intent?) {
        if (!isPairingLink(intent)) return
        intent?.dataString?.let { applyPairing(it, confirm = true) }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handlePairingIntent(intent)
    }

    /** Consumes the `chilemon://pair?...` payload produced by the dashboard. */
    private fun applyPairing(raw: String, confirm: Boolean) {
        val pairing = PairingUri.parse(raw)
        if (pairing == null) {
            showPairingMessage(getString(R.string.qr_no_reconocido))
            return
        }
        if (!confirm) {
            commitPairing(pairing)
            return
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.confirmar_vincular_titulo)
            .setMessage(getString(R.string.confirmar_vincular, pairing.host))
            .setPositiveButton(R.string.vincular) { _, _ -> commitPairing(pairing) }
            .setNegativeButton(R.string.cancelar, null)
            .show()
    }

    private fun commitPairing(pairing: PairingUri.Pairing) {
        hostInput.setText(pairing.host)
        tokenInput.setText(pairing.token)
        prefs.edit()
            .putString("host", pairing.host)
            .putString("token", pairing.token)
            .apply()
        show(Screen.OPERATE)
        ensurePermissionsAndConnect()
    }

    private fun showPairingMessage(text: String) {
        val target = if (screen == Screen.SETTINGS) settingsMessage else pairMessage
        if (screen != Screen.SETTINGS && screen != Screen.PAIR) return
        target.isVisible = true
        target.text = text
    }

    // -- Helpers --

    private fun granted(permission: String): Boolean =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    private fun color(id: Int): Int = ContextCompat.getColor(this, id)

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

    private fun getAppVersionName(): String = try {
        packageManager.getPackageInfo(packageName, 0).versionName ?: ""
    } catch (_: PackageManager.NameNotFoundException) {
        ""
    }

    override fun onDestroy() {
        ui.removeCallbacks(callTimeout)
        outputSheet?.dismiss()
        unbindFromService()
        super.onDestroy()
    }

    private companion object {
        const val PREFS = "companion"
        const val STATE_SETTINGS = "settings"

        /** Asterisk normally answers in under a second; past this, say so. */
        const val CALL_TIMEOUT_MS = 8000L
    }
}
