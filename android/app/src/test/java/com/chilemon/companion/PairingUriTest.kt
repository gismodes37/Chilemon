package com.chilemon.companion

import com.chilemon.companion.pairing.PairingUri
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * JVM unit tests for the QR pairing payload the dashboard renders.
 *
 * The QR text is `chilemon://pair?host=<host>&token=<user:hex>`; the app must
 * accept it, decode the URL-encoded token, and reject anything else. Pure
 * Kotlin so it runs without a device.
 */
class PairingUriTest {

    @Test
    fun parsesEncodedToken() {
        val pairing = PairingUri.parse(
            "chilemon://pair?host=192.168.1.50&token=admin%3A0f1e2d3c4b5a6978"
        )
        assertEquals("192.168.1.50", pairing?.host)
        assertEquals("admin:0f1e2d3c4b5a6978", pairing?.token)
    }

    @Test
    fun parsesHostWithPortAndRawColon() {
        val pairing = PairingUri.parse("chilemon://pair?host=192.168.1.50:9091&token=admin:abcdef")
        assertEquals("192.168.1.50:9091", pairing?.host)
        assertEquals("admin:abcdef", pairing?.token)
    }

    @Test
    fun toleratesSurroundingWhitespace() {
        val pairing = PairingUri.parse("  chilemon://pair?host=10.0.0.5&token=user%3Aaa  ")
        assertEquals("10.0.0.5", pairing?.host)
        assertEquals("user:aa", pairing?.token)
    }

    @Test
    fun rejectsWrongScheme() {
        assertNull(PairingUri.parse("https://pair?host=10.0.0.5&token=user%3Aaa"))
    }

    @Test
    fun rejectsWrongAuthority() {
        assertNull(PairingUri.parse("chilemon://other?host=10.0.0.5&token=user%3Aaa"))
    }

    @Test
    fun rejectsMissingToken() {
        assertNull(PairingUri.parse("chilemon://pair?host=10.0.0.5"))
    }

    @Test
    fun rejectsBlankHost() {
        assertNull(PairingUri.parse("chilemon://pair?host=&token=user%3Aaa"))
    }

    @Test
    fun rejectsPlainText() {
        assertNull(PairingUri.parse("192.168.1.50"))
    }
}
