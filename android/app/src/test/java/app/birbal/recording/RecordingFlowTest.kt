package app.birbal.recording

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RecordingFlowTest {
    private fun recording(sha: String, seconds: Int = 600) =
        Recording(byteArrayOf(1), seconds, sha, 0L, StopReason.STOPPED)

    @Test fun message_carries_the_fingerprint_and_length() {
        val msg = RecordingFlow().onRecorded(recording("a".repeat(64), 754))
        assertEquals("recording", msg.getString("type"))
        assertEquals("a".repeat(64), msg.getString("sha256"))
        assertEquals(754, msg.getInt("seconds"))
    }

    @Test fun pending_is_sent_again_on_reconnect_until_answered() {
        val flow = RecordingFlow()
        flow.onRecorded(recording("a".repeat(64)))
        assertEquals(listOf("a".repeat(64)), flow.onReady().map { it.getString("sha256") })
        assertEquals("waiting", flow.onReply("waiting"))
        assertTrue(flow.onReady().isEmpty())
    }

    @Test fun every_answer_ends_the_wait() {
        for (status in listOf("saved", "waiting", "refused")) {
            val flow = RecordingFlow()
            flow.onRecorded(recording("b".repeat(64)))
            flow.onReply(status)
            assertTrue(status, flow.onReady().isEmpty())
        }
    }

    @Test fun two_pending_are_answered_oldest_first() {
        val flow = RecordingFlow()
        flow.onRecorded(recording("a".repeat(64)))
        flow.onRecorded(recording("b".repeat(64)))
        assertEquals(listOf("a".repeat(64), "b".repeat(64)), flow.onReady().map { it.getString("sha256") })
        flow.onReply("saved")
        assertEquals(listOf("b".repeat(64)), flow.onReady().map { it.getString("sha256") })
    }

    @Test fun an_answer_with_nothing_pending_is_ignored() {
        assertNull(RecordingFlow().onReply("saved"))
    }

    @Test fun a_seconds_value_outside_the_server_range_is_clamped() {
        assertEquals(1, RecordingFlow().onRecorded(recording("c".repeat(64), 0)).getInt("seconds"))
        assertEquals(3600, RecordingFlow().onRecorded(recording("c".repeat(64), 3700)).getInt("seconds"))
    }
}
