package com.chilemon.companion

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element

/** English (fallback) and Spanish must offer the same texts with the same placeholders. */
class StringsTest {

    private val english = load("values")
    private val spanish = load("values-es")

    private fun load(folder: String): Map<String, Element> {
        val file = File("src/main/res/$folder/strings.xml")
        val nodes = DocumentBuilderFactory.newInstance().newDocumentBuilder()
            .parse(file).getElementsByTagName("string")
        return (0 until nodes.length).map { nodes.item(it) as Element }
            .associateBy { it.getAttribute("name") }
    }

    private fun placeholders(element: Element?): List<String> =
        Regex("%\\d+\\$[a-z]").findAll(element?.textContent.orEmpty()).map { it.value }.sorted().toList()

    @Test
    fun everyTranslatableTextExistsInBothLanguages() {
        val translatable = english.filterValues { it.getAttribute("translatable") != "false" }
        assertTrue(translatable.isNotEmpty())
        assertEquals(translatable.keys.sorted(), spanish.keys.sorted())
    }

    @Test
    fun placeholdersMatch() {
        for ((name, element) in spanish) {
            assertEquals(name, placeholders(english[name]), placeholders(element))
        }
    }
}
