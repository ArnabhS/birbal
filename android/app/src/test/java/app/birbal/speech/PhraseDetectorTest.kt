package app.birbal.speech

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PhraseDetectorTest {
    private val loud = ShortArray(PhraseDetector.CHUNK_SAMPLES) { if (it % 2 == 0) 6000 else -6000 }
    private val quiet = ShortArray(PhraseDetector.CHUNK_SAMPLES)

    private var clock = 0L
    private val events = mutableListOf<String>()
    private var appended = 0

    private val detector = PhraseDetector(
        openPhrase = {
            events += "open"
            object : PhraseDetector.Phrase {
                override fun append(chunk: ShortArray) { appended++ }
                override fun commit(endedAt: Long) { events += "commit@$endedAt" }
                override fun cancel() { events += "cancel" }
            }
        },
        onLevel = {},
        now = { clock },
    )

    private fun feed(chunk: ShortArray, times: Int) = repeat(times) {
        clock += PhraseDetector.CHUNK_MS
        detector.onChunk(chunk)
    }

    @Test fun aPhraseIsCommittedAfterThreeQuarterSecondsOfSilence() {
        feed(quiet, 4)
        feed(loud, 4)
        feed(quiet, 3)
        assertEquals(listOf("open", "commit@2000"), events)
        assertEquals(2 + 3 + 3, appended) // the pre-roll (with the first loud chunk), the speech, the silence
    }

    @Test fun silenceAloneOpensNothing() {
        feed(quiet, 20)
        assertTrue(events.isEmpty())
    }

    @Test fun aQuarterSecondOfSpeechIsJustEnough() {
        feed(quiet, 2)
        detector.onChunk(loud.copyOf().also { clock += 250 })
        feed(quiet, 3)
        assertEquals(listOf("open", "commit@750"), events)
    }

    @Test fun whileBirbalSpeaksAPhraseInProgressIsDropped() {
        feed(loud, 2)
        detector.paused = true
        feed(loud, 1)
        assertEquals(listOf("open", "cancel"), events)
        feed(loud, 3)
        assertEquals(listOf("open", "cancel"), events)
    }

    @Test fun stoppingCommitsThePhraseInProgress() {
        feed(loud, 3)
        detector.stop()
        assertEquals(listOf("open", "commit@750"), events)
    }

    @Test fun aLongPhraseIsCutAtFifteenSeconds() {
        feed(loud, 70)
        assertEquals("commit@14750", events[1]) // 15 s with the pre-roll
    }
}
