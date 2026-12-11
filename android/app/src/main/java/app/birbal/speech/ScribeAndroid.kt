package app.birbal.speech

import app.birbal.BuildConfig
import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import app.birbal.net.Server
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import okhttp3.CookieJar
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.net.URLEncoder
import kotlin.concurrent.thread

/**
 * Opens a Scribe connection: a single-use token from our server's /api/scribe-token (the ElevenLabs
 * key never leaves the server), then a WebSocket straight to ElevenLabs. Calls back on the main thread.
 */
class OkHttpScribeConnector(
    private val server: Server,
    private val scope: CoroutineScope,
    private val main: Handler,
) : ScribeListener.ScribeConnector {
    // No cookies: the owner cookie is for our server only.
    private val client: OkHttpClient by lazy { server.client.newBuilder().cookieJar(CookieJar.NO_COOKIES).build() }

    override fun open(
        onOpen: (ScribeListener.Socket) -> Unit,
        onMessage: (String) -> Unit,
        onClosed: (String) -> Unit,
        onError: (String) -> Unit,
    ) {
        scope.launch {
            val (code, body) = try {
                server.postJson("/api/scribe-token")
            } catch (e: Exception) {
                main.post { onError("token request failed") }
                return@launch
            }
            val token = body.optString("token")
            val wsUrl = body.optString("ws_url")
            val model = body.optString("model")
            if (code != 200 || token.isEmpty() || !secureOrLocalDebug(wsUrl) || model.isEmpty()) {
                main.post { onError("token $code") }
                return@launch
            }
            fun q(v: String) = URLEncoder.encode(v, "UTF-8")
            val url = "$wsUrl?model_id=${q(model)}&token=${q(token)}" +
                "&audio_format=pcm_${PhraseDetector.SAMPLE_RATE}&commit_strategy=manual"
            open(url, onOpen, onMessage, onClosed, onError)
        }
    }

    /** ElevenLabs is always wss://. Debug builds also take a plain ws:// on this machine, so a fake
     *  Scribe server can stand in for ElevenLabs on the emulator (no real key, no credits). */
    private fun secureOrLocalDebug(url: String) = url.startsWith("wss://") ||
        (BuildConfig.DEBUG && Regex("^ws://(localhost|127\\.0\\.0\\.1|10\\.0\\.2\\.2)(:\\d+)?/").containsMatchIn(url))

    private fun open(
        url: String,
        onOpen: (ScribeListener.Socket) -> Unit,
        onMessage: (String) -> Unit,
        onClosed: (String) -> Unit,
        onError: (String) -> Unit,
    ) {
        var started = false // main thread only
        var ended = false
        lateinit var ws: WebSocket
        val socket = object : ScribeListener.Socket {
            override fun send(text: String) { ws.send(text) }
            override fun close() { ws.close(1000, null) }
        }
        val timeout = Runnable {
            if (!started && !ended) {
                ended = true
                ws.cancel()
                onError("connect timeout")
            }
        }
        fun end(reason: String) {
            if (ended) return
            ended = true
            main.removeCallbacks(timeout)
            if (started) onClosed(reason) else onError(reason)
        }
        ws = client.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
            override fun onMessage(webSocket: WebSocket, text: String) {
                main.post {
                    if (ended) return@post
                    if (!started) {
                        if (runCatching { JSONObject(text).optString("message_type") }.getOrNull() == "session_started") {
                            started = true
                            main.removeCallbacks(timeout)
                            onOpen(socket)
                        }
                        return@post
                    }
                    onMessage(text)
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
                main.post { end("closed $code") }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                main.post { end("closed $code") }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                main.post { end("failed ${response?.code ?: t.javaClass.simpleName}") }
            }
        })
        main.postDelayed(timeout, CONNECT_TIMEOUT_MS)
    }

    private companion object {
        const val CONNECT_TIMEOUT_MS = 6000L
    }
}

/**
 * The microphone at 16 kHz mono, in 250 ms chunks, posted to the main thread. Audio stays in memory
 * and goes only to the speech service; Birbal never saves it. [source] is read at each start: the
 * earbuds' microphone needs the voice-call source.
 */
class AudioRecordMic(private val main: Handler, private val source: () -> Int) : ScribeListener.Mic {
    private var record: AudioRecord? = null
    private var generation = 0 // chunks posted after a stop are dropped

    @SuppressLint("MissingPermission") // the app asks for the microphone before it listens
    override fun start(onChunk: (ShortArray) -> Unit) {
        stop()
        val min = AudioRecord.getMinBufferSize(PhraseDetector.SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val r = AudioRecord(source(), PhraseDetector.SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT, maxOf(min, PhraseDetector.CHUNK_SAMPLES * 4))
        if (r.state != AudioRecord.STATE_INITIALIZED) {
            r.release()
            throw IllegalStateException("microphone unavailable")
        }
        r.startRecording()
        record = r
        val mine = ++generation
        thread(name = "birbal-mic") {
            try {
                while (true) {
                    val chunk = ShortArray(PhraseDetector.CHUNK_SAMPLES)
                    var filled = 0
                    while (filled < chunk.size) {
                        val n = r.read(chunk, filled, chunk.size - filled)
                        if (n <= 0) return@thread
                        filled += n
                    }
                    main.post { if (generation == mine) onChunk(chunk) }
                }
            } finally {
                r.release()
            }
        }
    }

    override fun stop() {
        generation++
        val r = record ?: return
        record = null
        runCatching { r.stop() } // the reading thread sees the end and releases it
    }

    companion object {
        /** The phone's microphone, tuned for speech; the earbuds' one through the voice-call path. */
        fun sourceFor(earbudMic: Boolean) =
            if (earbudMic) MediaRecorder.AudioSource.VOICE_COMMUNICATION else MediaRecorder.AudioSource.VOICE_RECOGNITION
    }
}
