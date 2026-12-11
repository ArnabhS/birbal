package app.birbal.speech

import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Base64

/**
 * Speech to text with ElevenLabs Scribe Live, used when the server has an ElevenLabs key with Speech
 * to Text access: a port of the web's ScribeSTT (frontend/src/lib/scribe_stt.js). Scribe detects the
 * language from the audio, so the picker's Auto really is automatic here.
 *
 * One WebSocket straight to ElevenLabs, opened with a single-use token from our server
 * (/api/scribe-token; the key stays on the server). [PhraseDetector] finds phrases: audio is streamed
 * only while someone is talking, partial text comes back as they speak, and on a pause we "commit" and
 * get the final text in about 100 ms. ElevenLabs closes a connection after a quiet spell; the next
 * phrase reconnects (its audio is queued meanwhile). Audio is sent only to be turned into text; Birbal
 * never saves it. A fatal error, or two failures in a row, reports [SpeechFailure.CLOUD_FAILED], and the
 * app moves to Android's own recognizer.
 *
 * Main thread only: [connector] and [mic] call back on the main thread.
 */
class ScribeListener(
    private val connector: ScribeConnector,
    private val mic: Mic,
    private val onInterim: (String) -> Unit,
    private val onFinal: (text: String, endedAt: Long) -> Unit,
    private val onLevel: (Float) -> Unit,
    private val onStarted: () -> Unit,
    private val onFatal: (SpeechFailure) -> Unit,
    private val timers: (Long, () -> Unit) -> (() -> Unit),
    private val now: () -> Long,
) : SpeechEngine {

    /** One connection to Scribe, already past "session_started". */
    interface Socket {
        fun send(text: String)
        fun close()
    }

    /** Opens one connection: a token from our server, then the WebSocket to ElevenLabs. */
    fun interface ScribeConnector {
        fun open(onOpen: (Socket) -> Unit, onMessage: (String) -> Unit, onClosed: (String) -> Unit, onError: (String) -> Unit)
    }

    /** 16 kHz mono 16-bit microphone audio in 250 ms chunks. [start] throws SecurityException without the permission. */
    interface Mic {
        fun start(onChunk: (ShortArray) -> Unit)
        fun stop()
    }

    private class Pending(val endedAt: Long, val keep: Boolean) {
        var cancelTimer: () -> Unit = {}
    }

    private inner class Connection {
        var socket: Socket? = null
        var closed = false
        val queue = mutableListOf<String>()

        fun send(text: String) {
            if (closed) return
            socket?.send(text) ?: queue.add(text)
        }

        fun close() {
            closed = true
            socket?.close()
        }
    }

    private val detector = PhraseDetector(openPhrase = ::openPhrase, onLevel = onLevel, now = now)
    private var conn: Connection? = null
    private val pending = ArrayDeque<Pending>() // commits waiting for their final text, in order
    private var failures = 0
    private var active = false

    override fun start(locale: String, extras: List<String>) {
        if (active) return
        active = true
        failures = 0
        // Connect first, so a key without Speech to Text access falls back straight away.
        connect(first = true)
    }

    override fun stop() {
        if (!active) return
        active = false
        detector.stop() // commits a phrase in progress
        mic.stop()
        onLevel(0f)
        // Give that last phrase a moment to come back, then close.
        val c = conn
        if (pending.isNotEmpty()) timers(FINAL_TIMEOUT_MS) { c?.close() } else c?.close()
    }

    override fun pause() {
        detector.paused = true
        onLevel(0f)
    }

    override fun resume() {
        detector.paused = false
    }

    override fun setLocale(locale: String, extras: List<String>) {
        // Scribe detects the language from the audio; nothing to change.
    }

    private fun connect(first: Boolean) {
        val c = Connection()
        conn = c
        connector.open(
            onOpen = { socket ->
                if (c.closed) {
                    socket.close()
                } else {
                    c.socket = socket
                    c.queue.forEach(socket::send)
                    c.queue.clear()
                    failures = 0
                    if (first) startMic()
                }
            },
            onMessage = { text -> if (conn === c || conn == null) handle(text) },
            onClosed = {
                c.closed = true
                if (conn === c) {
                    conn = null
                    // Commits still waiting will never come back on this connection.
                    pending.forEach { it.cancelTimer() }
                    pending.clear()
                }
            },
            onError = {
                c.closed = true
                if (conn === c) conn = null
                if (first) {
                    if (active) {
                        active = false
                        onFatal(SpeechFailure.CLOUD_FAILED)
                    }
                } else {
                    failed(fatal = false)
                }
            },
        )
    }

    private fun startMic() {
        if (!active) return
        try {
            mic.start(detector::onChunk)
        } catch (e: SecurityException) {
            failStart(SpeechFailure.NO_PERMISSION)
            return
        } catch (e: Exception) {
            failStart(SpeechFailure.NO_SERVICE)
            return
        }
        onStarted()
    }

    private fun failStart(reason: SpeechFailure) {
        active = false
        conn?.close()
        conn = null
        onFatal(reason)
    }

    private fun openPhrase(): PhraseDetector.Phrase {
        // Reconnect after a quiet spell; this phrase's audio is queued until it opens.
        if (conn == null || conn?.closed == true) connect(first = false)
        return object : PhraseDetector.Phrase {
            var seconds = 0.0

            override fun append(chunk: ShortArray) {
                seconds += PhraseDetector.CHUNK_MS / 1000.0
                sendAudio(chunk)
            }

            override fun commit(endedAt: Long) = commit(endedAt, keep = true, seconds = seconds)

            // A cough, or Birbal's own voice: commit it anyway (so it isn't glued onto the next
            // phrase) and drop whatever text comes back.
            override fun cancel() = commit(now(), keep = false, seconds = seconds)
        }
    }

    private fun sendAudio(chunk: ShortArray) {
        conn?.send(JSONObject()
            .put("message_type", "input_audio_chunk")
            .put("audio_base_64", pcm16Base64(chunk))
            .put("commit", false)
            .put("sample_rate", PhraseDetector.SAMPLE_RATE)
            .toString())
    }

    private fun commit(endedAt: Long, keep: Boolean, seconds: Double) {
        val c = conn ?: return
        if (seconds < MIN_COMMIT_SECONDS) return // Scribe closes the session on a shorter commit
        val entry = Pending(endedAt, keep)
        entry.cancelTimer = timers(FINAL_TIMEOUT_MS) {
            // No final text: drop this phrase rather than hold up the next ones.
            if (pending.remove(entry)) failed(fatal = false)
        }
        pending.addLast(entry)
        c.send(JSONObject()
            .put("message_type", "input_audio_chunk")
            .put("audio_base_64", "")
            .put("commit", true)
            .put("sample_rate", PhraseDetector.SAMPLE_RATE)
            .toString())
    }

    private fun handle(text: String) {
        val msg = runCatching { JSONObject(text) }.getOrNull() ?: return
        val type = msg.optString("message_type")
        when {
            type == "partial_transcript" -> {
                val words = msg.optString("text").trim()
                if (words.isNotEmpty() && !isNoise(words)) onInterim(words)
            }
            type == "committed_transcript" -> finished(msg.optString("text").trim())
            type == "committed_transcript_with_timestamps" || type == "session_started" -> {}
            msg.has("error") || type in FATAL || ERROR_TYPE.containsMatchIn(type) -> failed(fatal = type in FATAL)
        }
    }

    private fun finished(text: String) {
        val entry = pending.removeFirstOrNull() ?: return
        entry.cancelTimer()
        failures = 0
        if (entry.keep && text.isNotEmpty() && !isNoise(text)) onFinal(text, entry.endedAt)
    }

    private fun failed(fatal: Boolean) {
        failures++
        // Out of credits or no access: switch now. Otherwise one failure can be a blip.
        if (active && (fatal || failures >= 2)) {
            stop()
            onFatal(SpeechFailure.CLOUD_FAILED)
        }
    }

    companion object {
        const val FINAL_TIMEOUT_MS = 5000L
        private const val MIN_COMMIT_SECONDS = 0.3

        // What Scribe sometimes writes for breath or a cough: not a phrase.
        private val NOISE = Regex("^(h+m+|u+m+|a+h+|हम्म*|उम्म*|अं|হুম|\\(.*\\)|\\[.*\\])$", RegexOption.IGNORE_CASE)

        // Errors that won't fix themselves by reconnecting.
        private val FATAL = setOf("auth_error", "quota_exceeded", "unaccepted_terms", "resource_exhausted")
        private val ERROR_TYPE = Regex("error|exceeded|limited|throttled")

        fun isNoise(text: String) = NOISE.matches(text)

        /** 16-bit little-endian PCM, base64: what Scribe's pcm_16000 format expects. */
        fun pcm16Base64(chunk: ShortArray): String {
            val bytes = ByteBuffer.allocate(chunk.size * 2).order(ByteOrder.LITTLE_ENDIAN)
            chunk.forEach { bytes.putShort(it) }
            return Base64.getEncoder().encodeToString(bytes.array())
        }
    }
}
