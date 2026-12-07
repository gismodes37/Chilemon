package com.chilemon.companion.pairing

import java.net.URLDecoder

/**
 * Parses the one-time pairing payload rendered as a QR by the ChileMon
 * dashboard:
 *
 *   chilemon://pair?host=<host>&token=<user:hex>
 *
 * [host] is whatever the operator can reach the Pi by (IP, IP:port or a
 * hostname); [token] is the HMAC value produced by `/api/ptt-ws-token.php`.
 * Kept free of Android APIs so it is covered by JVM unit tests.
 */
object PairingUri {

    data class Pairing(val host: String, val token: String)

    private const val PREFIX = "chilemon://pair"

    fun parse(raw: String): Pairing? {
        val text = raw.trim()
        if (!text.startsWith(PREFIX, ignoreCase = true)) return null

        val rest = text.substring(PREFIX.length)
        val queryStart = rest.indexOf('?')
        if (queryStart < 0) return null
        // The only thing allowed between "pair" and "?" is nothing.
        if (rest.substring(0, queryStart).isNotEmpty()) return null

        var host: String? = null
        var token: String? = null
        for (part in rest.substring(queryStart + 1).split('&')) {
            val eq = part.indexOf('=')
            if (eq <= 0) continue
            val key = part.substring(0, eq)
            val value = decode(part.substring(eq + 1)).trim()
            when (key) {
                "host" -> host = value
                "token" -> token = value
            }
        }

        if (host.isNullOrEmpty() || token.isNullOrEmpty()) return null
        return Pairing(host, token)
    }

    private fun decode(value: String): String = try {
        URLDecoder.decode(value, "UTF-8")
    } catch (_: IllegalArgumentException) {
        value
    }
}
