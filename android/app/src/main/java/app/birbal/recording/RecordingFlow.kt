package app.birbal.recording

import org.json.JSONObject

/**
 * Gets each recording's fingerprint to the server, even across a dropped connection: a fingerprint
 * stays pending until the server answers it (saved on the deal, waiting for the receipt, or refused)
 * and is sent again on every reconnect until then. The server answers in order, so a reply settles
 * the oldest pending one. Only the hash and the length are ever sent, never audio.
 */
class RecordingFlow {
    private val pending = ArrayDeque<Pair<String, Int>>()

    fun onRecorded(r: Recording): JSONObject {
        val entry = r.sha256 to r.seconds.coerceIn(1, Recorder.MAX_SECONDS)
        pending.addLast(entry)
        return message(entry)
    }

    /** The server's answer for the oldest pending fingerprint; null when none was waiting. */
    fun onReply(status: String): String? = pending.removeFirstOrNull()?.let { status }

    /** A new connection: everything still unanswered goes again. */
    fun onReady(): List<JSONObject> = pending.map(::message)

    private fun message(entry: Pair<String, Int>) = JSONObject()
        .put("type", "recording").put("sha256", entry.first).put("seconds", entry.second)
}
