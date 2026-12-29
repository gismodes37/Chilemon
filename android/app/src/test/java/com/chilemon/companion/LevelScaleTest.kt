package com.chilemon.companion

import com.chilemon.companion.audio.LevelScale
import org.junit.Assert.assertEquals
import org.junit.Test

class LevelScaleTest {

    private fun square(amplitude: Int) = ShortArray(320) { (if (it % 2 == 0) amplitude else -amplitude).toShort() }

    @Test
    fun silenceIsZero() {
        assertEquals(0f, LevelScale.of(ShortArray(320)), 0f)
        assertEquals(0f, LevelScale.of(ShortArray(0)), 0f)
    }

    @Test
    fun fullScaleIsOne() = assertEquals(1f, LevelScale.of(square(32767)), 0.001f)

    @Test
    fun minus20DbIsHalfTheMeter() = assertEquals(0.5f, LevelScale.of(square(3277)), 0.001f)

    @Test
    fun belowTheFloorIsClamped() = assertEquals(0f, LevelScale.of(square(100)), 0f)

    @Test
    fun onlyTheSamplesReadAreMeasured() {
        val half = square(32767)
        half.fill(0, 160, 320)
        assertEquals(1f, LevelScale.of(half, 160), 0.001f)
    }
}
