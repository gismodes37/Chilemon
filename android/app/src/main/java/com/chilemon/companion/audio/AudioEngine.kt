package com.chilemon.companion.audio

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import androidx.core.content.ContextCompat

/**
 * Microphone capture + speaker playback for the bridge `/ws` protocol.
 *
 * Wire format on the Pi side: 16 kHz mono float32 PCM, hex-encoded
 * (little-endian), exchanged as JSON text frames. Android's AudioRecord /
 * AudioTrack speak 16-bit PCM, so [PcmCodec] bridges the two.
 *
 * TX is gated by [setTransmitting]: samples are only emitted while the
 * operator holds PTT (matches the server-side transmit gate).
 */
class AudioEngine(
    private val context: Context,
    savedOutput: AudioOutput,
    private val onTx: (hex: String) -> Unit,
    /** Level of whatever the operator should see: mic while keyed, else the radio. */
    private val onLevel: (level: Float) -> Unit = {},
    /** The output in use or the ones on offer changed, for instance by plugging headphones. */
    private val onOutput: () -> Unit = {}
) {
    private val sampleRate = 16000
    private val audioManager = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager

    /**
     * Phones route through the voice-call stream (earpiece/speaker, echo
     * cancel). Tablets usually have no telephony at all and that stream can be
     * silently discarded, so they play on the media stream instead.
     */
    private val hasTelephony =
        context.packageManager.hasSystemFeature(PackageManager.FEATURE_TELEPHONY)

    /** Guards [selector] and the routing: devices, operator and network use other threads. */
    private val outputLock = Any()
    private val selector = OutputSelector(savedOutput)
    private var routing = false
    private var accepted = ""
    private var legacyBluetoothOn = false

    private val deviceCallback = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(added: Array<out AudioDeviceInfo>?) = refreshOutput()
        override fun onAudioDevicesRemoved(removed: Array<out AudioDeviceInfo>?) = refreshOutput()
    }

    @Volatile private var transmitting = false
    @Volatile private var running = false

    @Volatile private var record: AudioRecord? = null
    @Volatile private var track: AudioTrack? = null
    private var thread: Thread? = null

    fun hasPermission(): Boolean =
        ContextCompat.checkSelfPermission(
            context, Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED

    fun setTransmitting(value: Boolean) {
        transmitting = value
    }

    fun start(): Boolean {
        if (running) return true
        if (!hasPermission()) return false

        val frameSamples = sampleRate / 50 // 20 ms
        val minBuf = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        )
        if (minBuf <= 0) return false
        val bufferBytes = minBuf.coerceAtLeast(frameSamples * 2 * 4)

        val rec = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferBytes
        )
        if (rec.state != AudioRecord.STATE_INITIALIZED) {
            rec.release()
            return false
        }

        val outputStream =
            if (hasTelephony) AudioManager.STREAM_VOICE_CALL else AudioManager.STREAM_MUSIC
        val trk = AudioTrack(
            outputStream,
            sampleRate,
            AudioFormat.CHANNEL_OUT_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferBytes,
            AudioTrack.MODE_STREAM
        )
        if (trk.state != AudioTrack.STATE_INITIALIZED) {
            trk.release()
            rec.release()
            return false
        }

        record = rec
        track = trk
        startRouting()
        rec.startRecording()
        trk.play()
        running = true

        thread = Thread {
            val buf = ShortArray(frameSamples)
            while (running) {
                val n = rec.read(buf, 0, buf.size)
                if (n <= 0) continue
                if (transmitting) {
                    onLevel(LevelScale.of(buf, n))
                    val floats = FloatArray(n) { buf[it] / 32768f }
                    onTx(PcmCodec.floatArrayToHex(floats))
                }
            }
        }.also {
            it.isDaemon = true
            it.start()
        }

        return true
    }

    /** Decode and play one RX audio frame (hex float32 PCM). */
    fun playFrame(hex: String) {
        val trk = track ?: return
        val floats = PcmCodec.hexToFloatArray(hex)
        val pcm = PcmCodec.floatToPcm16(floats)
        if (!transmitting) onLevel(LevelScale.of(pcm))
        trk.write(pcm, 0, pcm.size)
    }

    fun stop() {
        running = false
        thread?.join(200)
        thread = null

        record?.let {
            try { it.stop() } catch (_: Exception) {}
            it.release()
        }
        record = null

        val playing = track
        track = null
        playing?.let {
            try { it.stop() } catch (_: Exception) {}
            it.release()
        }

        stopRouting()
    }

    // -- Output. Without telephony Android routes the media stream by itself. --

    /** Outputs the operator can pick; empty when there is nothing to pick from. */
    fun outputs(): List<AudioOutput> =
        synchronized(outputLock) { if (routing) selector.available else emptyList() }

    fun output(): AudioOutput = synchronized(outputLock) { selector.current }

    /** Output to remember for the next session. */
    fun preferredOutput(): AudioOutput = synchronized(outputLock) { selector.preferred }

    /** Moves the audio without stopping it. False when [output] is no longer there. */
    fun chooseOutput(output: AudioOutput): Boolean {
        synchronized(outputLock) {
            if (!routing || !selector.choose(output)) return false
            applyOutput()
        }
        onOutput()
        return true
    }

    private fun startRouting() {
        if (!hasTelephony) return
        synchronized(outputLock) {
            routing = true
        }
        refreshOutput()
        audioManager.registerAudioDeviceCallback(deviceCallback, Handler(Looper.getMainLooper()))
    }

    private fun stopRouting() {
        synchronized(outputLock) {
            if (!routing) return
            routing = false
            audioManager.unregisterAudioDeviceCallback(deviceCallback)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                audioManager.clearCommunicationDevice()
            } else {
                @Suppress("DEPRECATION")
                audioManager.isSpeakerphoneOn = false
                legacyBluetooth(false)
            }
            audioManager.mode = AudioManager.MODE_NORMAL
        }
        onOutput()
    }

    private fun refreshOutput() {
        synchronized(outputLock) {
            if (!routing) return
            val types = outputDevices().map { it.type }
            selector.devicesChanged(
                earpiece = AudioDeviceInfo.TYPE_BUILTIN_EARPIECE in types,
                headphones = types.any { it in HEADPHONE_TYPES },
                bluetooth = types.any { it in BLUETOOTH_TYPES }
            )
            applyOutput()
        }
        onOutput()
    }

    private fun outputDevices(): List<AudioDeviceInfo> =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            audioManager.availableCommunicationDevices
        } else {
            audioManager.getDevices(AudioManager.GET_DEVICES_OUTPUTS).toList()
        }

    /**
     * Android accepting the output is no proof that it obeyed; [diagnosis] tells
     * where the audio really goes. Bluetooth takes a moment to open its voice channel.
     */
    private fun applyOutput() {
        val output = selector.current
        // Android only honours the route in this mode, and can drop it meanwhile.
        audioManager.mode = AudioManager.MODE_IN_COMMUNICATION
        val types = when (output) {
            AudioOutput.SPEAKER -> setOf(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER)
            AudioOutput.EARPIECE -> setOf(AudioDeviceInfo.TYPE_BUILTIN_EARPIECE)
            AudioOutput.HEADPHONES -> HEADPHONE_TYPES
            AudioOutput.BLUETOOTH -> BLUETOOTH_TYPES
        }
        val device = outputDevices().firstOrNull { it.type in types }
        val routed = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            device != null && audioManager.setCommunicationDevice(device)
        } else {
            // With the speaker off, Android uses the headphones, or the earpiece without them.
            @Suppress("DEPRECATION")
            audioManager.isSpeakerphoneOn = output == AudioOutput.SPEAKER
            legacyBluetooth(output == AudioOutput.BLUETOOTH)
            true
        }
        accepted = if (routed) "ok" else "refused"
        Log.i(TAG, "Output $output: $accepted")
    }

    /** Voice channel of a Bluetooth headset on Android 11 and older. */
    @Suppress("DEPRECATION")
    private fun legacyBluetooth(on: Boolean) {
        if (on == legacyBluetoothOn) return
        legacyBluetoothOn = on
        if (on) audioManager.startBluetoothSco() else audioManager.stopBluetoothSco()
        audioManager.isBluetoothScoOn = on
    }

    /** What was asked and what Android is doing, for support. Empty without audio. */
    fun diagnosis(): String = synchronized(outputLock) {
        val playing = track
        if (!routing || playing == null) return ""
        val call = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            deviceName(audioManager.communicationDevice)
        } else {
            @Suppress("DEPRECATION")
            if (audioManager.isSpeakerphoneOn) "speaker" else "not speaker"
        }
        "asked ${selector.current.name.lowercase()} ($accepted) · mode ${audioManager.mode}" +
            " · call $call · track ${deviceName(playing.routedDevice)}" +
            " · mic ${deviceName(record?.routedDevice)}"
    }

    private fun deviceName(device: AudioDeviceInfo?): String = when (device?.type) {
        null -> "none"
        AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> "speaker"
        AudioDeviceInfo.TYPE_BUILTIN_EARPIECE -> "earpiece"
        AudioDeviceInfo.TYPE_BUILTIN_MIC -> "phone"
        in HEADPHONE_TYPES -> "headphones"
        in BLUETOOTH_TYPES -> "bluetooth"
        else -> "type ${device.type}"
    }

    private companion object {
        const val TAG = "AudioEngine"

        /** Headphones by cable or USB. */
        val HEADPHONE_TYPES = setOf(
            AudioDeviceInfo.TYPE_WIRED_HEADSET,
            AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
            AudioDeviceInfo.TYPE_USB_HEADSET,
            AudioDeviceInfo.TYPE_USB_DEVICE
        )

        /** Two-way voice headsets, classic and LE Audio. Music-only audio has no microphone. */
        val BLUETOOTH_TYPES = setOf(
            AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
            AudioDeviceInfo.TYPE_BLE_HEADSET
        )
    }
}
