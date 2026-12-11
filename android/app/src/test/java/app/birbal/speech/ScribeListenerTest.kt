package app.birbal.speech

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ScribeListenerTest {
    private val loud = ShortArray(PhraseDetector.CHUNK_SAMPLES) { if (it % 2 == 0) 6000 else -6000 }
    private val quiet = ShortArray(PhraseDetector.CHUNK_SAMPLES)

    private var clock = 0L
    private val timers = mutableListOf<Pair<Long, () -> Unit>>()
    private val interims = mutableListOf<String>()
    private val finals = mutableListOf<Pair<String, Long>>()
    private val fatals = mutableListOf<SpeechFailure>()
    private var started = 0

    /** One fake connection the test controls. */
    private inner class FakeConn(
        val onOpen: (ScribeListener.Socket) -> Unit,
        val onMessage: (String) -> Unit,
        val onClosed: (String) -> Unit,
        val onError: (String) -> Unit,
    ) : ScribeListener.Socket {
        val sent = mutableListOf<JSONObject>()
        var closed = false
        override fun send(text: String) { sent += JSONObject(text) }
        override fun close() { closed = true }
        fun open() = onOpen(this)
        fun say(type: String, text: String = "") = onMessage(JSONObject().put("message_type", type).put("text", text).toString())
        val commits get() = sent.count { it.getBoolean("commit") }
    }

    private val conns = mutableListOf<FakeConn>()
    private var onChunk: ((ShortArray) -> Unit)? = null
    private var micError: Exception? = null

    private val scribe = ScribeListener(
        connector = { onOpen, onMessage, onClosed, onError -> conns += FakeConn(onOpen, onMessage, onClosed, onError) },
        mic = object : ScribeListener.Mic {
            override fun start(onChunk: (ShortArray) -> Unit) {
                micError?.let { throw it }
                this@ScribeListenerTest.onChunk = onChunk
            }
            override fun stop() { onChunk = null }
        },
        onInterim = { interims += it },
        onFinal = { text, at -> finals += text to at },
        onLevel = {},
        onStarted = { started++ },
        onFatal = { fatals += it },
        timers = { ms, block -> val t = (clock + ms) to block; timers += t; { timers.remove(t) } },
        now = { clock },
    )

    private fun feed(chunk: ShortArray, times: Int) = repeat(times) {
        clock += PhraseDetector.CHUNK_MS
        onChunk!!(chunk)
    }

    private fun runTimers() {
        val due = timers.toList()
        timers.clear()
        due.forEach { it.second() }
    }

    private fun listening(): FakeConn {
        scribe.start("hi-IN")
        conns.last().open()
        return conns.last()
    }

    @Test fun theMicStartsOnlyOnceScribeIsConnected() {
        scribe.start("hi-IN")
        assertEquals(0, started)
        conns[0].open()
        assertEquals(1, started)
    }

    @Test fun aPhraseIsStreamedThenCommittedAndItsTextGoesOnWithWhenTheSpeechEnded() {
        val conn = listening()
        feed(loud, 4)
        conn.say("partial_transcript", " bees hazaar ")
        feed(quiet, 3)
        assertEquals(listOf("bees hazaar"), interims)
        assertEquals(1, conn.commits)
        conn.say("committed_transcript", "Bees hazaar, teen rupaye sainkda.")
        assertEquals(listOf("Bees hazaar, teen rupaye sainkda." to 1000L), finals)
    }

    @Test fun audioIsSentAsLittleEndianPcmAt16kHz() {
        val conn = listening()
        feed(loud, 1)
        val chunk = conn.sent.first()
        assertEquals("input_audio_chunk", chunk.getString("message_type"))
        assertEquals(16000, chunk.getInt("sample_rate"))
        assertEquals(ScribeListener.pcm16Base64(loud), chunk.getString("audio_base_64"))
        assertEquals("cBc=", ScribeListener.pcm16Base64(shortArrayOf(6000))) // 0x1770, low byte first
    }

    @Test fun breathAndCoughsAreNotPhrases() {
        val conn = listening()
        feed(loud, 2); feed(quiet, 3)
        conn.say("partial_transcript", "hmm")
        conn.say("committed_transcript", "(cough)")
        assertTrue(interims.isEmpty())
        assertTrue(finals.isEmpty())
    }

    @Test fun whatTheMicHeardWhileBirbalSpokeIsDropped() {
        val conn = listening()
        feed(loud, 2)
        scribe.pause()
        feed(loud, 1) // the half-heard phrase is committed so it isn't glued onto the next
        conn.say("committed_transcript", "Birbal's own whisper")
        assertTrue(finals.isEmpty())
    }

    @Test fun aKeyWithoutSpeechToTextFallsBackAtOnce() {
        scribe.start("hi-IN")
        conns[0].onError("token 502")
        assertEquals(listOf(SpeechFailure.CLOUD_FAILED), fatals)
        assertEquals(0, started)
    }

    @Test fun outOfCreditsFallsBackAtOnce() {
        val conn = listening()
        conn.say("quota_exceeded")
        assertEquals(listOf(SpeechFailure.CLOUD_FAILED), fatals)
        assertEquals(null, onChunk) // the mic is off
    }

    @Test fun oneMissingFinalIsABlipTwoFallBack() {
        val conn = listening()
        feed(loud, 2); feed(quiet, 3)
        runTimers() // no final text in 5 s
        assertTrue(fatals.isEmpty())
        feed(loud, 2); feed(quiet, 3)
        runTimers()
        assertEquals(listOf(SpeechFailure.CLOUD_FAILED), fatals)
        assertEquals(2, conn.commits)
    }

    @Test fun afterAQuietSpellTheNextPhraseReconnectsAndItsAudioWaits() {
        val first = listening()
        first.onClosed("closed 1000") // ElevenLabs closes after ~20 s of quiet
        feed(loud, 2)
        assertEquals(2, conns.size)
        val second = conns[1]
        assertTrue(second.sent.isEmpty())
        second.open()
        assertEquals(2, second.sent.size) // the queued speech
        assertEquals(1, started) // the mic didn't restart
    }

    @Test fun stoppingCommitsTheLastPhraseAndWaitsForItsText() {
        val conn = listening()
        feed(loud, 3)
        scribe.stop()
        assertEquals(1, conn.commits)
        assertFalse(conn.closed)
        conn.say("committed_transcript", "kitna baaki hai")
        assertEquals("kitna baaki hai", finals.single().first)
        runTimers()
        assertTrue(conn.closed)
    }

    @Test fun noMicPermissionIsReported() {
        micError = SecurityException("no")
        listening()
        assertEquals(listOf(SpeechFailure.NO_PERMISSION), fatals)
        assertTrue(conns[0].closed)
    }
}
