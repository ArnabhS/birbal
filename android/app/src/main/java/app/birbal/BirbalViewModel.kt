package app.birbal

import android.app.Application
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import java.io.File
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import android.os.Handler
import android.os.LocaleList
import android.os.Looper
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import app.birbal.earbud.Earbuds
import app.birbal.earbud.EarbudContext
import app.birbal.earbud.EarbudState
import app.birbal.earbud.MediaKey
import app.birbal.earbud.Outcome
import app.birbal.earbud.START_TIMEOUT_MS
import app.birbal.earbud.decide
import app.birbal.earbud.settle
import app.birbal.net.LiveSocket
import app.birbal.net.Server
import app.birbal.recording.MediaCodecAac
import app.birbal.recording.Recorder
import app.birbal.recording.Recording
import app.birbal.recording.RecordingFlow
import app.birbal.recording.RecordingText
import app.birbal.recording.StopReason
import app.birbal.recording.TeeMic
import app.birbal.speech.AutoLanguage
import app.birbal.speech.AudioRecordMic
import app.birbal.speech.Listener
import app.birbal.speech.OkHttpScribeConnector
import app.birbal.speech.PhraseDebouncer
import app.birbal.speech.ScribeListener
import app.birbal.speech.SpeechEngine
import app.birbal.speech.SpeechFailure
import app.birbal.speech.Voice
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject

enum class Screen { LIVE, DEALS }

/** A line of the conversation: what was said, or what Birbal said. */
data class Line(val id: Int, val kind: Kind, val text: String, val highlights: Set<String> = emptySet(), val speaker: String = "") {
    enum class Kind { SAID, BIRBAL }
}

/** A card on screen: one the server sent (whisper, question, calculation, receipt...) or the AI's streamed answer. */
sealed interface Card {
    val key: String
    data class Server(override val key: String, val w: JSONObject) : Card
    data class Ask(override val key: String, val id: String, val text: String, val provider: String?, val done: Boolean) : Card
}

data class Interim(val text: String, val highlights: Set<String> = emptySet())

/**
 * Everything the app knows and does, the Android counterpart of the web app's App.jsx: the
 * /ws conversation, the cards, Birbal's voice, listening, the demos and the earbuds. The
 * server does all the understanding and every number; this only shows and speaks what it sends.
 */
class BirbalViewModel(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("birbal", Context.MODE_PRIVATE)
    val strings = Strings(app.assets.open("i18n.json").bufferedReader().use { it.readText() })
    val server = Server(prefs)
    private val voice = Voice(app)
    private val main = Handler(Looper.getMainLooper())

    // --- state the screens read ----------------------------------------------------------------

    var lang by mutableStateOf(prefs.getString("lang", null) ?: "auto"); private set
    var heardLang by mutableStateOf<String?>(null); private set
    /** The phone's own language: where Auto starts until a phrase is heard. */
    private val deviceLang = AutoLanguage.deviceLanguage(
        LocaleList.getDefault().let { list -> (0 until list.size()).map { list[it].toLanguageTag() } }, strings.languages)
    val ui: String get() = if (lang == "auto") heardLang ?: deviceLang else lang
    var config by mutableStateOf<JSONObject?>(null); private set
    var connected by mutableStateOf(false); private set
    var listening by mutableStateOf(false); private set
    var working by mutableStateOf(false); private set
    var speaking by mutableStateOf(false); private set
    var level by mutableStateOf(0f); private set
    var muted by mutableStateOf(prefs.getBoolean("muted", false)); private set
    val lines = mutableStateListOf<Line>()
    var interim by mutableStateOf<Interim?>(null); private set
    var deal by mutableStateOf(JSONObject()); private set
    var reply by mutableStateOf<Card?>(null); private set
    val cards = mutableStateListOf<Card>()
    var openFp by mutableStateOf<String?>(null); private set
    val receiptStatus = mutableStateMapOf<Int, String>()
    var receiptButton by mutableStateOf(false); private set
    var latencyMs by mutableStateOf<Long?>(null); private set
    var screen by mutableStateOf(Screen.LIVE)
    var notice by mutableStateOf<String?>(null); private set
    var samples by mutableStateOf<List<JSONObject>>(emptyList()); private set
    var playing by mutableStateOf(false); private set
    /** A playing demo holds before its next line while paused. */
    var demoPaused by mutableStateOf(false); private set
    /** The demo panel (the Demo tab) is open. */
    var demoOpen by mutableStateOf(false)
    /** The first-run walk-through was finished or skipped, on this phone. */
    var onboarded by mutableStateOf(prefs.getBoolean("onboarded", false)); private set
    var deals by mutableStateOf<JSONObject?>(null); private set
    var callOn by mutableStateOf(false); private set
    var voiceFailed by mutableStateOf(false); private set
    var earbudArmed by mutableStateOf(false); private set
    var earbudLearning by mutableStateOf(false); private set
    var earbudLastKey by mutableStateOf<MediaKey?>(null); private set
    var earbudLastSource by mutableStateOf<String?>(null); private set
    var earbudKeys by mutableStateOf<Pair<MediaKey?, MediaKey?>>(null to null); private set
    var earbudMic by mutableStateOf(false); private set

    // The deal's recording: in memory only, until the person saves or shares it.
    /** The person's switch for this deal (off by default, never remembered). */
    var recordOn by mutableStateOf(false); private set
    var recordingLive by mutableStateOf(false); private set
    var recordingSeconds by mutableStateOf(0); private set
    /** The finished recording, shown on its card until deleted or a new deal starts. */
    var recording by mutableStateOf<Recording?>(null); private set
    /** Saved to the phone or shared: New deal won't ask before dropping it. */
    var recordingKept by mutableStateOf(false); private set
    /** The server's answer for its fingerprint: saved, waiting or refused; null while sending. */
    var recordingStatus by mutableStateOf<String?>(null); private set
    var confirmDropRecording by mutableStateOf(false); private set
    /** "Check a recording" on My deals: deal id to whether the picked file matched. */
    val recordingChecks = mutableStateMapOf<Int, Boolean>()

    /** The activity asks for the microphone, then calls back; set by MainActivity. */
    var requestMic: ((granted: () -> Unit) -> Unit)? = null
    /** The walk-through's "Mic chalu karein": asks for the permission only, and says whether it was given. */
    var requestMicPermission: (((Boolean) -> Unit) -> Unit)? = null

    fun askMicPermission(answer: (Boolean) -> Unit) = requestMicPermission?.invoke(answer) ?: answer(false)

    fun finishOnboarding() {
        onboarded = true
        prefs.edit().putBoolean("onboarded", true).apply()
    }

    // --- internals ------------------------------------------------------------------------------

    private class Pending(val endedAt: Long?, val speaker: String?, val done: CompletableDeferred<Unit>, var measured: Boolean = false)

    private val pending = HashMap<String, Pending>()
    private var nextId = 1
    private var lineId = 1
    private var cardSeq = 0
    private val speech = Mutex()
    private var speakingCount = 0
    private var voiceErrors = 0
    private var readbackSince = 0L
    private var earbudState = EarbudState()
    private var earbudAwaitingUntil = 0L
    private var demoJob: Job? = null

    private val socket = LiveSocket(server,
        hello = { JSONObject().put("type", "hello").put("lang", lang) },
        onMessage = ::onMessage,
        onConnected = { up ->
            connected = up
            val offline = strings.t(ui, "offline")
            if (!up) notice = offline else if (notice == offline) notice = null
        })

    private val held = PhraseDebouncer(
        send = { text, endedAt -> submitUtterance(text, endedAt) },
        onHeld = { text -> interim = if (text.isNotEmpty()) Interim(text) else null },
        timers = { ms, block -> val r = Runnable(block); main.postDelayed(r, ms); { main.removeCallbacks(r) } },
        now = { SystemClock.elapsedRealtime() },
    )

    /** Scribe failed this session (no Speech to Text access, out of credits): Android's recognizer from now on. */
    var scribeFailed by mutableStateOf(false); private set

    /** ElevenLabs Scribe when the server has that key (it detects the language), else Android's own recognizer. */
    val scribeOn: Boolean get() = config?.optJSONObject("speech")?.optBoolean("elevenlabs") == true && !scribeFailed

    private fun onSpeechFailed(reason: SpeechFailure) {
        if (reason == SpeechFailure.CLOUD_FAILED) {
            scribeFailed = true
            endRecording(StopReason.SCRIBE_FAILED) // Android's recognizer takes the mic now
            if (listening) {
                // Like the web: move to the next engine and keep listening.
                engine = androidListener
                val (primary, extras) = recognizerLocales()
                androidListener.start(primary, extras)
                updateService()
            }
            return
        }
        listening = false
        endRecording(StopReason.STOPPED)
        updateService()
        earbudState = settle(earbudState)
        notice = strings.t(ui, if (reason == SpeechFailure.NO_PERMISSION) "micBlocked" else "noSpeech")
    }

    private val androidListener = Listener(app,
        onInterim = ::onInterim,
        onFinal = { text, endedAt -> held.final(text, endedAt) },
        onLevel = { level = it },
        onStarted = { earbudState = settle(earbudState) },
        onFatal = ::onSpeechFailed)

    private val scribe = ScribeListener(
        connector = OkHttpScribeConnector(server, viewModelScope, main),
        mic = TeeMic(AudioRecordMic(main) { AudioRecordMic.sourceFor(earbudMic) }) { chunk ->
            if (recorder.active) {
                recorder.onChunk(chunk)
                recordingSeconds = recorder.elapsedSeconds
            }
        },
        onInterim = ::onInterim,
        onFinal = { text, endedAt -> held.final(text, endedAt) },
        onLevel = { level = it },
        onStarted = { earbudState = settle(earbudState) },
        onFatal = ::onSpeechFailed,
        timers = { ms, block -> val r = Runnable(block); main.postDelayed(r, ms); { main.removeCallbacks(r) } },
        now = { SystemClock.elapsedRealtime() },
    )

    private val encodeThread = Executors.newSingleThreadExecutor { r -> Thread(r, "birbal-recording") }
    private val recorder = Recorder({ MediaCodecAac() }, encodeThread, { System.currentTimeMillis() },
        onLimit = { main.post { endRecording(StopReason.LIMIT) } },
        onFailed = { main.post { endRecording(StopReason.ENCODER_FAILED) } })
    /** Listening stopped and the last chunks are still being encoded: New deal must ask first. */
    private var recordingFinishing = false
    private val recordingFlow = RecordingFlow()

    /** The engine listening now (chosen when listening starts). */
    private var engine: SpeechEngine = androidListener

    private val earbuds = Earbuds(app, prefs, onKey = ::onEarbudKey, onChange = ::syncEarbuds)

    init {
        ListeningService.onStopTapped = { stopListening() }
        clearShared() // a shared copy from last time: Android gives no signal when the other app is done
        syncEarbuds()
        connect()
    }

    /** Get the owner cookie first (any page or API sets it), then open the conversation. */
    private var connectJob: Job? = null

    private fun connect() {
        // A new address cancels the old one's loading, so its late answer can't overwrite the new one's.
        connectJob?.cancel()
        connectJob = viewModelScope.launch {
            // runCatching also catches the cancellation, so check after each call before writing.
            val cfg = runCatching { server.getJson("/api/config") }.getOrNull()
            ensureActive()
            config = cfg
            socket.connect()
            val list = runCatching { server.getArray("/api/samples") }.getOrNull()?.let { a -> (0 until a.length()).map { a.getJSONObject(it) } } ?: emptyList()
            ensureActive()
            samples = list
            loadDeals()
        }
    }

    /** A new server address: reconnect there with a clean screen. */
    fun changeServer(address: String): Boolean {
        val clean = Server.normalize(address) ?: return false
        stopDemo()
        stopListening()
        server.base = clean
        clearScreen()
        config = null
        deals = null
        socket.close()
        connect()
        return true
    }

    fun refreshConfig() {
        viewModelScope.launch { config = runCatching { server.getJson("/api/config") }.getOrNull() ?: config }
    }

    // --- sending ---------------------------------------------------------------------------------

    private fun send(msg: JSONObject) = socket.send(msg)

    /** Send a final phrase; completes once its result is shown (and the whisper spoken). */
    private fun submitUtterance(text: String, endedAt: Long = SystemClock.elapsedRealtime(), speaker: String? = null,
                                demo: Boolean = false, demoAi: Boolean = false): CompletableDeferred<Unit> {
        val id = nextId++
        val done = CompletableDeferred<Unit>()
        pending[id.toString()] = Pending(endedAt, speaker, done)
        interim = null
        working = true
        send(JSONObject().put("type", "utterance").put("id", id).put("text", text).apply {
            if (demo) put("demo", true)
            if (demoAi) put("demo_ai", true)
        })
        return done
    }

    /** Typed text (the fallback for no mic): goes straight to Birbal. */
    fun sendTyped(text: String) {
        if (text.isBlank() || callOn) return
        submitUtterance(text.trim())
    }

    /** A button press for the server (receipt, taps, deal questions). */
    private fun sendControl(msg: JSONObject): CompletableDeferred<Unit> {
        val id = nextId++
        val done = CompletableDeferred<Unit>()
        pending[id.toString()] = Pending(null, null, done)
        send(msg.put("id", id))
        return done
    }

    fun makeReceipt() { if (!callOn) sendControl(JSONObject().put("type", "receipt")) }

    /** The borrower's three taps: carries the fingerprint of the read-back shown. */
    fun confirmByTaps(fingerprint: String) = sendControl(JSONObject().put("type", "confirm").put("who", "user")
        .put("method", "triple_tap").put("fingerprint", fingerprint))

    fun newSignQr(dealId: Int?) {
        if (!callOn) sendControl(JSONObject().put("type", "sign_qr").apply { if (dealId != null) put("deal_id", dealId) })
    }

    fun askBalance(dealId: Int) = sendControl(JSONObject().put("type", "ask").put("intent", "get_balance").put("deal_id", dealId))

    fun playReceipt(dealId: Int?) = sendControl(JSONObject().put("type", "ask").put("intent", "play_receipt").apply { if (dealId != null) put("deal_id", dealId) })

    // --- messages from the server -------------------------------------------------------------------

    private fun onMessage(msg: JSONObject) {
        val type = msg.optString("type")
        when {
            msg.optString("via") == "phone" -> onPhoneMessage(msg)
            type == "ready" -> {
                callOn = msg.optBoolean("call")
                msg.optJSONObject("deal")?.takeIf { it.length() > 0 }?.let { deal = it }
                val rb = msg.optJSONObject("readback")
                val fp = rb?.optJSONObject("receipt")?.optString("fingerprint")
                if (rb != null && !fp.isNullOrEmpty() && fp != openFp) onResult(JSONObject().put("type", "result").put("confidence", "memory").put("whisper", rb))
                recordingFlow.onReady().forEach(::send) // a fingerprint the server hadn't answered yet
            }
            type == "highlight" -> interim?.let { interim = it.copy(highlights = msg.optJSONArray("highlights").strings()) }
            type == "result" -> onResult(msg)
            type == "recording" -> recordingFlow.onReply(msg.optString("id"), msg.optString("status"))?.let { recordingStatus = it }
            type.startsWith("ask_") -> onAsk(msg)
        }
    }

    private fun onPhoneMessage(msg: JSONObject) {
        when (msg.optString("type")) {
            "call_started" -> {
                callOn = true
                stopDemo()
                stopListening()
                stopAllSpeech()
            }
            "call_ended" -> {
                callOn = false
                working = false
                socket.reopen() // the screen picks up the deal as the call left it
            }
            "reset" -> clearScreen()
            "result" -> onResult(JSONObject(msg.toString()).put("id", "phone-${msg.opt("id") ?: ""}"))
            else -> if (msg.optString("type").startsWith("ask_")) onAsk(JSONObject(msg.toString()).put("id", "phone-${msg.opt("id") ?: ""}"))
        }
    }

    private fun onResult(msg: JSONObject) {
        val id = msg.opt("id")?.toString() ?: ""
        val p = pending[id]
        val asking = msg.optString("confidence") == "ask"
        if (!asking) pending.remove(id)
        working = false
        msg.optString("lang").takeIf { it.isNotEmpty() && lang == "auto" && it != heardLang }?.let {
            heardLang = it
            listenFor() // Auto: listen next for the language just heard first
        }
        msg.optJSONObject("deal")?.let { deal = it }
        msg.optString("transcript").takeIf { it.isNotEmpty() }?.let { said ->
            val who = when (p?.speaker) {
                null -> ""
                "lender" -> otherSideWord()
                else -> strings.t(ui, "you")
            }
            lines += Line(lineId++, Line.Kind.SAID, said, msg.optJSONArray("highlights").strings(), who)
        }
        if (asking) {
            working = true // the AI is answering: its card appears only if it has something to say
            return
        }
        val w = msg.optJSONObject("whisper")
        if (w == null) {
            p?.done?.complete(Unit)
            return
        }
        // The sign QR works for a set time from now; the card counts down to this moment.
        if (w.has("sign_expires_in")) w.put("sign_until", System.currentTimeMillis() + w.optLong("sign_expires_in") * 1000)
        val receipt = w.optJSONObject("receipt")
        if (receipt != null && receipt.has("id") && receipt.has("status")) receiptStatus[receipt.optInt("id")] = receipt.optString("status")
        val event = w.optString("event")
        // One read-back at a time waits for taps: the newest. Signing or editing closes it.
        val fp = receipt?.optString("fingerprint").orEmpty()
        if (receipt?.optBoolean("tap") == true && fp.isNotEmpty()) {
            if (openFp != fp) readbackSince = SystemClock.elapsedRealtime()
            openFp = fp
        } else if (event in CLOSES_READBACK) {
            openFp = null
        }
        // A "haan" from the earbuds is answered by ear.
        if (earbudAwaitingUntil > 0) {
            if (SystemClock.elapsedRealtime() > earbudAwaitingUntil) earbudAwaitingUntil = 0
            else if (event == "receipt_user_signed") { earbudAwaitingUntil = 0; earbuds.tone(true) }
            else if (event in setOf("receipt_stale", "receipt_nothing_to_confirm", "receipt_editing")) { earbudAwaitingUntil = 0; earbuds.tone(false) }
        }
        val card = Card.Server("r$id-${cardSeq++}", w)
        reply = card
        cards += card
        w.optString("headline").takeIf { it.isNotEmpty() }?.let { lines += Line(lineId++, Line.Kind.BIRBAL, it) }
        receiptButton = w.optString("type") == "whisper" || event == "receipt_editing" || event == "receipt_cancelled"
        if (event in MEMORY_REFRESH) loadDeals()
        if (event == "show_record") screen = Screen.DEALS

        val shownAt = SystemClock.elapsedRealtime()
        val say = w.optString("speak")
        if (!muted && say.isNotEmpty() && msg.optString("via") != "phone") {
            viewModelScope.launch {
                val startedAt = speakInTurn(say, w.optString("lang").ifEmpty { ui }, w.optString("speak_id").ifEmpty { null })
                p?.endedAt?.let { latencyMs = (startedAt ?: shownAt) - it }
                p?.done?.complete(Unit)
            }
        } else {
            p?.endedAt?.let { latencyMs = shownAt - it }
            p?.done?.complete(Unit)
        }
    }

    private fun onAsk(msg: JSONObject) {
        val id = msg.opt("id")?.toString() ?: ""
        when (msg.optString("type")) {
            "ask_delta" -> {
                if (muted) firstOutput(id, SystemClock.elapsedRealtime())
                val r = reply
                reply = if (r is Card.Ask && r.id == id) r.copy(text = r.text + msg.optString("text"))
                else Card.Ask("a$id", id, msg.optString("text"), null, false)
                receiptButton = false
            }
            "ask_sentence" -> {
                if (msg.optString("via") == "phone" || muted) return
                val say = msg.optString("speak").ifEmpty { return }
                viewModelScope.launch {
                    val startedAt = speakInTurn(say, ui, msg.optString("speak_id").ifEmpty { null })
                    firstOutput(id, startedAt ?: SystemClock.elapsedRealtime())
                }
            }
            "ask_end" -> {
                working = false
                if (msg.optString("error") == "ai unavailable") notice = strings.t(ui, "aiBusy")
                val text = msg.optString("text")
                if (text.isNotEmpty()) {
                    val done = Card.Ask("a$id", id, text, msg.text("provider").ifEmpty { null }, true)
                    val r = reply
                    if ((r is Card.Ask && r.id == id) || msg.optString("via") == "phone") reply = done
                    cards += done.copy(key = "a$id-${cardSeq++}")
                    lines += Line(lineId++, Line.Kind.BIRBAL, text)
                }
                val p = pending.remove(id)
                // Done once everything queued to be said has been said.
                viewModelScope.launch { speech.withLock { }; p?.done?.complete(Unit) }
            }
        }
    }

    private fun firstOutput(id: String, at: Long) {
        val p = pending[id] ?: return
        if (p.endedAt != null && !p.measured) {
            p.measured = true
            latencyMs = at - p.endedAt
        }
    }

    private fun otherSideWord(): String =
        if (isLoanKind(deal.text("kind").ifEmpty { null })) strings.t(ui, "lender")
        else deal.text("other_side").ifEmpty { strings.t(ui, "roleOtherFallback") }

    // --- Birbal's voice --------------------------------------------------------------------------------

    /** Speak after anything already being said (one voice at a time). Returns when it started. */
    private suspend fun speakInTurn(text: String, langCode: String, speakId: String?): Long? = speech.withLock {
        speakingCount++
        speaking = true
        engine.pause() // don't transcribe our own whisper
        try {
            speakNow(text, langCode, speakId)
        } finally {
            speakingCount--
            if (speakingCount <= 0) speaking = false
            engine.resume()
        }
    }

    private suspend fun speakNow(text: String, langCode: String, speakId: String?): Long? {
        val cloud = config?.optJSONObject("voice")?.optBoolean("elevenlabs") == true
        if (speakId != null && cloud && !voiceFailed) {
            try {
                return voice.playUrl(server.url("/api/tts?id=$speakId")).also { voiceErrors = 0 }
            } catch (e: Exception) {
                // Two failures in a row (no credits, outage): stay on the phone's voice.
                if (++voiceErrors >= 2) voiceFailed = true
            }
        }
        return voice.speak(text, strings.language(langCode).locale)
    }

    private fun stopAllSpeech() = voice.stopAll()

    fun toggleMute() {
        muted = !muted
        prefs.edit().putBoolean("muted", muted).apply()
        if (muted) stopAllSpeech()
    }

    // --- listening ---------------------------------------------------------------------------------------

    private fun onInterim(text: String) {
        held.speaking()
        val before = held.text
        val shown = if (before.isNotEmpty()) "$before $text" else text
        interim = Interim(shown, interim?.highlights ?: emptySet())
        send(JSONObject().put("type", "interim").put("text", shown))
    }

    fun toggleListening() {
        if (listening) stopListening() else startListening()
    }

    fun startListening() {
        if (callOn || listening) return
        val ask = requestMic
        if (ask == null) return
        ask {
            stopDemo()
            notice = null
            listening = true
            engine = if (scribeOn) scribe else androidListener
            val (primary, extras) = recognizerLocales()
            engine.start(primary, extras)
            maybeStartRecording()
            updateService()
        }
    }

    /**
     * With Scribe the app's own mic does the listening, so a microphone service with a notification
     * keeps it (and the recording) going with the screen off. Android's recognizer belongs to
     * Google's service, which this can't keep alive: that path still stops in the background.
     */
    private fun updateService() {
        val app = getApplication<Application>()
        val text = strings.t(ui, "listeningHint") + if (recordingLive) " · " + RecordingText.t(ui, "recordingNow") else ""
        if (listening && engine === scribe) ListeningService.show(app, text, strings.t(ui, "stop"))
        else ListeningService.stop(app)
    }

    /** The app left the screen: Scribe keeps listening through the service; Android's recognizer can't. */
    fun onBackground() {
        if (engine !== scribe) stopListening()
    }

    private fun recognizerLocales() =
        AutoLanguage.recognizerLocales(lang, heardLang, deviceLang) { strings.language(it).locale }

    private fun listenFor() {
        val (primary, extras) = recognizerLocales()
        engine.setLocale(primary, extras)
    }

    fun stopListening() {
        if (!listening) return
        held.flush()
        endRecording(StopReason.STOPPED)
        engine.stop()
        listening = false
        updateService()
        interim = null
        earbudState = settle(earbudState)
    }

    // --- the deal's recording --------------------------------------------------------------------------

    /** The person's switch: recording runs while listening runs, and only with Scribe (our own mic). */
    fun toggleRecord() {
        if (!scribeOn) return
        recordOn = !recordOn
        if (recordOn) maybeStartRecording() else endRecording(StopReason.STOPPED)
        updateService()
    }

    private fun maybeStartRecording() {
        if (!recordOn || !listening || engine !== scribe || recorder.active) return
        if (recording != null && !recordingKept) {
            notice = RecordingText.t(ui, "finishFirst")
            recordOn = false
            return
        }
        recording = null
        recordingStatus = null
        recordingSeconds = 0
        recorder.start()
        recordingLive = true
        // Everyone in the conversation hears that it is being recorded (and the recording has it).
        if (muted) notice = RecordingText.t(ui, "sayItYourself")
        else viewModelScope.launch { speakInTurn(RecordingText.t(ui, "notice"), ui, null) }
    }

    /** Ends the recording; once every chunk is encoded, its card shows and its fingerprint goes to the deal. */
    private fun endRecording(reason: StopReason) {
        if (!recorder.active) return
        recordingLive = false
        recordOn = false
        recordingFinishing = true
        val dealAtStop = recordingFlow.deal
        recorder.stop(reason) { r ->
            main.post {
                recordingFinishing = false
                if (r == null) {
                    if (reason == StopReason.ENCODER_FAILED) notice = RecordingText.t(ui, "reasonEncoder")
                    return@post
                }
                // Null when New deal dropped it while it was finishing: it belongs to that deal.
                val msg = recordingFlow.onRecorded(r, dealAtStop) ?: return@post
                recording = r
                recordingKept = false
                recordingStatus = null
                if (connected) send(msg) // otherwise it goes on the next "ready"
            }
        }
        updateService()
    }

    private fun recordingName(r: Recording) =
        "birbal-deal-" + SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(Date(r.startedAt)) + ".aac"

    /** For the "create document" picker: the name the person sees first. */
    fun recordingFileName(): String? = recording?.let(::recordingName)

    /** The person picked where to save it on their phone. */
    fun saveRecording(uri: Uri) {
        val r = recording ?: return
        val app = getApplication<Application>()
        viewModelScope.launch {
            val ok = withContext(Dispatchers.IO) {
                runCatching { app.contentResolver.openOutputStream(uri)!!.use { it.write(r.bytes) } }.isSuccess
            }
            if (ok && recording === r) recordingKept = true
            notice = RecordingText.t(ui, if (ok) "saved" else "saveFailed")
        }
    }

    /** A copy for Android's share menu, in the app's private cache (cleared on the next start and New deal). */
    fun shareRecording(): Intent? {
        val r = recording ?: return null
        val app = getApplication<Application>()
        return runCatching {
            val dir = File(app.cacheDir, "share").apply { mkdirs() }
            val file = File(dir, recordingName(r)).apply { writeBytes(r.bytes) }
            val uri = FileProvider.getUriForFile(app, "app.birbal.share", file)
            Intent.createChooser(Intent(Intent.ACTION_SEND).setType("audio/aac").putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null)
        }.getOrNull()
    }

    fun deleteRecording() {
        recording = null
        recordingKept = false
        recordingStatus = null
        clearShared()
    }

    private fun clearShared() {
        runCatching { File(getApplication<Application>().cacheDir, "share").deleteRecursively() }
    }

    /** "Check a recording": the picked file's SHA-256, worked out on the phone, against the deal's. */
    fun checkRecording(dealId: Int, expected: String, uri: Uri) {
        val app = getApplication<Application>()
        viewModelScope.launch {
            val actual = withContext(Dispatchers.IO) {
                runCatching {
                    val digest = MessageDigest.getInstance("SHA-256")
                    app.contentResolver.openInputStream(uri)!!.use { input ->
                        val buf = ByteArray(64 * 1024)
                        while (true) {
                            val n = input.read(buf)
                            if (n < 0) break
                            digest.update(buf, 0, n)
                        }
                    }
                    digest.digest().joinToString("") { "%02x".format(it) }
                }.getOrNull()
            }
            recordingChecks[dealId] = actual == expected
        }
    }

    fun changeLanguage(code: String) {
        lang = code
        prefs.edit().putString("lang", code).apply()
        if (code != "auto") heardLang = null
        listenFor()
        send(JSONObject().put("type", "lang").put("lang", code))
    }

    // --- deals ------------------------------------------------------------------------------------------

    fun newDeal() {
        if (callOn) return
        if (recordingLive || recordingFinishing || (recording != null && !recordingKept)) {
            confirmDropRecording = true // the person decides: an unsaved recording would be lost
            return
        }
        startNewDeal()
    }

    /** New deal, answered from the "Recording not saved" question: true deletes it and starts. */
    fun answerDropRecording(drop: Boolean) {
        confirmDropRecording = false
        if (!drop) return
        if (recordingLive) {
            recordingLive = false
            recorder.stop(StopReason.NEW_DEAL) { } // dropped: never saved, never fingerprinted
            updateService()
        }
        startNewDeal()
    }

    private fun startNewDeal() {
        recording = null
        recordingKept = false
        recordingStatus = null
        recordOn = false // each deal is recorded only when the person switches it on for that deal
        clearShared()
        held.cancel()
        // Unanswered fingerprints go before the reset, so they land on the deal they were recorded in.
        recordingFlow.onNewDeal().forEach(::send)
        send(JSONObject().put("type", "reset"))
        clearScreen()
    }

    private fun clearScreen() {
        stopAllSpeech()
        lines.clear()
        cards.clear()
        interim = null
        deal = JSONObject()
        reply = null
        openFp = null
        receiptButton = false
        latencyMs = null
        working = false
    }

    fun loadDeals() {
        viewModelScope.launch { deals = runCatching { server.getJson("/api/deals") }.getOrNull() ?: deals }
    }

    fun resetDemo() {
        viewModelScope.launch {
            runCatching { server.postJson("/api/demo/reset") }
            loadDeals()
        }
    }

    // --- sample conversations ------------------------------------------------------------------------------

    fun aiKindsReady(): Boolean = config?.optJSONObject("llm")?.let { it.text("provider").isNotEmpty() && it.optBoolean("all_kinds") } == true

    fun playSample(sample: JSONObject) {
        if (sample.optBoolean("needs_ai") && !aiKindsReady()) return
        if (callOn) return
        stopListening()
        stopDemo()
        val sampleLang = sample.optString("lang")
        if (lang != "auto" && sampleLang != lang) changeLanguage(sampleLang)
        newDeal()
        screen = Screen.LIVE
        val locale = strings.language(sampleLang).locale
        val voices = sample.optJSONObject("voices")
        val genders = mapOf("lender" to (voices?.optString("lender")?.ifEmpty { null } ?: "female"),
            "user" to (voices?.optString("user")?.ifEmpty { null } ?: "male"))
        playing = true
        demoJob = viewModelScope.launch {
            try {
                val turns = sample.optJSONArray("turns") ?: JSONArray()
                for (index in 0 until turns.length()) {
                    while (demoPaused) delay(120)
                    val turn = turns.getJSONObject(index)
                    if (turn.optString("action") == "triple_tap") {
                        // The borrower taps three times: wait for the read-back, a pause so the button is seen, then the taps.
                        val fp = withTimeoutOrNull(8000) { while (openFp == null) delay(100); openFp }
                        if (fp == null) {
                            notice = strings.t(ui, "demoNoReadback")
                            break
                        }
                        delay(900)
                        confirmByTaps(fp).await()
                        delay(350)
                        continue
                    }
                    val text = turn.optString("text")
                    if (!muted) speakDemoLine(sample.optString("id"), index, text, locale, genders[turn.optString("speaker")] ?: "female")
                    else delay((1200 + text.length * 45L).coerceAtMost(6000))
                    while (demoPaused) delay(120)
                    submitUtterance(text, SystemClock.elapsedRealtime(), turn.optString("speaker"), demo = true,
                        demoAi = sample.optBoolean("needs_ai")).await()
                    delay(350)
                }
            } finally {
                playing = false
                demoPaused = false
            }
        }
    }

    /** A demo line in its person's voice: ElevenLabs when the server has it, else the phone's voice, pitched. */
    private suspend fun speakDemoLine(script: String, turn: Int, text: String, locale: String, gender: String) {
        if (config?.optJSONObject("voice")?.optBoolean("elevenlabs") == true && !voiceFailed) {
            val ok = runCatching {
                val (code, body) = server.postJson("/api/demo-speech", JSONObject().put("script", script).put("turn", turn))
                if (code == 200) voice.playUrl(server.url("/api/tts?id=${body.getString("speak_id")}")) else null
            }.getOrNull()
            if (ok != null) return
        }
        voice.speak(text, locale, pitch = if (gender == "female") 1.15f else 0.85f, rate = 0.98f)
    }

    fun stopDemo() {
        demoJob?.cancel()
        demoJob = null
        playing = false
        demoPaused = false
    }

    /** Pause lets the line being spoken finish, then holds the demo until play. */
    fun toggleDemoPause() {
        if (playing) demoPaused = !demoPaused
    }

    // --- earbuds ------------------------------------------------------------------------------------------

    fun setEarbuds(on: Boolean) = if (on) earbuds.arm() else earbuds.disarm()

    fun learnEarbud(action: app.birbal.earbud.Action, done: (Boolean, MediaKey?) -> Unit) = earbuds.learn(action, done)

    fun resetEarbuds() = earbuds.resetBindings()

    fun headsetMicAvailable() = earbuds.headsetMicAvailable()

    fun useEarbudMic(on: Boolean) {
        earbudMic = earbuds.useHeadsetMic(on) && on
    }

    private fun syncEarbuds() {
        earbudArmed = earbuds.armed
        earbudLearning = earbuds.isLearning
        earbudLastKey = earbuds.lastKey
        earbudLastSource = earbuds.lastSource?.summary()
        earbudKeys = earbuds.startKey() to earbuds.confirmKey()
    }

    private fun onEarbudKey(key: MediaKey) {
        val now = SystemClock.elapsedRealtime()
        val ctx = EarbudContext(armed = earbuds.armed, bindings = earbuds.bindings,
            readbackFingerprint = openFp, readbackSince = if (openFp != null) readbackSince else null)
        val d = decide(earbudState, key, ctx, now)
        earbudState = d.state
        when (d.outcome) {
            Outcome.TOGGLE -> {
                if (callOn) { earbudState = settle(earbudState); return }
                toggleListening()
                if (!listening) earbudState = settle(earbudState)
                main.postDelayed({ earbudState = settle(earbudState) }, START_TIMEOUT_MS)
            }
            Outcome.CONFIRM -> {
                earbudAwaitingUntil = now + 6000
                d.fingerprint?.let { confirmByTaps(it) }
            }
            Outcome.NOTHING -> earbuds.tone(false)
            Outcome.KEEPALIVE, Outcome.IGNORE -> Unit
        }
    }

    fun dismissNotice() { notice = null }

    /** The user said no to the microphone: say how to allow it, and that the demos still work. */
    fun micDenied() {
        notice = "Birbal needs the microphone to listen. Allow it in Settings > Apps > Birbal > Permissions, or try a demo."
    }

    override fun onCleared() {
        stopDemo()
        recorder.stop(StopReason.STOPPED) { }
        encodeThread.shutdown()
        engine.stop()
        ListeningService.onStopTapped = null
        ListeningService.stop(getApplication())
        earbuds.disarm()
        socket.close()
        voice.shutdown()
    }

    private companion object {
        val MEMORY_REFRESH = setOf("receipt_user_signed", "receipt_signed_both", "receipt_lender_refused", "payment_logged",
            "payment_confirmed", "payment_unconfirmed")
        val CLOSES_READBACK = setOf("receipt_user_signed", "receipt_editing", "receipt_cancelled", "receipt_nothing_to_confirm")
    }
}

fun JSONArray?.strings(): Set<String> = if (this == null) emptySet() else (0 until length()).map { optString(it) }.toSet()
