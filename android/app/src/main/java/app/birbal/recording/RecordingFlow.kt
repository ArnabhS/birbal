package app.birbal.recording

import org.json.JSONObject

/**
 * Gets each recording's fingerprint to the server, even across a dropped connection: a fingerprint
 * stays pending until the server answers it (saved on the deal, waiting for the receipt, or refused)
 * and is sent again on every reconnect until then. Each message carries its own id, which the
 * server echoes, so an answer settles only its own recording. Pending fingerprints belong to the
 * deal they were recorded in: New deal sends them once more before the reset and then forgets them,
 * so none can land on the next deal. Only the hash and the length are ever sent, never audio.
 */
class RecordingFlow {
    private class Entry(val id: String, val sha256: String, val seconds: Int)

    private val pending = ArrayList<Entry>()
    private var nextId = 1

    /** The deal being recorded now; New deal moves it on. */
    var deal = 0; private set

    /** The message for a finished recording; null when it belongs to a deal already left. */
    fun onRecorded(r: Recording, forDeal: Int = deal): JSONObject? {
        if (forDeal != deal) return null
        val entry = Entry("rec-${nextId++}", r.sha256, r.seconds.coerceIn(1, Recorder.MAX_SECONDS))
        pending.add(entry)
        return message(entry)
    }

    /** The server's answer; null when that id isn't pending (answered already, or an earlier deal's). */
    fun onReply(id: String, status: String): String? {
        val i = pending.indexOfFirst { it.id == id }
        if (i < 0) return null
        pending.removeAt(i)
        return status
    }

    /** A new connection: everything still unanswered goes again. */
    fun onReady(): List<JSONObject> = pending.map(::message)

    /** New deal: what is still unanswered, to send before the reset; after it, none is sent again. */
    fun onNewDeal(): List<JSONObject> {
        val out = pending.map(::message)
        pending.clear()
        deal++
        return out
    }

    private fun message(e: Entry) = JSONObject()
        .put("type", "recording").put("id", e.id).put("sha256", e.sha256).put("seconds", e.seconds)
}
