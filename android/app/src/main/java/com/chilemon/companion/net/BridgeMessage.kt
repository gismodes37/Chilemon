package com.chilemon.companion.net

import org.json.JSONArray
import org.json.JSONObject

/**
 * Messages the bridge sends over `/ws`, parsed by JSON type.
 *
 * The bridge serializes with Python's `json.dumps`, which puts a space after
 * the colon (`{"type": "audio", ...}`). Matching a compact substring like
 * `"type":"audio"` therefore never matched, and every received audio frame was
 * dropped. Parsing the JSON is the only safe contract.
 */
sealed class BridgeMessage {

    /** Receive audio: hex-encoded float32 PCM. */
    data class Audio(val data: String) : BridgeMessage()

    /** Bridge status broadcast, including the node links it last observed. */
    data class Status(
        val inCall: Boolean,
        val pttActive: Boolean,
        val links: List<String>
    ) : BridgeMessage()

    /** Answer to `{"type":"link"}`, with the state the bridge actually observed. */
    data class LinkResult(
        val action: String,
        val node: String,
        val ok: Boolean,
        val links: List<String>,
        val error: String?
    ) : BridgeMessage()

    /** Keepalive reply. */
    object Pong : BridgeMessage()

    /** Anything else (or unparsable input) — never mistaken for audio. */
    data class Unknown(val type: String) : BridgeMessage()

    companion object {

        fun parse(text: String): BridgeMessage {
            val json = try {
                JSONObject(text)
            } catch (_: Exception) {
                return Unknown("")
            }

            return when (val type = json.optString("type")) {
                "audio" -> json.optString("data")
                    .takeIf { it.isNotEmpty() }
                    ?.let { Audio(it) }
                    ?: Unknown(type)

                "status" -> Status(
                    inCall = json.optBoolean("in_call") || json.optBoolean("active_call"),
                    pttActive = json.optBoolean("ptt_active"),
                    links = stringList(json.optJSONArray("links"))
                )

                "link_result" -> LinkResult(
                    action = json.optString("action"),
                    node = json.optString("node"),
                    ok = json.optBoolean("ok"),
                    links = stringList(json.optJSONArray("links")),
                    // Android's org.json turns a JSON null into the text "null".
                    error = json.optString("error")
                        .takeIf { it.isNotEmpty() && !json.isNull("error") }
                )

                "pong" -> Pong

                else -> Unknown(type)
            }
        }

        private fun stringList(array: JSONArray?): List<String> {
            if (array == null) return emptyList()
            return (0 until array.length()).mapNotNull { index ->
                array.optString(index).takeIf { it.isNotEmpty() }
            }
        }
    }
}
