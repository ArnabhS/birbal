package app.birbal.speech

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer

/**
 * Android's own speech recognition, kept listening phrase after phrase until stopped. Each
 * phrase's final text goes to [onFinal]; words still arriving go to [onInterim]. The phone's
 * speech service (usually Google's) turns the audio into text; Birbal never saves audio.
 *
 * Paused while Birbal speaks, so it doesn't transcribe its own whisper. Main thread only.
 */
class Listener(
    private val context: Context,
    private val onInterim: (String) -> Unit,
    private val onFinal: (text: String, endedAt: Long) -> Unit,
    private val onLevel: (Float) -> Unit,
    private val onStarted: () -> Unit,
    private val onFatal: (SpeechFailure) -> Unit,
) : SpeechEngine {

    private val main = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private var locale = "hi-IN"
    private var extras: List<String> = emptyList() // other languages Auto may hear
    private var active = false
    private var paused = false
    private var failures = 0
    private var speechEndedAt = 0L

    val listening: Boolean get() = active

    fun available(): Boolean = SpeechRecognizer.isRecognitionAvailable(context)

    override fun start(locale: String, extras: List<String>) {
        if (!available()) {
            onFatal(SpeechFailure.NO_SERVICE)
            return
        }
        this.locale = locale
        this.extras = extras
        active = true
        paused = false
        failures = 0
        listen()
    }

    override fun stop() {
        active = false
        main.removeCallbacksAndMessages(null)
        recognizer?.destroy()
        recognizer = null
        onLevel(0f)
    }

    override fun pause() {
        if (!active || paused) return
        paused = true
        main.removeCallbacksAndMessages(null)
        recognizer?.cancel()
        onLevel(0f)
    }

    override fun resume() {
        if (!active || !paused) return
        paused = false
        listen()
    }

    override fun setLocale(locale: String, extras: List<String>) {
        if (locale == this.locale && extras == this.extras) return
        this.locale = locale
        this.extras = extras
        if (active && !paused) {
            recognizer?.cancel()
            listen()
        }
    }

    private fun listen() {
        if (!active || paused) return
        val r = recognizer ?: SpeechRecognizer.createSpeechRecognizer(context).also {
            it.setRecognitionListener(callbacks)
            recognizer = it
        }
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, locale)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            // A deal is spoken slowly, with pauses: give a phrase time to finish.
            // An Int: Google's service reads it with getIntExtra and ignores a Long.
            .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1200)
        if (extras.isNotEmpty()) {
            // Auto: the other languages it may hear, for recognizers that read this extra.
            // Google's online one listens in `locale` only; its language detection works only
            // offline, and has no Bengali pack (seen on the emulator, 10 Dec 2026).
            intent.putExtra("android.speech.extra.EXTRA_ADDITIONAL_LANGUAGES", extras.toTypedArray())
        }
        r.startListening(intent)
    }

    private fun again(afterMs: Long = 0) {
        if (!active || paused) return
        main.postDelayed({ listen() }, afterMs)
    }

    private val callbacks = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            failures = 0
            onStarted()
        }

        override fun onBeginningOfSpeech() {}

        override fun onRmsChanged(rmsdB: Float) = onLevel(((rmsdB + 2f) / 12f).coerceIn(0f, 1f))

        override fun onBufferReceived(buffer: ByteArray?) {} // never kept: no audio is stored

        override fun onEndOfSpeech() {
            speechEndedAt = SystemClock.elapsedRealtime()
            onLevel(0f)
        }

        override fun onError(error: Int) {
            if (!active || paused) return
            when (error) {
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> {
                    stop()
                    onFatal(SpeechFailure.NO_PERMISSION)
                }
                // Nothing said in a while, or nothing understood: just listen again.
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> again()
                SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> again(300)
                else -> {
                    failures++
                    if (failures >= 5) {
                        stop()
                        onFatal(SpeechFailure.KEEPS_FAILING)
                    } else {
                        recognizer?.destroy()
                        recognizer = null
                        again(400L * failures)
                    }
                }
            }
        }

        override fun onResults(results: Bundle?) {
            val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
            if (text.isNotBlank() && active && !paused) {
                onFinal(text, if (speechEndedAt > 0) speechEndedAt else SystemClock.elapsedRealtime())
            }
            speechEndedAt = 0
            again()
        }

        override fun onPartialResults(partialResults: Bundle?) {
            val text = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
            if (text.isNotBlank() && active && !paused) onInterim(text)
        }

        override fun onEvent(eventType: Int, params: Bundle?) {}
    }
}
