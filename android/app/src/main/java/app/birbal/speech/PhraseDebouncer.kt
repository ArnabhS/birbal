package app.birbal.speech

/**
 * Holds a finished phrase briefly before it goes to Birbal, like a search box waits for typing
 * to stop. Port of the web app's frontend/src/lib/debounce.js, same rules: a phrase waits
 * [holdMs]; if words start again (interim text, not sound) the parts go as one phrase. It sends
 * at [maxParts] parts, after [maxHoldMs] held, [speakingWaitMs] after words started with no final
 * text, or at once on [flush]. [cancel] drops it (New deal). Typed text and demo lines are not held.
 */
class PhraseDebouncer(
    private val send: (text: String, endedAt: Long) -> Unit,
    private val onHeld: (text: String) -> Unit = {},
    private val timers: Timers,
    private val now: () -> Long,
    private val holdMs: Long = HOLD_MS,
    private val maxParts: Int = MAX_PARTS,
    private val maxHoldMs: Long = MAX_HOLD_MS,
    private val speakingWaitMs: Long = SPEAKING_WAIT_MS,
) {
    /** Schedules one callback; the returned function cancels it. */
    fun interface Timers {
        fun after(ms: Long, block: () -> Unit): () -> Unit
    }

    private val parts = mutableListOf<String>()
    private var endedAt = 0L
    private var firstAt = 0L
    private var cancelTimer: (() -> Unit)? = null

    val text: String get() = parts.joinToString(" ")

    /** A phrase's final text arrived. */
    fun final(text: String, endedAt: Long) {
        val clean = text.trim()
        if (clean.isEmpty()) return
        if (parts.isEmpty()) firstAt = now()
        parts += clean
        this.endedAt = endedAt
        if (parts.size >= maxParts || left() <= 0) {
            flush()
            return
        }
        onHeld(this.text)
        arm(holdMs)
    }

    /** Words are arriving again (interim text): wait for them instead of sending. */
    fun speaking() {
        if (parts.isNotEmpty()) arm(speakingWaitMs)
    }

    /** Send what is held now (listening stopped, or a limit reached). */
    fun flush() {
        clear()
        if (parts.isEmpty()) return
        val joined = text
        parts.clear()
        onHeld("")
        send(joined, endedAt)
    }

    /** Drop what is held (a new deal started). */
    fun cancel() {
        clear()
        if (parts.isEmpty()) return
        parts.clear()
        onHeld("")
    }

    private fun left() = maxHoldMs - (now() - firstAt)

    private fun arm(ms: Long) {
        clear()
        cancelTimer = timers.after(ms.coerceAtMost(left()).coerceAtLeast(0)) {
            cancelTimer = null
            flush()
        }
    }

    private fun clear() {
        cancelTimer?.invoke()
        cancelTimer = null
    }

    companion object {
        const val HOLD_MS = 700L
        const val MAX_PARTS = 3
        const val MAX_HOLD_MS = 8000L
        const val SPEAKING_WAIT_MS = 3000L
    }
}
