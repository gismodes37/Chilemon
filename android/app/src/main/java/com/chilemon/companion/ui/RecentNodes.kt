package com.chilemon.companion.ui

/** Last nodes the operator linked, newest first. Stored as "55553,49345". */
object RecentNodes {

    private const val MAX = 5

    fun parse(stored: String?): List<String> =
        stored.orEmpty().split(',').filter { isNode(it) }.distinct().take(MAX)

    fun add(stored: String?, node: String): String =
        (listOf(node) + parse(stored)).distinct().take(MAX).joinToString(",")

    /** Linked nodes first, so what is on the air is always at the top. */
    fun rows(stored: String?, linked: List<String>): List<String> =
        (linked + parse(stored)).distinct()

    fun isNode(text: String): Boolean = text.isNotEmpty() && text.all { it in '0'..'9' }
}
