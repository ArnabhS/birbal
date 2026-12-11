package app.birbal.speech

/** A way of turning speech into text: Android's own recognizer, or ElevenLabs Scribe. Main thread only. */
interface SpeechEngine {
    fun start(locale: String, extras: List<String> = emptyList())
    fun stop()

    /** Birbal is speaking: stop hearing until [resume]. */
    fun pause()
    fun resume()

    /** The language to listen for. Scribe ignores it: it detects the language itself. */
    fun setLocale(locale: String, extras: List<String> = emptyList())
}

enum class SpeechFailure {
    NO_SERVICE,
    NO_PERMISSION,
    KEEPS_FAILING,

    /** Scribe failed (no Speech to Text access, out of credits, unreachable): use Android's recognizer. */
    CLOUD_FAILED,
}
