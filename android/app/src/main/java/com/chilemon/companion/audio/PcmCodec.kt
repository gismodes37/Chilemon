package com.chilemon.companion.audio

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Audio codec helpers for the bridge `/ws` protocol.
 *
 * The bridge exchanges 16 kHz float32 PCM, hex-encoded, little-endian
 * (matches `numpy.tobytes()` on the Pi). Android's AudioRecord/AudioTrack
 * speak 16-bit PCM, so we also convert float <-> PCM16 here.
 */
object PcmCodec {

    /** Decode a hex string of little-endian float32 samples into a FloatArray. */
    fun hexToFloatArray(hex: String): FloatArray {
        val bytes = hexToBytes(hex)
        require(bytes.size % 4 == 0) { "float32 payload must be a multiple of 4 bytes" }
        val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        val out = FloatArray(bytes.size / 4)
        for (i in out.indices) {
            out[i] = bb.float
        }
        return out
    }

    /** Encode a FloatArray as little-endian float32 hex (lowercase). */
    fun floatArrayToHex(samples: FloatArray): String {
        val bb = ByteBuffer.allocate(samples.size * 4).order(ByteOrder.LITTLE_ENDIAN)
        for (sample in samples) {
            bb.putFloat(sample)
        }
        return bytesToHex(bb.array())
    }

    fun floatToPcm16(samples: FloatArray): ShortArray {
        val out = ShortArray(samples.size)
        for (i in samples.indices) {
            val clamped = samples[i].coerceIn(-1f, 1f)
            out[i] = (clamped * 32767f).toInt().toShort()
        }
        return out
    }

    fun pcm16ToFloat(samples: ShortArray): FloatArray {
        val out = FloatArray(samples.size)
        for (i in samples.indices) {
            out[i] = samples[i] / 32768f
        }
        return out
    }

    private fun hexToBytes(hex: String): ByteArray {
        require(hex.length % 2 == 0) { "hex length must be even" }
        val out = ByteArray(hex.length / 2)
        for (i in out.indices) {
            val hi = Character.digit(hex[i * 2], 16)
            val lo = Character.digit(hex[i * 2 + 1], 16)
            require(hi >= 0 && lo >= 0) { "invalid hex character" }
            out[i] = ((hi shl 4) or lo).toByte()
        }
        return out
    }

    private fun bytesToHex(bytes: ByteArray): String {
        val sb = StringBuilder(bytes.size * 2)
        for (b in bytes) {
            val v = b.toInt() and 0xFF
            sb.append(HEX[v ushr 4])
            sb.append(HEX[v and 0x0F])
        }
        return sb.toString()
    }

    private val HEX = "0123456789abcdef".toCharArray()
}
