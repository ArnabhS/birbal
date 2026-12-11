package app.birbal.recording

import app.birbal.speech.ScribeListener
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class TeeMicTest {
    private class FakeMic : ScribeListener.Mic {
        var onChunk: ((ShortArray) -> Unit)? = null
        var stopped = false
        override fun start(onChunk: (ShortArray) -> Unit) { this.onChunk = onChunk }
        override fun stop() { stopped = true }
    }

    @Test fun every_chunk_goes_to_the_tap_then_the_listener() {
        val inner = FakeMic()
        val order = mutableListOf<String>()
        var tapped: ShortArray? = null
        var heard: ShortArray? = null
        val tee = TeeMic(inner) { tapped = it; order += "tap" }
        tee.start { heard = it; order += "listener" }
        val chunk = ShortArray(4000)
        inner.onChunk!!(chunk)
        assertSame(chunk, tapped)
        assertSame(chunk, heard)
        assertEquals(listOf("tap", "listener"), order)
    }

    @Test fun stop_stops_the_inner_mic() {
        val inner = FakeMic()
        TeeMic(inner) { }.stop()
        assertTrue(inner.stopped)
    }
}
