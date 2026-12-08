package com.chilemon.companion.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * JVM unit tests for the bridge wire protocol.
 *
 * The bridge serializes with Python's `json.dumps`, which emits
 * `{"type": "audio", ...}` — a SPACE after the colon. The app used to detect
 * receive audio with `text.contains("\"type\":\"audio\"")`, so every RX frame
 * was silently dropped and the phone could transmit but never play. These
 * tests pin parsing by JSON type, against the exact bytes the bridge sends.
 */
class BridgeMessageTest {

    @Test
    fun parsesAudioFrameWithPythonSpacing() {
        val message = BridgeMessage.parse("""{"type": "audio", "data": "0000803f", "rate": 16000}""")
        assertTrue(message is BridgeMessage.Audio)
        assertEquals("0000803f", (message as BridgeMessage.Audio).data)
    }

    @Test
    fun parsesAudioFrameWithoutSpacing() {
        val message = BridgeMessage.parse("""{"type":"audio","data":"deadbeef","rate":16000}""")
        assertTrue(message is BridgeMessage.Audio)
        assertEquals("deadbeef", (message as BridgeMessage.Audio).data)
    }

    @Test
    fun parsesStatusWithLinks() {
        val message = BridgeMessage.parse(
            """{"type": "status", "ami_connected": true, "in_call": true, "ptt_active": false, "links": ["55553"]}"""
        )
        assertTrue(message is BridgeMessage.Status)
        val status = message as BridgeMessage.Status
        assertEquals(listOf("55553"), status.links)
        assertTrue(status.inCall)
        assertTrue(!status.pttActive)
    }

    @Test
    fun parsesStatusWithoutLinks() {
        val message = BridgeMessage.parse("""{"type": "status", "in_call": false, "links": []}""")
        assertEquals(emptyList<String>(), (message as BridgeMessage.Status).links)
    }

    @Test
    fun parsesSuccessfulLinkResult() {
        val message = BridgeMessage.parse(
            """{"type": "link_result", "action": "connect", "node": "55553", "ok": true, "links": ["55553"], "error": null}"""
        )
        assertTrue(message is BridgeMessage.LinkResult)
        val result = message as BridgeMessage.LinkResult
        assertEquals("connect", result.action)
        assertEquals("55553", result.node)
        assertTrue(result.ok)
        assertEquals(listOf("55553"), result.links)
        assertNull(result.error)
    }

    @Test
    fun parsesFailedLinkResultWithError() {
        val message = BridgeMessage.parse(
            """{"type": "link_result", "action": "connect", "node": "55553", "ok": false, "links": [], "error": "node 55553 is not allowed by NODE_WHITELIST"}"""
        )
        val result = message as BridgeMessage.LinkResult
        assertTrue(!result.ok)
        assertEquals("node 55553 is not allowed by NODE_WHITELIST", result.error)
    }

    @Test
    fun parsesPong() {
        assertEquals(BridgeMessage.Pong, BridgeMessage.parse("""{"type": "pong"}"""))
    }

    @Test
    fun malformedJsonIsNotAudio() {
        assertEquals(BridgeMessage.Unknown(""), BridgeMessage.parse("not json at all"))
    }

    @Test
    fun unknownTypeIsIgnoredNotMisread() {
        assertEquals(BridgeMessage.Unknown("whatever"), BridgeMessage.parse("""{"type": "whatever"}"""))
    }
}
