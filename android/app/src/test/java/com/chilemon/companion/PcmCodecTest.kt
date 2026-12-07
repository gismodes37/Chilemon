package com.chilemon.companion

import com.chilemon.companion.audio.PcmCodec
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * JVM unit tests for the `/ws` audio codec. These run without a device
 * (`./gradlew :app:testDebugUnitTest`) and pin the wire format the Pi bridge
 * expects: little-endian float32 hex.
 */
class PcmCodecTest {

    @Test
    fun floatToHex_knownHalf() {
        // 0.5f -> IEEE-754 0x3F000000 -> little-endian bytes 00 00 00 3F
        assertEquals("0000003f", PcmCodec.floatArrayToHex(floatArrayOf(0.5f)))
    }

    @Test
    fun floatToHex_knownOne() {
        // 1.0f -> IEEE-754 0x3F800000 -> little-endian bytes 00 00 80 3F
        assertEquals("0000803f", PcmCodec.floatArrayToHex(floatArrayOf(1.0f)))
    }

    @Test
    fun hexRoundTrip() {
        val samples = floatArrayOf(0f, 0.5f, -0.5f, 1f, -1f, 0.123f)
        val hex = PcmCodec.floatArrayToHex(samples)
        assertArrayEquals(samples, PcmCodec.hexToFloatArray(hex), 1e-6f)
    }

    @Test
    fun pcm16RoundTrip() {
        val samples = floatArrayOf(0f, 0.5f, -0.5f)
        assertArrayEquals(samples, PcmCodec.pcm16ToFloat(PcmCodec.floatToPcm16(samples)), 1e-3f)
    }
}
