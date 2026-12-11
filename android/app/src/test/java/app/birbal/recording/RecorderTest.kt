package app.birbal.recording

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.Executor

class RecorderTest {
    /** Encodes each chunk as its first sample's byte; finish adds 99. */
    private class FakeEncoder : AudioEncoder {
        var released = false
        override fun encode(pcm: ShortArray) = byteArrayOf(pcm[0].toByte())
        override fun finish() = byteArrayOf(99)
        override fun release() { released = true }
    }

    /** Runs queued work only when told to, like a background thread that hasn't got to it yet. */
    private class ManualExecutor : Executor {
        val queue = ArrayDeque<Runnable>()
        override fun execute(command: Runnable) { queue.addLast(command) }
        fun runAll() { while (queue.isNotEmpty()) queue.removeFirst().run() }
    }

    /** Encodes the first chunk, then throws, like a codec that stopped. */
    private class BreakingEncoder : AudioEncoder {
        var released = false
        private var n = 0
        override fun encode(pcm: ShortArray): ByteArray { if (++n == 2) error("codec stopped"); return byteArrayOf(1) }
        override fun finish() = byteArrayOf(99)
        override fun release() { released = true }
    }

    private val worker = ManualExecutor()
    private var encoder = FakeEncoder()
    private var limits = 0
    private val recorder = Recorder({ FakeEncoder().also { encoder = it } }, worker, { 1000L }, { limits++ })

    private fun chunk(first: Int) = ShortArray(4000).also { it[0] = first.toShort() }

    private fun finish(reason: StopReason = StopReason.STOPPED): Recording? {
        var out: Recording? = null
        var called = false
        recorder.stop(reason) { out = it; called = true }
        worker.runAll()
        assertTrue(called)
        return out
    }

    @Test fun chunks_encode_in_order_off_the_caller() {
        recorder.start()
        recorder.onChunk(chunk(1)); recorder.onChunk(chunk(2)); recorder.onChunk(chunk(3))
        assertEquals(4, worker.queue.size) // start + three chunks, none run yet
        val r = finish()!!
        assertArrayEquals(byteArrayOf(1, 2, 3, 99), r.bytes)
        assertTrue(encoder.released)
    }

    @Test fun stop_flushes_every_chunk_before_hashing() {
        recorder.start()
        recorder.onChunk(chunk(7))
        var out: Recording? = null
        recorder.stop(StopReason.NEW_DEAL) { out = it }
        assertNull(out) // only once the worker has encoded everything
        worker.runAll()
        val r = out!!
        assertArrayEquals(byteArrayOf(7, 99), r.bytes)
        assertEquals(sha256Hex(r.bytes), r.sha256)
        assertEquals(StopReason.NEW_DEAL, r.reason)
        assertEquals(1000L, r.startedAt)
        assertFalse(recorder.active)
    }

    @Test fun seconds_count_audio_not_wall_clock() {
        recorder.start()
        repeat(8) { recorder.onChunk(chunk(1)) }
        assertEquals(2, recorder.elapsedSeconds)
        assertEquals(2, finish()!!.seconds)
    }

    @Test fun cap_stops_at_an_hour() {
        recorder.start()
        repeat(Recorder.MAX_SECONDS * 4 + 10) { recorder.onChunk(chunk(1)) }
        assertEquals(1, limits)
        assertEquals(Recorder.MAX_SECONDS, recorder.elapsedSeconds)
        assertEquals(Recorder.MAX_SECONDS, finish(StopReason.LIMIT)!!.seconds)
    }

    @Test fun stop_without_chunks_gives_null() {
        recorder.start()
        assertNull(finish())
    }

    @Test fun stop_when_never_started_gives_null() {
        assertNull(finish())
    }

    @Test fun chunk_when_inactive_ignored() {
        recorder.onChunk(chunk(5))
        assertTrue(worker.queue.isEmpty())
    }

    @Test fun start_twice_keeps_first() {
        recorder.start()
        recorder.onChunk(chunk(1))
        recorder.start()
        recorder.onChunk(chunk(2))
        assertArrayEquals(byteArrayOf(1, 2, 99), finish()!!.bytes)
    }

    @Test fun sha256_of_abc() {
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", sha256Hex("abc".toByteArray()))
    }

    // --- an encoder that fails (no AAC encoder on the phone, or it breaks mid-way) ---

    @Test fun encoder_that_cannot_start_reports_once_and_gives_no_recording() {
        var failed = 0
        val r = Recorder({ throw IllegalStateException("no encoder") }, worker, { 1000L }, {}, onFailed = { failed++ })
        r.start()
        r.onChunk(chunk(1)); r.onChunk(chunk(2))
        worker.runAll() // must not throw on the worker thread: that would kill the app
        assertEquals(1, failed)
        var out: Recording? = null
        var called = false
        r.stop(StopReason.STOPPED) { out = it; called = true }
        worker.runAll()
        assertTrue(called)
        assertNull(out)
    }

    @Test fun encoder_that_breaks_mid_way_reports_once_and_gives_no_recording() {
        var failed = 0
        val broken = BreakingEncoder()
        val r = Recorder({ broken }, worker, { 1000L }, {}, onFailed = { failed++ })
        r.start()
        r.onChunk(chunk(1)); r.onChunk(chunk(2)); r.onChunk(chunk(3))
        worker.runAll()
        assertEquals(1, failed)
        assertTrue(broken.released)
        var out: Recording? = null
        r.stop(StopReason.STOPPED) { out = it }
        worker.runAll()
        assertNull(out) // a file with a gap would still hash cleanly, so none is offered
    }
}
