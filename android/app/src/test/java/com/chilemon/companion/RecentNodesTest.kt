package com.chilemon.companion

import com.chilemon.companion.ui.RecentNodes
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RecentNodesTest {

    @Test
    fun newestGoesFirstWithoutRepeating() {
        assertEquals("49345,55553", RecentNodes.add("55553,49345", "49345"))
        assertEquals("55553", RecentNodes.add(null, "55553"))
    }

    @Test
    fun keepsOnlyTheLastFive() {
        assertEquals("6,5,4,3,2", RecentNodes.add("5,4,3,2,1", "6"))
    }

    @Test
    fun linkedNodesAreListedFirst() {
        assertEquals(listOf("2", "1"), RecentNodes.rows("1,2", listOf("2")))
        assertEquals(listOf("9"), RecentNodes.rows("", listOf("9")))
    }

    @Test
    fun ignoresGarbage() {
        assertEquals(emptyList<String>(), RecentNodes.parse(",abc,"))
        assertTrue(RecentNodes.isNode("55553"))
        assertFalse(RecentNodes.isNode(""))
        assertFalse(RecentNodes.isNode("55 553"))
    }
}
