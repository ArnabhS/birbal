package app.birbal.net

import android.content.SharedPreferences
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

/**
 * The Birbal server this app talks to: the same backend as the web app (/ws and the /api endpoints).
 *
 * The server gives each browser a random owner id in a cookie so deals stay private to it;
 * the app keeps that cookie (per server address) like a browser does, so My deals stays yours.
 */
class Server(private val prefs: SharedPreferences) {
    private val cookies = PrefsCookieJar(prefs)

    val client: OkHttpClient = OkHttpClient.Builder()
        .cookieJar(cookies)
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .pingInterval(20, TimeUnit.SECONDS) // keeps the WebSocket open through proxies (Render)
        .build()

    /** e.g. "http://10.0.2.2:3000" (the emulator's view of the laptop) or "https://birbal.onrender.com". */
    var base: String
        get() = prefs.getString(KEY_BASE, null) ?: DEFAULT_BASE
        set(value) = prefs.edit().putString(KEY_BASE, normalize(value) ?: DEFAULT_BASE).apply()

    fun url(path: String): String = base + path

    fun wsUrl(): String = base.replaceFirst(Regex("^http"), "ws") + "/ws"

    suspend fun getJson(path: String): JSONObject = JSONObject(get(path))

    suspend fun getArray(path: String): JSONArray = JSONArray(get(path))

    private suspend fun get(path: String): String = withContext(Dispatchers.IO) {
        client.newCall(Request.Builder().url(url(path)).build()).execute().use { res ->
            if (!res.isSuccessful) throw IOException("HTTP ${res.code}")
            res.body.string()
        }
    }

    /** POST JSON; returns the status code and the parsed body (empty object if none). */
    suspend fun postJson(path: String, body: JSONObject = JSONObject()): Pair<Int, JSONObject> = withContext(Dispatchers.IO) {
        val req = Request.Builder().url(url(path))
            .post(body.toString().toRequestBody("application/json".toMediaType())).build()
        client.newCall(req).execute().use { res ->
            val text = res.body.string()
            res.code to (runCatching { JSONObject(text) }.getOrNull() ?: JSONObject())
        }
    }

    companion object {
        const val DEFAULT_BASE = "http://10.0.2.2:3000"
        private const val KEY_BASE = "server.base"

        /** "192.168.1.5:3000" -> "http://192.168.1.5:3000"; trailing slashes and paths dropped. */
        fun normalize(input: String): String? {
            var s = input.trim().trimEnd('/')
            if (s.isEmpty()) return null
            if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://$s"
            val url = s.toHttpUrlOrNull() ?: return null
            val port = if (url.port == HttpUrl.defaultPort(url.scheme)) "" else ":${url.port}"
            return "${url.scheme}://${url.host}$port"
        }
    }
}

/** Cookies kept across app restarts, per host, like a browser's. Holds only the owner id cookie in practice. */
private class PrefsCookieJar(private val prefs: SharedPreferences) : CookieJar {
    private fun key(url: HttpUrl) = "cookies.${url.host}:${url.port}"

    @Synchronized
    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        val kept = load(url).filter { old -> cookies.none { it.name == old.name } } + cookies
        val live = kept.filter { it.expiresAt > System.currentTimeMillis() }
        prefs.edit().putStringSet(key(url), live.map { it.toString() }.toSet()).apply()
    }

    @Synchronized
    override fun loadForRequest(url: HttpUrl): List<Cookie> =
        load(url).filter { it.expiresAt > System.currentTimeMillis() && it.matches(url) }

    private fun load(url: HttpUrl): List<Cookie> =
        (prefs.getStringSet(key(url), emptySet()) ?: emptySet()).mapNotNull { Cookie.parse(url, it) }
}
