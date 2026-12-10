package app.birbal.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.text

/** Try a demo: sample conversations played aloud through the same pipeline, and a typed line instead of speech. */
@Composable
fun DemoScreen(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    var typed by rememberSaveable { mutableStateOf("") }
    val hasAi = !vm.config?.optJSONObject("llm")?.text("provider").isNullOrEmpty()
    Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(s.t(ui, "playDeal").uppercase(), style = TextStyle(fontFamily = Birbal.poster, fontSize = 32.sp, color = Birbal.ink), modifier = Modifier.padding(top = 8.dp))
        Text(s.t(ui, "playDealHint"), style = Birbal.said.copy(fontSize = 18.sp, color = Birbal.inkSoft))
        if (vm.playing) PrimaryButton(s.t(ui, "stopDemo"), Modifier.fillMaxWidth()) { vm.stopDemo() }
        vm.samples.forEach { sample ->
            val needsAi = sample.optBoolean("needs_ai")
            val ready = !needsAi || vm.aiKindsReady()
            Row(
                Modifier.fillMaxWidth().pinned().clickable(enabled = ready && !vm.callOn) { vm.playSample(sample) }.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Icon(Icons.play, null, tint = if (ready) Birbal.sindoor else Birbal.inkSoft, modifier = Modifier.size(28.dp))
                Column(Modifier.weight(1f)) {
                    Text(sample.optString("title"), style = Birbal.text.copy(fontSize = 17.sp))
                    Text(s.language(sample.optString("lang")).label, style = Birbal.label)
                    if (!ready) Text(s.t(ui, if (hasAi) "kindsOff" else "needsAiKind"), style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
                }
            }
        }
        Text(s.t(ui, "typeLine").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.padding(top = 12.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(typed, { typed = it }, Modifier.weight(1f), enabled = !vm.callOn,
                placeholder = { Text(s.t(ui, "typePlaceholder")) }, shape = RoundedCornerShape(12.dp), singleLine = true)
            IconButton(onClick = {
                vm.sendTyped(typed)
                typed = ""
                vm.screen = app.birbal.Screen.LIVE
            }, enabled = typed.isNotBlank() && !vm.callOn) { Icon(Icons.send, s.t(ui, "send"), tint = Birbal.ink) }
        }
        QuietButton(s.t(ui, "resetDemo"), Modifier.padding(top = 12.dp)) { vm.resetDemo() }
    }
}
