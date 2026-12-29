package com.chilemon.companion.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.util.AttributeSet
import android.view.View
import androidx.core.content.ContextCompat
import com.chilemon.companion.R

/** Segmented audio meter. [setLevel] may be called from any thread. */
class LevelMeterView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null
) : View(context, attrs) {

    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val gap = 3f * resources.displayMetrics.density
    private val radius = resources.displayMetrics.density

    @Volatile
    private var target = 0f
    private var shown = 0f
    private var onColor = ContextCompat.getColor(context, R.color.cielo)
    private var offColor = ContextCompat.getColor(context, R.color.nivel_apagado)

    fun setLevel(level: Float) {
        target = level.coerceIn(0f, 1f)
        postInvalidateOnAnimation()
    }

    fun setTransmitting(tx: Boolean) {
        onColor = ContextCompat.getColor(context, if (tx) R.color.blanco else R.color.cielo)
        offColor = ContextCompat.getColor(
            context, if (tx) R.color.tx_nivel_apagado else R.color.nivel_apagado
        )
        target = 0f
        shown = 0f
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        // Jump up with the voice, fall back smoothly.
        shown = if (target > shown) target else maxOf(target, shown - FALL)
        val lit = Math.round(shown * SEGMENTS)
        val w = (width - gap * (SEGMENTS - 1)) / SEGMENTS
        for (i in 0 until SEGMENTS) {
            paint.color = if (i < lit) onColor else offColor
            val x = i * (w + gap)
            canvas.drawRoundRect(x, 0f, x + w, height.toFloat(), radius, radius, paint)
        }
        if (shown > target) postInvalidateOnAnimation()
    }

    private companion object {
        const val SEGMENTS = 32
        const val FALL = 0.03f
    }
}
