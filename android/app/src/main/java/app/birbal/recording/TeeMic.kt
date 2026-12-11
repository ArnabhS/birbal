package app.birbal.recording

import app.birbal.speech.ScribeListener

/** Scribe's mic with a copy of every chunk sent to [tap] first (the deal's recording, when on). */
class TeeMic(private val inner: ScribeListener.Mic, private val tap: (ShortArray) -> Unit) : ScribeListener.Mic {
    override fun start(onChunk: (ShortArray) -> Unit) = inner.start { chunk ->
        tap(chunk)
        onChunk(chunk)
    }

    override fun stop() = inner.stop()
}
