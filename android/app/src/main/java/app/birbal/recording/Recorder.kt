package app.birbal.recording

import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.concurrent.Executor

/** Compresses PCM chunks; every call returns bytes ready to append to the file (AAC in ADTS frames). */
interface AudioEncoder {
    fun encode(pcm: ShortArray): ByteArray
    fun finish(): ByteArray
    fun release()
}

/** Why a recording ended; the card says so when it isn't the person's own stop. */
enum class StopReason { STOPPED, NEW_DEAL, LIMIT, SCRIBE_FAILED, MIC_LOST }

/** A finished recording, held only in memory until the person saves or shares it. */
class Recording(val bytes: ByteArray, val seconds: Int, val sha256: String, val startedAt: Long, val reason: StopReason)

/**
 * The deal's recording, held in memory: never written to disk, never logged, never sent to Birbal's
 * server (only its SHA-256 is). Chunks arrive on the caller's thread and are encoded in order on
 * [worker]; [stop] hands over the finished recording from the worker once every chunk is in.
 * Audio time is counted from the samples, so the hour cap and the length shown are exact.
 */
class Recorder(
    private val newEncoder: () -> AudioEncoder,
    private val worker: Executor,
    private val now: () -> Long,
    private val onLimit: () -> Unit,
) {
    var active = false; private set
    private var samples = 0L
    private var startedAt = 0L

    // Touched only on the worker.
    private var encoder: AudioEncoder? = null
    private var out = ByteArrayOutputStream()

    val elapsedSeconds: Int get() = (samples / SAMPLE_RATE).toInt()

    fun start() {
        if (active) return
        active = true
        samples = 0
        startedAt = now()
        worker.execute {
            encoder = newEncoder()
            out = ByteArrayOutputStream()
        }
    }

    fun onChunk(pcm: ShortArray) {
        if (!active || samples >= MAX_SAMPLES) return
        samples += pcm.size
        worker.execute { encoder?.let { e -> runCatching { out.write(e.encode(pcm)) } } }
        if (samples >= MAX_SAMPLES) onLimit()
    }

    fun stop(reason: StopReason, done: (Recording?) -> Unit) {
        if (!active) {
            done(null)
            return
        }
        active = false
        val seconds = elapsedSeconds
        val started = startedAt
        val any = samples > 0
        worker.execute {
            val e = encoder
            encoder = null
            if (e != null && any) runCatching { out.write(e.finish()) }
            e?.let { runCatching { it.release() } }
            val bytes = out.toByteArray()
            out = ByteArrayOutputStream()
            done(if (any && bytes.isNotEmpty()) Recording(bytes, seconds, sha256Hex(bytes), started, reason) else null)
        }
    }

    companion object {
        const val SAMPLE_RATE = 16000
        const val MAX_SECONDS = 3600
        private const val MAX_SAMPLES = MAX_SECONDS.toLong() * SAMPLE_RATE
    }
}

fun sha256Hex(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
