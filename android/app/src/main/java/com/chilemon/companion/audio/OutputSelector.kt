package com.chilemon.companion.audio

/** Where the radio is heard. */
enum class AudioOutput { SPEAKER, EARPIECE, HEADPHONES }

/**
 * Decides which output to use; it does not touch Android, so it can be tested.
 *
 * Headphones win when they are plugged in, because that is why someone plugs
 * them in. The operator can still go back to the speaker, and unplugging them
 * returns to the last output chosen without headphones.
 */
class OutputSelector(saved: AudioOutput = AudioOutput.SPEAKER) {

    /** Chosen output for when there are no headphones: the one worth remembering. */
    var preferred: AudioOutput =
        if (saved == AudioOutput.HEADPHONES) AudioOutput.SPEAKER else saved
        private set

    private var hasEarpiece = false
    private var hasHeadphones = false
    private var headphonesDeclined = false

    /**
     * Outputs on offer. Android cannot reliably use the earpiece while headphones
     * are plugged in, so it is not offered then.
     */
    val available: List<AudioOutput>
        get() = when {
            hasHeadphones -> listOf(AudioOutput.SPEAKER, AudioOutput.HEADPHONES)
            hasEarpiece -> listOf(AudioOutput.SPEAKER, AudioOutput.EARPIECE)
            else -> listOf(AudioOutput.SPEAKER)
        }

    val current: AudioOutput
        get() = when {
            hasHeadphones && !headphonesDeclined -> AudioOutput.HEADPHONES
            preferred in available -> preferred
            else -> AudioOutput.SPEAKER
        }

    fun devicesChanged(earpiece: Boolean, headphones: Boolean) {
        if (!headphones) headphonesDeclined = false
        hasEarpiece = earpiece
        hasHeadphones = headphones
    }

    /** Returns false, changing nothing, when [output] is not on offer. */
    fun choose(output: AudioOutput): Boolean {
        if (output !in available) return false
        headphonesDeclined = hasHeadphones && output != AudioOutput.HEADPHONES
        if (output != AudioOutput.HEADPHONES) preferred = output
        return true
    }
}
