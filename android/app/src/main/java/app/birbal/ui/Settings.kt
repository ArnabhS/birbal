package app.birbal.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.layout.width
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.text
import app.birbal.duration
import app.birbal.earbud.Action
import app.birbal.earbud.MediaKey

// Settings-only labels the web app has no string for. English for now; they are technical,
// like the web app's Details sheet. (Move them into i18n.js when they settle.)
private object Txt {
    const val server = "Server address"
    const val serverHint = "Emulator with docker compose up: http://10.0.2.2:3000. A phone on the same Wi-Fi: your laptop's address, e.g. http://192.168.1.5:3000 (debug builds only). Otherwise the live https link."
    const val connect = "Connect"
    const val connected = "Connected"
    const val notConnected = "Not connected"
    const val badAddress = "That doesn't look like an address"
    const val speechAndroid = "Android speech recognition (pick the language)"
    const val voicePhone = "Phone voice"
    const val earbudMic = "Listen through the earbuds' microphone"
    const val earbudMicNote = "Earbuds switch to call mode for this: their sound gets thinner, and some send taps as call keys. The phone's own microphone usually hears the other person better."
    const val earbudMicNone = "No Bluetooth headset with a microphone is connected."
    const val earbudNote = "Double tap: start or stop listening. Triple tap: confirm a receipt that is being read back. Works while Birbal is open; the screen stays on while listening. Birbal plays a silent sound so Android sends the earbuds' taps here; it records nothing."
    const val recordingLabel = "Recording"
    const val recordingValue = "On this phone only, when you switch it on"
    const val privacy = "Where speech goes: ElevenLabs Scribe (when the server has its key) or Android's speech recognition (usually Google's) turns what it hears into text. The server never gets audio. A deal recording stays on this phone until you save, share or delete it; the server keeps only its fingerprint. The text goes to the Birbal server above; with an AI key set there, it also goes to the AI."
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsSheet(vm: BirbalViewModel, onClose: () -> Unit) {
    val s = vm.strings
    val ui = vm.ui
    LaunchedEffect(Unit) { vm.refreshConfig() }
    ModalBottomSheet(onDismissRequest = onClose, containerColor = Birbal.card, shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(s.t(ui, "detailsTitle").uppercase(), style = Birbal.poster(26), modifier = Modifier.weight(1f))
                QuietButton(s.t(ui, "close"), onClick = onClose)
            }

            // --- the server ---
            var address by remember { mutableStateOf(vm.server.base) }
            var bad by remember { mutableStateOf(false) }
            Text(Txt.server.uppercase(), style = Birbal.label.copy(color = Birbal.ink))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(address, { address = it; bad = false }, Modifier.weight(1f), singleLine = true, shape = RoundedCornerShape(12.dp),
                    isError = bad, supportingText = { if (bad) Text(Txt.badAddress) })
                PrimaryButton(Txt.connect) { bad = !vm.changeServer(address); if (!bad) address = vm.server.base }
            }
            Text((if (vm.connected) Txt.connected else Txt.notConnected) + " · " + vm.server.base, style = Birbal.label.copy(color = if (vm.connected) Birbal.bank else Birbal.sindoor))
            Text(Txt.serverHint, style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
            HorizontalDivider(color = Birbal.rule)

            // --- how Birbal is running ---
            val config = vm.config
            val provider = config?.optJSONObject("llm")?.text("provider").orEmpty()
            val cloudVoice = config?.optJSONObject("voice")?.optBoolean("elevenlabs") == true && !vm.voiceFailed
            Detail(s.t(ui, "speechLabel"), if (vm.scribeOn) s.t(ui, "speechScribeShort") else Txt.speechAndroid)
            Detail(s.t(ui, "voiceLabel"), if (cloudVoice) s.t(ui, "voiceElevenShort") else Txt.voicePhone)
            Detail(s.t(ui, "aiLabel"), provider.ifEmpty { s.t(ui, "aiOffShort") }.replaceFirstChar { it.uppercase() })
            Detail(Txt.recordingLabel, Txt.recordingValue)
            Detail(s.t(ui, "searchLabel"), s.t(ui, if (config?.optJSONObject("search")?.optBoolean("enabled") == true) "searchOn" else "searchOff"))
            vm.latencyMs?.let { Detail(s.t(ui, "speedLabel"), duration(it)) }
            Text(s.t(ui, "keysHint"), style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
            HorizontalDivider(color = Birbal.rule)

            // --- earbuds ---
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(s.t(ui, "earbudTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
                    Text(s.t(ui, if (vm.earbudArmed) "earbudStateOn" else "earbudStateOff"), style = Birbal.text)
                }
                Switch(vm.earbudArmed, { vm.setEarbuds(it) }, colors = SwitchDefaults.colors(checkedTrackColor = Birbal.bank))
            }
            Text(Txt.earbudNote, style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
            Detail(s.t(ui, "earbudLastKey"), vm.earbudLastKey?.label() ?: s.t(ui, "earbudNoKey"))
            // Where that key came from: to tell real earbud taps from keys another app sent.
            vm.earbudLastSource?.let { Text(it, style = Birbal.label.copy(fontSize = 10.sp, letterSpacing = 0.sp)) }
            Detail(s.t(ui, "earbudMapping"), "${vm.earbudKeys.first?.label() ?: "—"} / ${vm.earbudKeys.second?.label() ?: "—"}")
            if (vm.earbudArmed) {
                var learnNote by remember { mutableStateOf<String?>(null) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    QuietButton(s.t(ui, "earbudLearnStart"), enabled = !vm.earbudLearning) {
                        learnNote = s.t(ui, "earbudLearnNowStart")
                        vm.learnEarbud(Action.TOGGLE) { ok, key -> learnNote = learnResult(vm, ok, key) }
                    }
                    QuietButton(s.t(ui, "earbudLearnConfirm"), enabled = !vm.earbudLearning) {
                        learnNote = s.t(ui, "earbudLearnNowConfirm")
                        vm.learnEarbud(Action.CONFIRM) { ok, key -> learnNote = learnResult(vm, ok, key) }
                    }
                }
                learnNote?.let { Text(it, style = Birbal.said.copy(fontSize = 17.sp)) }
                QuietButton(s.t(ui, "earbudReset")) { vm.resetEarbuds() }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(Txt.earbudMic, style = Birbal.text, modifier = Modifier.weight(1f))
                Switch(vm.earbudMic, { vm.useEarbudMic(it) }, enabled = vm.headsetMicAvailable() || vm.earbudMic,
                    colors = SwitchDefaults.colors(checkedTrackColor = Birbal.bank))
            }
            Text(if (vm.headsetMicAvailable() || vm.earbudMic) Txt.earbudMicNote else Txt.earbudMicNone, style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
            HorizontalDivider(color = Birbal.rule)
            Text(Txt.privacy, style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
        }
    }
}

private fun learnResult(vm: BirbalViewModel, ok: Boolean, key: MediaKey?): String {
    val s = vm.strings
    val ui = vm.ui
    return when {
        ok -> s.t(ui, "earbudLearned")
        key == null -> s.t(ui, "earbudTimeout")
        key in app.birbal.earbud.SINGLE_TAP_KEYS -> s.t(ui, "earbudSingle")
        key in app.birbal.earbud.BINDABLE_KEYS -> s.t(ui, "earbudSame")
        else -> s.t(ui, "earbudUnknownKey")
    }
}

private fun MediaKey.label() = name.lowercase().replace('_', ' ')

@Composable
private fun Detail(label: String, value: String) {
    Row(Modifier.fillMaxWidth().drawBehind { drawLine(Birbal.rule.copy(alpha = 0.7f), Offset(0f, size.height), Offset(size.width, size.height), 1f) }
        .padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label.uppercase(), style = Birbal.label, modifier = Modifier.width(120.dp))
        Text(value, style = Birbal.strong, modifier = Modifier.padding(start = 8.dp).weight(1f))
    }
}
