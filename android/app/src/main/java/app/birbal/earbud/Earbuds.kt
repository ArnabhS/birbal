package app.birbal.earbud

import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.ToneGenerator
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.view.InputDevice
import android.view.KeyEvent

/**
 * Earbud control through Android's media buttons: a media session receives the earbuds'
 * double tap (next track) and triple tap (previous track), and [EarbudRules] decides what
 * they mean. Android sends media keys to the app that last played sound, so while this is on
 * the app plays a silent sound it makes in memory; it records nothing.
 *
 * Also lets the app listen through the earbuds' own microphone, when the user asks for it.
 */
class Earbuds(
    context: Context,
    private val prefs: SharedPreferences,
    private val onKey: (MediaKey) -> Unit,
    private val onChange: () -> Unit,
) {
    private val app = context.applicationContext
    private val audio = app.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private val main = Handler(Looper.getMainLooper())
    private var session: MediaSession? = null
    private var silence: AudioTrack? = null
    private var learning: ((MediaKey) -> Unit)? = null

    var armed = false
        private set
    var lastKey: MediaKey? = null
        private set

    /** Where the last key came from (diagnostic, see [KeySource]). */
    var lastSource: KeySource? = null
        private set

    var bindings: Map<MediaKey, Action> = loadBindings()
        private set

    /** Turn earbud control on (from a tap in the app). */
    fun arm() {
        if (armed) return
        val s = MediaSession(app, "Birbal").apply {
            setCallback(object : MediaSession.Callback() {
                override fun onMediaButtonEvent(intent: Intent): Boolean {
                    val event = keyEvent(intent) ?: return false
                    if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                        val from = KeySource.of(event, sender())
                        Log.i(TAG, from.logLine(event.keyCode))
                        keyFor(event.keyCode)?.let { main.post { deliver(it, from) } }
                    }
                    return true
                }
            }, main)
            setPlaybackState(PlaybackState.Builder()
                .setActions(PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or PlaybackState.ACTION_PLAY_PAUSE or
                    PlaybackState.ACTION_SKIP_TO_NEXT or PlaybackState.ACTION_SKIP_TO_PREVIOUS or
                    PlaybackState.ACTION_FAST_FORWARD or PlaybackState.ACTION_REWIND or PlaybackState.ACTION_STOP)
                .setState(PlaybackState.STATE_PLAYING, 0, 1f, SystemClock.elapsedRealtime())
                .build())
            isActive = true
        }
        session = s
        silence = silentLoop().also { it.play() }
        armed = true
        onChange()
    }

    fun disarm() {
        if (!armed) return
        armed = false
        learning = null
        session?.run { isActive = false; release() }
        session = null
        silence?.run { runCatching { stop() }; release() }
        silence = null
        onChange()
    }

    /** The next bindable key pressed becomes [action]'s key (brands map gestures differently). */
    fun learn(action: Action, done: (ok: Boolean, key: MediaKey?) -> Unit) {
        learning = { key ->
            learning = null
            if (key !in BINDABLE_KEYS) {
                done(false, key)
            } else {
                val start = if (action == Action.TOGGLE) key else startKey()
                val confirm = if (action == Action.CONFIRM) key else confirmKey()
                if (validMapping(start, confirm)) {
                    bindings = bindingsOf(start!!, confirm!!)
                    saveBindings()
                    done(true, key)
                } else done(false, key)
            }
            onChange()
        }
        main.postDelayed({ if (learning != null) { learning = null; done(false, null); onChange() } }, 15_000)
        onChange()
    }

    val isLearning: Boolean get() = learning != null

    fun resetBindings() {
        bindings = DEFAULT_BINDINGS
        saveBindings()
        onChange()
    }

    fun startKey(): MediaKey? = bindings.entries.firstOrNull { it.value == Action.TOGGLE }?.key
    fun confirmKey(): MediaKey? = bindings.entries.firstOrNull { it.value == Action.CONFIRM }?.key

    /** Short sounds in the ear: three rising tones when the receipt was confirmed, a low one when not. */
    fun tone(confirmed: Boolean) {
        val gen = runCatching { ToneGenerator(AudioManager.STREAM_MUSIC, 70) }.getOrNull() ?: return
        gen.startTone(if (confirmed) ToneGenerator.TONE_PROP_ACK else ToneGenerator.TONE_PROP_NACK, 400)
        main.postDelayed({ gen.release() }, 600)
    }

    /** The app that sent this key to our session (Android 9+), e.g. the Bluetooth stack or another app. */
    private fun sender(): String? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) runCatching { session?.currentControllerInfo?.packageName }.getOrNull() else null

    private fun deliver(key: MediaKey, from: KeySource) {
        lastKey = key
        lastSource = from
        val learn = learning
        if (learn != null) learn(key) else onKey(key)
        onChange()
    }

    // --- the earbuds' microphone -------------------------------------------------------------

    /** Is a Bluetooth headset with a microphone connected? */
    fun headsetMicAvailable(): Boolean = bluetoothMic() != null

    /**
     * Listen through the earbuds' microphone (true) or the phone's (false). Earbuds switch to
     * call mode for this, so their sound gets thinner, and some send taps as call keys then.
     */
    fun useHeadsetMic(on: Boolean): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (!on) {
                audio.clearCommunicationDevice()
                return true
            }
            val device = bluetoothMic() ?: return false
            return audio.setCommunicationDevice(device)
        }
        @Suppress("DEPRECATION")
        if (on) audio.startBluetoothSco() else audio.stopBluetoothSco()
        @Suppress("DEPRECATION")
        audio.isBluetoothScoOn = on
        return true
    }

    private fun bluetoothMic(): AudioDeviceInfo? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            audio.availableCommunicationDevices.firstOrNull {
                it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO || it.type == AudioDeviceInfo.TYPE_BLE_HEADSET
            }
        } else {
            audio.getDevices(AudioManager.GET_DEVICES_INPUTS).firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
        }

    // --- helpers ---------------------------------------------------------------------------

    private fun keyEvent(intent: Intent): KeyEvent? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) intent.getParcelableExtra(Intent.EXTRA_KEY_EVENT, KeyEvent::class.java)
        else @Suppress("DEPRECATION") intent.getParcelableExtra(Intent.EXTRA_KEY_EVENT)

    private fun keyFor(code: Int): MediaKey? = when (code) {
        KeyEvent.KEYCODE_MEDIA_NEXT -> MediaKey.NEXT
        KeyEvent.KEYCODE_MEDIA_PREVIOUS -> MediaKey.PREVIOUS
        KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> MediaKey.FAST_FORWARD
        KeyEvent.KEYCODE_MEDIA_REWIND -> MediaKey.REWIND
        KeyEvent.KEYCODE_MEDIA_STOP -> MediaKey.STOP
        KeyEvent.KEYCODE_MEDIA_PLAY -> MediaKey.PLAY
        KeyEvent.KEYCODE_MEDIA_PAUSE -> MediaKey.PAUSE
        KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> MediaKey.PLAY_PAUSE
        KeyEvent.KEYCODE_HEADSETHOOK -> MediaKey.HEADSET_HOOK
        else -> null
    }

    /** One second of silence, looped; made in memory, nothing recorded. */
    private fun silentLoop(): AudioTrack {
        val rate = 8000
        val samples = ShortArray(rate)
        val track = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC)
            .setBufferSizeInBytes(samples.size * 2)
            .build()
        track.write(samples, 0, samples.size)
        track.setLoopPoints(0, samples.size, -1)
        return track
    }

    private fun loadBindings(): Map<MediaKey, Action> {
        val start = prefs.getString("earbud.start", null)?.let { runCatching { MediaKey.valueOf(it) }.getOrNull() }
        val confirm = prefs.getString("earbud.confirm", null)?.let { runCatching { MediaKey.valueOf(it) }.getOrNull() }
        return if (validMapping(start, confirm)) bindingsOf(start!!, confirm!!) else DEFAULT_BINDINGS
    }

    private fun saveBindings() {
        prefs.edit().putString("earbud.start", startKey()?.name).putString("earbud.confirm", confirmKey()?.name).apply()
    }
}

/**
 * Where a media key came from. Diagnostic for now: any app on the phone can send media keys
 * without a permission, so before the earbuds' triple tap may sign a receipt we need to know
 * whether real earbud taps can be told apart from keys another app sent. Never audio.
 */
data class KeySource(
    val sender: String?,      // the app that dispatched it to our session (Android 9+)
    val deviceId: Int,        // -1 (KeyCharacterMap.VIRTUAL_KEYBOARD) for keys made in software
    val deviceName: String?,  // shown on screen only, never logged (it can hold a person's name)
    val virtual: Boolean?,
    val external: Boolean?,
    val source: Int,
    val flags: Int,
) {
    /** For the settings screen. */
    fun summary(): String = listOfNotNull(
        sender?.let { "from $it" },
        "device $deviceId" + (deviceName?.let { " ($it)" } ?: ""),
        virtual?.let { if (it) "virtual" else "hardware" },
        external?.let { if (it) "external" else "built-in" },
        "source 0x${source.toString(16)}",
        "flags 0x${flags.toString(16)}",
    ).joinToString(" · ")

    /** For logcat: no device name. */
    fun logLine(keyCode: Int): String =
        "media key $keyCode sender=$sender device=$deviceId virtual=$virtual external=$external source=0x${source.toString(16)} flags=0x${flags.toString(16)}"

    companion object {
        fun of(event: KeyEvent, sender: String?): KeySource {
            val device = InputDevice.getDevice(event.deviceId)
            return KeySource(
                sender = sender,
                deviceId = event.deviceId,
                deviceName = device?.name,
                virtual = device?.isVirtual,
                external = if (device != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) device.isExternal else null,
                source = event.source,
                flags = event.flags,
            )
        }
    }
}

private const val TAG = "BirbalEarbud"
