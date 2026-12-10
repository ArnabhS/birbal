package app.birbal.net

import android.os.Handler
import android.os.Looper
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject

/**
 * The /ws conversation with the server, as the web app has it: say hello with the language,
 * wait for "ready", then send; messages sent before that wait in a queue. Reconnects by itself
 * 1.5 s after a drop. Every callback runs on the main thread.
 */
class LiveSocket(
    private val server: Server,
    private val hello: () -> JSONObject,
    private val onMessage: (JSONObject) -> Unit,
    private val onConnected: (Boolean) -> Unit,
) {
    private val main = Handler(Looper.getMainLooper())
    private var ws: WebSocket? = null
    private var ready = false
    private var closed = false
    private val queue = ArrayDeque<JSONObject>()
    private var generation = 0

    fun connect() {
        closed = false
        val gen = ++generation
        ws = server.client.newWebSocket(Request.Builder().url(server.wsUrl()).build(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(hello().toString())
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                val msg = runCatching { JSONObject(text) }.getOrNull() ?: return
                main.post {
                    if (gen != generation) return@post
                    if (msg.optString("type") == "ready" && !msg.has("via")) {
                        ready = true
                        onConnected(true)
                        while (queue.isNotEmpty()) webSocket.send(queue.removeFirst().toString())
                    }
                    onMessage(msg)
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = dropped(gen)

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = dropped(gen)
        })
    }

    private fun dropped(gen: Int) {
        main.post { droppedNow(gen) }
    }

    private fun droppedNow(gen: Int) {
        if (gen != generation) return
        ready = false
        onConnected(false)
        if (!closed) main.postDelayed({ if (gen == generation && !closed) connect() }, RETRY_MS)
    }

    fun send(msg: JSONObject) {
        val socket = ws
        if (ready && socket != null) socket.send(msg.toString()) else queue.addLast(msg)
    }

    /** Close and connect again at once (a new server address, or a call ended). */
    fun reopen() {
        generation++
        ready = false
        ws?.close(1000, null)
        connect()
    }

    fun close() {
        closed = true
        generation++
        ready = false
        ws?.close(1000, null)
        ws = null
    }

    private companion object {
        const val RETRY_MS = 1500L
    }
}
