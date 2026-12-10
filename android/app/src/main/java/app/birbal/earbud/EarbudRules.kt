package app.birbal.earbud

/**
 * Earbud control, the decision part: a media key, the current state and the clock go in, a
 * decision comes out. Port of the web app's frontend/src/lib/earbud_core.js, same rules, so
 * both apps behave alike. No Android here, so it is unit tested on the JVM.
 *
 * A binding table says which key triggers which action, so any source of media keys (earbuds,
 * a wired headset, a car stereo) works. Double tap = next track = listen; triple tap =
 * previous track = the borrower's "haan" on an open read-back. Brands differ, so it can be learned.
 */
enum class Action { TOGGLE, CONFIRM }

enum class MediaKey { PLAY, PAUSE, PLAY_PAUSE, HEADSET_HOOK, NEXT, PREVIOUS, FAST_FORWARD, REWIND, STOP }

enum class Outcome { TOGGLE, CONFIRM, NOTHING, KEEPALIVE, IGNORE }

data class EarbudState(
    val lastListenAt: Long = Long.MIN_VALUE / 2,
    val lastConfirmAt: Long = Long.MIN_VALUE / 2,
    val inFlightUntil: Long = Long.MIN_VALUE / 2,
)

/** What the app knows right now: armed, the bindings, the read-back waiting (and since when). */
data class EarbudContext(
    val armed: Boolean,
    val bindings: Map<MediaKey, Action> = DEFAULT_BINDINGS,
    val readbackFingerprint: String? = null,
    val readbackSince: Long? = null,
)

data class Decision(val outcome: Outcome, val state: EarbudState, val fingerprint: String? = null)

val DEFAULT_BINDINGS: Map<MediaKey, Action> = mapOf(MediaKey.NEXT to Action.TOGGLE, MediaKey.PREVIOUS to Action.CONFIRM)

/** Keys a single tap sends. Never bound: ignored, but they keep our media session alive. */
val SINGLE_TAP_KEYS = setOf(MediaKey.PLAY, MediaKey.PAUSE, MediaKey.PLAY_PAUSE, MediaKey.HEADSET_HOOK)

val BINDABLE_KEYS = setOf(MediaKey.NEXT, MediaKey.PREVIOUS, MediaKey.FAST_FORWARD, MediaKey.REWIND, MediaKey.STOP)

const val COOLDOWN_LISTEN_MS = 700L // one gesture can arrive twice; a second tap can follow at once
const val COOLDOWN_CONFIRM_MS = 2500L
const val MIN_READBACK_MS = 1500L // a stray key while the read-back is still appearing can't sign
const val START_TIMEOUT_MS = 4000L // the mic must be open by then, or the start counts as failed

/** What a media key means right now. [now] is milliseconds on the same clock as readbackSince. */
fun decide(state: EarbudState, key: MediaKey, ctx: EarbudContext, now: Long): Decision {
    if (!ctx.armed) return Decision(Outcome.IGNORE, state)
    return when (ctx.bindings[key]) {
        Action.TOGGLE ->
            if (now - state.lastListenAt < COOLDOWN_LISTEN_MS || now < state.inFlightUntil) Decision(Outcome.IGNORE, state)
            else Decision(Outcome.TOGGLE, state.copy(lastListenAt = now, inFlightUntil = now + START_TIMEOUT_MS))
        Action.CONFIRM -> when {
            now - state.lastConfirmAt < COOLDOWN_CONFIRM_MS -> Decision(Outcome.IGNORE, state)
            ctx.readbackFingerprint == null -> Decision(Outcome.NOTHING, state)
            now - (ctx.readbackSince ?: Long.MIN_VALUE / 2) < MIN_READBACK_MS -> Decision(Outcome.IGNORE, state)
            else -> Decision(Outcome.CONFIRM, state.copy(lastConfirmAt = now), ctx.readbackFingerprint)
        }
        null -> if (key in SINGLE_TAP_KEYS) Decision(Outcome.KEEPALIVE, state) else Decision(Outcome.IGNORE, state)
    }
}

/** A start or stop finished (either way): the next double tap may act at once. */
fun settle(state: EarbudState) = state.copy(inFlightUntil = Long.MIN_VALUE / 2)

/** Two different bindable keys, one per action, or the earbuds can't tell the gestures apart. */
fun validMapping(start: MediaKey?, confirm: MediaKey?): Boolean =
    start != null && confirm != null && start in BINDABLE_KEYS && confirm in BINDABLE_KEYS && start != confirm

fun bindingsOf(start: MediaKey, confirm: MediaKey) = mapOf(start to Action.TOGGLE, confirm to Action.CONFIRM)
