package app.birbal.speech

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.os.SystemClock
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.suspendCancellableCoroutine
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Birbal's voice: the phone's own text-to-speech, or the ElevenLabs voice streamed from the
 * server's /api/tts when the server has that key. Plays as media, so connected earbuds hear it.
 */
class Voice(context: Context) {
    private val ready = CompletableDeferred<Boolean>()
    private val waiting = ConcurrentHashMap<String, (Long?) -> Unit>()
    private val started = ConcurrentHashMap<String, Long>()
    private var player: MediaPlayer? = null
    private var nextId = 0

    private val attributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()

    private val tts: TextToSpeech = TextToSpeech(context.applicationContext) { status ->
        ready.complete(status == TextToSpeech.SUCCESS)
    }.also { engine ->
        engine.setAudioAttributes(attributes)
        engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String) {
                started[utteranceId] = SystemClock.elapsedRealtime()
            }

            override fun onDone(utteranceId: String) = finish(utteranceId)

            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String) = finish(utteranceId)

            override fun onStop(utteranceId: String, interrupted: Boolean) = finish(utteranceId)
        })
    }

    private fun finish(id: String) {
        waiting.remove(id)?.invoke(started.remove(id))
    }

    /** Can the phone speak this language? (Hindi and Bengali voices may need downloading.) */
    suspend fun canSpeak(locale: String): Boolean {
        if (!ready.await()) return false
        return tts.isLanguageAvailable(Locale.forLanguageTag(locale)) >= TextToSpeech.LANG_AVAILABLE
    }

    /** Speak with the phone's voice; returns when it started (elapsedRealtime), once it has finished. */
    suspend fun speak(text: String, locale: String, pitch: Float = 1f, rate: Float = 1f): Long? {
        if (!ready.await()) return null
        val loc = Locale.forLanguageTag(locale)
        if (tts.isLanguageAvailable(loc) >= TextToSpeech.LANG_AVAILABLE) tts.language = loc
        tts.setPitch(pitch)
        tts.setSpeechRate(rate)
        val id = "u${nextId++}"
        return suspendCancellableCoroutine { cont ->
            waiting[id] = { at -> if (cont.isActive) cont.resume(at) }
            cont.invokeOnCancellation { waiting.remove(id); tts.stop() }
            if (tts.speak(text, TextToSpeech.QUEUE_ADD, null, id) != TextToSpeech.SUCCESS) finish(id)
        }
    }

    /** Play the ElevenLabs voice the server streams for a whisper ticket. Throws if it can't play. */
    suspend fun playUrl(url: String): Long = suspendCancellableCoroutine { cont ->
        stopPlayer()
        val mp = MediaPlayer()
        player = mp
        var startedAt = 0L
        mp.setAudioAttributes(attributes)
        mp.setOnPreparedListener {
            startedAt = SystemClock.elapsedRealtime()
            it.start()
        }
        mp.setOnCompletionListener {
            stopPlayer()
            if (cont.isActive) cont.resume(startedAt)
        }
        mp.setOnErrorListener { _, what, extra ->
            stopPlayer()
            if (cont.isActive) cont.resumeWithException(IllegalStateException("player error $what/$extra"))
            true
        }
        cont.invokeOnCancellation { stopPlayer() }
        try {
            mp.setDataSource(url)
            mp.prepareAsync()
        } catch (e: Exception) {
            stopPlayer()
            if (cont.isActive) cont.resumeWithException(e)
        }
    }

    fun stopAll() {
        tts.stop()
        waiting.keys.toList().forEach { finish(it) }
        stopPlayer()
    }

    private fun stopPlayer() {
        player?.let { runCatching { it.reset() }; it.release() }
        player = null
    }

    fun shutdown() {
        stopAll()
        tts.shutdown()
    }
}
