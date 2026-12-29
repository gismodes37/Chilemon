package com.chilemon.companion.audio

import kotlin.math.log10
import kotlin.math.sqrt

/** Audio level on the meter's scale: 0 = -40 dB or less, 1 = full scale. */
object LevelScale {

    private const val FLOOR_DB = -40f

    fun of(samples: ShortArray, count: Int = samples.size): Float {
        if (count <= 0) return 0f
        var sum = 0.0
        for (i in 0 until count) {
            val s = samples[i] / 32768.0
            sum += s * s
        }
        val rms = sqrt(sum / count)
        if (rms <= 0.0) return 0f
        val db = 20f * log10(rms).toFloat()
        return ((db - FLOOR_DB) / -FLOOR_DB).coerceIn(0f, 1f)
    }
}
