package app.birbal.earbud

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Mirrors frontend/src/lib/earbud_core.test.js, so the app's earbuds follow the web's rules. */
class EarbudRulesTest {
    private val armed = EarbudContext(armed = true)
    private val start = EarbudState()

    @Test fun doubleTapTogglesListening() {
        assertEquals(Outcome.TOGGLE, decide(start, MediaKey.NEXT, armed, 10_000).outcome)
    }

    @Test fun aSecondDoubleTapInsideTheCooldownIsIgnored() {
        val first = decide(start, MediaKey.NEXT, armed, 10_000)
        val settled = settle(first.state)
        assertEquals(Outcome.IGNORE, decide(settled, MediaKey.NEXT, armed, 10_300).outcome)
        assertEquals(Outcome.TOGGLE, decide(settled, MediaKey.NEXT, armed, 10_800).outcome)
    }

    @Test fun whileAStartIsInFlightFurtherDoubleTapsAreIgnoredUntilItSettles() {
        val first = decide(start, MediaKey.NEXT, armed, 10_000)
        assertEquals(Outcome.IGNORE, decide(first.state, MediaKey.NEXT, armed, 12_000).outcome)
        assertEquals(Outcome.TOGGLE, decide(settle(first.state), MediaKey.NEXT, armed, 12_000).outcome)
        assertEquals(Outcome.TOGGLE, decide(first.state, MediaKey.NEXT, armed, 14_001).outcome)
    }

    @Test fun singleTapKeysAreKeptAliveNeverActedOn() {
        for (key in SINGLE_TAP_KEYS) assertEquals(Outcome.KEEPALIVE, decide(start, key, armed, 10_000).outcome)
    }

    @Test fun nothingHappensWhenNotArmed() {
        assertEquals(Outcome.IGNORE, decide(start, MediaKey.NEXT, EarbudContext(armed = false), 10_000).outcome)
    }

    @Test fun tripleTapWithNoReadbackWaitingIsANoOp() {
        assertEquals(Outcome.NOTHING, decide(start, MediaKey.PREVIOUS, armed, 10_000).outcome)
    }

    @Test fun tripleTapConfirmsTheWaitingReadbackWithItsFingerprint() {
        val ctx = armed.copy(readbackFingerprint = "ab".repeat(32), readbackSince = 1_000)
        val d = decide(start, MediaKey.PREVIOUS, ctx, 10_000)
        assertEquals(Outcome.CONFIRM, d.outcome)
        assertEquals("ab".repeat(32), d.fingerprint)
    }

    @Test fun tripleTapRightAfterTheReadbackAppearsIsIgnored() {
        val ctx = armed.copy(readbackFingerprint = "f", readbackSince = 9_000)
        assertEquals(Outcome.IGNORE, decide(start, MediaKey.PREVIOUS, ctx, 10_000).outcome)
    }

    @Test fun aSecondConfirmInsideTheCooldownIsIgnored() {
        val ctx = armed.copy(readbackFingerprint = "f", readbackSince = 0)
        val first = decide(start, MediaKey.PREVIOUS, ctx, 10_000)
        assertEquals(Outcome.IGNORE, decide(first.state, MediaKey.PREVIOUS, ctx, 12_000).outcome)
        assertEquals(Outcome.CONFIRM, decide(first.state, MediaKey.PREVIOUS, ctx, 12_500).outcome)
    }

    @Test fun confirmAndListenCooldownsAreIndependent() {
        val ctx = armed.copy(readbackFingerprint = "f", readbackSince = 0)
        val listen = decide(start, MediaKey.NEXT, ctx, 10_000)
        assertEquals(Outcome.CONFIRM, decide(listen.state, MediaKey.PREVIOUS, ctx, 10_100).outcome)
    }

    @Test fun theBindingTableCanSwapTheGesturesAndUnboundKeysDoNothing() {
        val ctx = armed.copy(bindings = bindingsOf(MediaKey.PREVIOUS, MediaKey.NEXT))
        assertEquals(Outcome.TOGGLE, decide(start, MediaKey.PREVIOUS, ctx, 10_000).outcome)
        assertEquals(Outcome.NOTHING, decide(start, MediaKey.NEXT, ctx, 10_000).outcome)
        assertEquals(Outcome.IGNORE, decide(start, MediaKey.FAST_FORWARD, ctx, 10_000).outcome)
    }

    @Test fun aMappingIsValidOnlyWithTwoDifferentBindableKeys() {
        assertTrue(validMapping(MediaKey.NEXT, MediaKey.PREVIOUS))
        assertFalse(validMapping(MediaKey.NEXT, MediaKey.NEXT))
        assertFalse(validMapping(MediaKey.PLAY, MediaKey.NEXT))
        assertFalse(validMapping(null, MediaKey.NEXT))
    }
}
