package app.birbal.recording

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RecordingFlowTest {
    private fun recording(sha: String, seconds: Int = 600) =
        Recording(byteArrayOf(1), seconds, sha, 0L, StopReason.STOPPED)

    private fun JSONObject.id() = getString("id")

    @Test fun message_carries_the_fingerprint_and_length() {
        val msg = RecordingFlow().onRecorded(recording("a".repeat(64), 754))!!
        assertEquals("recording", msg.getString("type"))
        assertEquals("a".repeat(64), msg.getString("sha256"))
        assertEquals(754, msg.getInt("seconds"))
    }

    @Test fun pending_is_sent_again_on_reconnect_until_answered() {
        val flow = RecordingFlow()
        val msg = flow.onRecorded(recording("a".repeat(64)))!!
        assertEquals(listOf("a".repeat(64)), flow.onReady().map { it.getString("sha256") })
        assertEquals("waiting", flow.onReply(msg.id(), "waiting"))
        assertTrue(flow.onReady().isEmpty())
    }

    @Test fun every_answer_ends_the_wait() {
        for (status in listOf("saved", "waiting", "refused")) {
            val flow = RecordingFlow()
            val msg = flow.onRecorded(recording("b".repeat(64)))!!
            flow.onReply(msg.id(), status)
            assertTrue(status, flow.onReady().isEmpty())
        }
    }

    @Test fun an_answer_settles_only_its_own_recording() {
        val flow = RecordingFlow()
        flow.onRecorded(recording("a".repeat(64)))
        val b = flow.onRecorded(recording("b".repeat(64)))!!
        flow.onReply(b.id(), "saved")
        assertEquals(listOf("a".repeat(64)), flow.onReady().map { it.getString("sha256") })
    }

    @Test fun an_answer_with_an_unknown_id_is_ignored() {
        val flow = RecordingFlow()
        flow.onRecorded(recording("a".repeat(64)))
        assertNull(flow.onReply("rec-99", "saved"))
        assertNull(RecordingFlow().onReply("rec-1", "saved"))
        assertEquals(1, flow.onReady().size)
    }

    @Test fun new_deal_sends_what_is_pending_first_and_never_again() {
        val flow = RecordingFlow()
        flow.onRecorded(recording("a".repeat(64)))
        // Sent before the reset, so the server puts it on the deal it was recorded in.
        assertEquals(listOf("a".repeat(64)), flow.onNewDeal().map { it.getString("sha256") })
        // After the reset it is never resent: it would land on the next deal.
        assertTrue(flow.onReady().isEmpty())
    }

    @Test fun a_late_answer_from_the_old_deal_does_not_settle_the_new_one() {
        val flow = RecordingFlow()
        val old = flow.onRecorded(recording("a".repeat(64)))!!
        flow.onNewDeal()
        flow.onRecorded(recording("b".repeat(64)))
        assertNull(flow.onReply(old.id(), "saved"))
        assertEquals(listOf("b".repeat(64)), flow.onReady().map { it.getString("sha256") })
    }

    @Test fun a_recording_that_finishes_after_new_deal_is_dropped() {
        val flow = RecordingFlow()
        val dealAtStop = flow.deal
        flow.onNewDeal()
        assertNull(flow.onRecorded(recording("a".repeat(64)), dealAtStop))
        assertTrue(flow.onReady().isEmpty())
    }

    @Test fun a_seconds_value_outside_the_server_range_is_clamped() {
        assertEquals(1, RecordingFlow().onRecorded(recording("c".repeat(64), 0))!!.getInt("seconds"))
        assertEquals(3600, RecordingFlow().onRecorded(recording("c".repeat(64), 3700))!!.getInt("seconds"))
    }
}
