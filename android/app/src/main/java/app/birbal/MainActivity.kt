package app.birbal

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.snapshotFlow
import androidx.core.content.ContextCompat
import app.birbal.ui.BirbalApp
import app.birbal.ui.BirbalTheme

class MainActivity : ComponentActivity() {
    private val vm: BirbalViewModel by viewModels()
    private var afterMic: (() -> Unit)? = null

    private val askMic = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val next = afterMic
        afterMic = null
        if (granted) {
            askNotificationsOnce()
            next?.invoke()
        } else vm.micDenied()
    }

    /** The listening notification (screen-off listening) needs this on Android 13+. Asked once, after
     *  the mic, at a press on listen; without it listening still works and the notification is hidden. */
    private fun askNotificationsOnce() {
        val prefs = getPreferences(MODE_PRIVATE)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && !prefs.getBoolean("askedNotifications", false) &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            prefs.edit().putBoolean("askedNotifications", true).apply()
            askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    /** The walk-through asks for the mic on its own, and needs the answer either way. */
    private var micAnswer: ((Boolean) -> Unit)? = null
    private val askMicOnly = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val answer = micAnswer
        micAnswer = null
        if (granted) askNotificationsOnce()
        answer?.invoke(granted)
    }

    private val askBluetooth = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private val askNotifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        // Listening starts only from the user's press (or their earbuds' double tap once they
        // turned earbud control on); the permission is asked at that moment, never before.
        vm.requestMic = { granted ->
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                askNotificationsOnce()
                granted()
            }
            else {
                afterMic = granted
                askMic.launch(Manifest.permission.RECORD_AUDIO)
            }
        }
        vm.requestMicPermission = { answer ->
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) answer(true)
            else {
                micAnswer = answer
                askMicOnly.launch(Manifest.permission.RECORD_AUDIO)
            }
        }
        // Debug builds: `adb shell am start -n app.birbal/.MainActivity --es server http://10.0.2.2:3100`
        if (BuildConfig.DEBUG) intent?.getStringExtra("server")?.let { vm.changeServer(it) }
        setContent {
            // The screen stays on while listening or with earbud control on: Android stops a
            // background app's microphone, so Birbal works while it is open.
            LaunchedEffect(Unit) {
                snapshotFlow { vm.listening || vm.earbudArmed }.collect { on ->
                    if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                    else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                }
            }
            // Seeing which Bluetooth headset is connected needs this permission on Android 12+.
            LaunchedEffect(Unit) {
                snapshotFlow { vm.earbudArmed }.collect { on ->
                    if (on && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                        ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
                        askBluetooth.launch(Manifest.permission.BLUETOOTH_CONNECT)
                    }
                }
            }
            BirbalTheme { BirbalApp(vm) }
        }
    }

    override fun onStop() {
        super.onStop()
        // With Scribe, listening carries on through ListeningService; Android's recognizer stops cleanly.
        if (!isChangingConfigurations) vm.onBackground()
    }
}
