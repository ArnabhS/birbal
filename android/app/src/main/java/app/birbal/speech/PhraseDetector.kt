package app.birbal.speech

import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Finds phrases in the microphone's sound, a port of the web's PhraseRecorder (frontend/src/lib/mic.js):
 * 16 kHz mono, 250 ms chunks, a voice-activity check against a slowly learnt noise floor. When speech
 * starts a phrase opens with the last 500 ms of pre-roll (so the first word isn't clipped), chunks are
 * appended while the person talks, and after 750 ms of silence the phrase is committed with the time
 * the speech ended. Audio stays in memory; Birbal never saves it.
 */
class PhraseDetector(
    private val openPhrase: () -> Phrase,
    private val onLevel: (Float) -> Unit,
    private val now: () -> Long,
) {
    interface Phrase {
        fun append(chunk: ShortArray)
        fun commit(endedAt: Long)
        fun cancel()
    }

    /** While Birbal is speaking: drop what the mic hears. */
    var paused = false

    private var noiseFloor = 0.005f
    private val preRoll = ArrayDeque<ShortArray>()
    private var phrase: Phrase? = null
    private var speechMs = 0
    private var silenceMs = 0
    private var phraseMs = 0

    fun onChunk(chunk: ShortArray) {
        if (paused) {
            // Birbal is speaking: drop what the mic hears, and any half-heard phrase.
            phrase?.cancel()
            reset()
            return
        }
        val volume = rms(chunk)
        val isSpeech = volume > max(0.012f, noiseFloor * 2.5f)
        onLevel(min(1f, volume * 8))
        if (!isSpeech) noiseFloor = 0.95f * noiseFloor + 0.05f * volume

        val open = phrase
        if (open == null) {
            preRoll.addLast(chunk)
            if (preRoll.size > PRE_ROLL_CHUNKS) preRoll.removeFirst()
            if (!isSpeech) return
            val started = openPhrase()
            preRoll.forEach(started::append)
            preRoll.clear()
            phrase = started
            speechMs = CHUNK_MS
            silenceMs = 0
            phraseMs = CHUNK_MS * PRE_ROLL_CHUNKS
            return
        }

        open.append(chunk)
        phraseMs += CHUNK_MS
        if (isSpeech) {
            speechMs += CHUNK_MS
            silenceMs = 0
        } else {
            silenceMs += CHUNK_MS
        }
        if (silenceMs >= END_SILENCE_MS || phraseMs >= MAX_PHRASE_MS) {
            val endedAt = now() - silenceMs // the speech ended when the silence began
            val enough = speechMs >= MIN_SPEECH_MS
            phrase = null
            speechMs = 0; silenceMs = 0; phraseMs = 0
            if (enough) open.commit(endedAt) else open.cancel() // a cough, a door: not a phrase
        }
    }

    /** Listening stopped: a phrase in progress goes now. */
    fun stop() {
        val open = phrase
        if (open != null) {
            if (speechMs >= MIN_SPEECH_MS) open.commit(now()) else open.cancel()
        }
        reset()
    }

    private fun reset() {
        preRoll.clear()
        phrase = null
        speechMs = 0; silenceMs = 0; phraseMs = 0
    }

    companion object {
        const val SAMPLE_RATE = 16000
        const val CHUNK_MS = 250
        const val CHUNK_SAMPLES = SAMPLE_RATE * CHUNK_MS / 1000
        private const val PRE_ROLL_CHUNKS = 2
        private const val END_SILENCE_MS = 750
        private const val MIN_SPEECH_MS = 250
        private const val MAX_PHRASE_MS = 15000

        fun rms(chunk: ShortArray): Float {
            var sum = 0.0
            for (s in chunk) {
                val x = s / 32768.0
                sum += x * x
            }
            return sqrt(sum / chunk.size).toFloat()
        }
    }
}
