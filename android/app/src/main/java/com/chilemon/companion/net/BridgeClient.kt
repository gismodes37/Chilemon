package com.chilemon.companion.net

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.TimeUnit

/**
 * Thin WebSocket client for the ChileMon WebRTC bridge `/ws` endpoint.
 *
 * The bridge does all the hard work server-side (AMI Originate, IAX2 to
 * Asterisk, audio transcoding). This client only speaks the JSON protocol:
 *
 *   -> {"type":"ptt","action":"key"|"unkey"}
 *   -> {"type":"audio_tx","data":"<hex float32 PCM>","rate":16000}
 *   -> {"type":"dtmf","digit":"5"}
 *   -> {"type":"ping"}
 *   <- {"type":"audio","data":"<hex float32 PCM>","rate":16000}
 *   <- {"type":"pong"}
 *   <- status broadcasts
 *
 * NOTE: pass an http(s):// URL to [connect]; OkHttp upgrades it to a WebSocket.
 */
class BridgeClient(private val listener: Listener) {

    interface Listener {
        fun onOpen()
        fun onClosed(code: Int, reason: String)
        fun onMessage(text: String)
        fun onFailure(t: Throwable)
    }

    private val client = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    private var ws: WebSocket? = null

    /**
     * Set by [close]. The goodbye of a socket we already replaced arrives late;
     * delivering it would tear down the session that took its place.
     */
    @Volatile
    private var closed = false

    fun connect(url: String) {
        val request = Request.Builder().url(url).build()
        ws = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                if (!closed) listener.onOpen()
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                if (!closed) listener.onMessage(text)
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                // Without our half of the goodbye onClosed never comes and the
                // screen keeps saying it is connected.
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                if (!closed) listener.onClosed(code, reason)
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                if (!closed) listener.onFailure(t)
            }
        })
    }

    fun send(json: String): Boolean = ws?.send(json) ?: false

    fun pttKey(): Boolean = send("""{"type":"ptt","action":"key"}""")

    fun pttUnkey(): Boolean = send("""{"type":"ptt","action":"unkey"}""")

    fun sendAudioTx(hex: String, rate: Int = 16000): Boolean =
        send("""{"type":"audio_tx","data":"$hex","rate":$rate}""")

    /**
     * Connects or disconnects a remote node (`action` = "connect" |
     * "disconnect"), or asks for the current state with "status".
     */
    fun sendLink(action: String, node: String): Boolean =
        send("""{"type":"link","action":"$action","node":"$node"}""")

    fun close() {
        closed = true
        ws?.close(1000, "bye")
        ws = null
        client.dispatcher.executorService.shutdown()
    }
}
