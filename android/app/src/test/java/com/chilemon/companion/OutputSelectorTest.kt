package com.chilemon.companion

import com.chilemon.companion.audio.AudioOutput.EARPIECE
import com.chilemon.companion.audio.AudioOutput.HEADPHONES
import com.chilemon.companion.audio.AudioOutput.SPEAKER
import com.chilemon.companion.audio.OutputSelector
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OutputSelectorTest {

    private fun phone(selector: OutputSelector = OutputSelector()) =
        selector.apply { devicesChanged(earpiece = true, headphones = false) }

    @Test
    fun startsOnTheSpeaker() {
        assertEquals(SPEAKER, phone().current)
        assertEquals(listOf(SPEAKER, EARPIECE), phone().available)
    }

    @Test
    fun remembersTheSavedOutput() {
        assertEquals(EARPIECE, phone(OutputSelector(EARPIECE)).current)
        assertEquals(SPEAKER, phone(OutputSelector(HEADPHONES)).current)
    }

    @Test
    fun pluggingHeadphonesMovesTheAudioAndUnpluggingReturnsIt() {
        val selector = phone()
        selector.choose(EARPIECE)
        selector.devicesChanged(earpiece = true, headphones = true)
        assertEquals(HEADPHONES, selector.current)
        assertEquals(listOf(SPEAKER, HEADPHONES), selector.available)
        selector.devicesChanged(earpiece = true, headphones = false)
        assertEquals(EARPIECE, selector.current)
    }

    @Test
    fun speakerCanBeChosenWithHeadphonesPluggedIn() {
        val selector = phone()
        selector.devicesChanged(earpiece = true, headphones = true)
        assertTrue(selector.choose(SPEAKER))
        // Another device coming or going must not undo the choice.
        selector.devicesChanged(earpiece = true, headphones = true)
        assertEquals(SPEAKER, selector.current)
        assertTrue(selector.choose(HEADPHONES))
        assertEquals(HEADPHONES, selector.current)
    }

    @Test
    fun pluggingAgainUsesTheHeadphonesAgain() {
        val selector = phone()
        selector.devicesChanged(earpiece = true, headphones = true)
        selector.choose(SPEAKER)
        selector.devicesChanged(earpiece = true, headphones = false)
        selector.devicesChanged(earpiece = true, headphones = true)
        assertEquals(HEADPHONES, selector.current)
    }

    @Test
    fun whatIsNotThereCannotBeChosen() {
        val selector = phone()
        assertFalse(selector.choose(HEADPHONES))
        assertEquals(SPEAKER, selector.current)
        selector.devicesChanged(earpiece = false, headphones = false)
        assertFalse(selector.choose(EARPIECE))
        assertEquals(listOf(SPEAKER), selector.available)
    }
}
