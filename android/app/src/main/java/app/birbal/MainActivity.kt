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
        if (granted) next?.invoke() else vm.micDenied()
    }

    private val askBluetooth = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        // Listening starts only from the user's press (or their earbuds' double tap once they
        // turned earbud control on); the permission is asked at that moment, never before.
        vm.requestMic = { granted ->
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) granted()
            else {
                afterMic = granted
                askMic.launch(Manifest.permission.RECORD_AUDIO)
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
        // In the background Android gives the app no microphone: stop cleanly rather than fail.
        if (!isChangingConfigurations) vm.stopListening()
    }
}
