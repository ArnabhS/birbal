package app.birbal.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.text
import org.json.JSONObject

/** Try a demo: sample conversations played aloud through the same pipeline, a typed line instead of speech, Reset demo data. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DemoPanel(vm: BirbalViewModel, onClose: () -> Unit) {
    val s = vm.strings
    val ui = vm.ui
    var typed by rememberSaveable { mutableStateOf("") }
    val hasAi = !vm.config?.optJSONObject("llm")?.text("provider").isNullOrEmpty()
    val send = {
        if (typed.isNotBlank()) {
            vm.sendTyped(typed.trim())
            onClose()
        }
        typed = ""
    }
    ModalBottomSheet(onDismissRequest = onClose, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = Birbal.card, shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(s.t(ui, "tryDemo").uppercase(), style = Birbal.poster(24), modifier = Modifier.weight(1f))
                QuietButton(s.t(ui, "close"), onClick = onClose)
            }
            Text(s.t(ui, "playDeal").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.padding(top = 16.dp))
            Text(s.t(ui, "playDealHint"), style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 4.dp))
            Column(Modifier.padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                vm.samples.chunked(2).forEach { pair ->
                    Row(Modifier.height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        pair.forEach { sample -> SampleTile(vm, sample, hasAi, Modifier.weight(1f)) { vm.playSample(sample); onClose() } }
                        if (pair.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            }
            if (vm.playing) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterHorizontally)) {
                    RingButton(if (vm.demoPaused) Icons.resume else Icons.pause, s.t(ui, if (vm.demoPaused) "resumeDemo" else "pauseDemo")) { vm.toggleDemoPause() }
                    RingButton(Icons.stop, s.t(ui, "stopDemo")) { vm.stopDemo() }
                }
            }
            Column(Modifier.padding(top = 16.dp).fillMaxWidth().drawBehind { drawLine(Birbal.rule, Offset(0f, 0f), Offset(size.width, 0f), 1f) }.padding(top = 16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(s.t(ui, "typeLine").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(typed, { typed = it.take(500) }, Modifier.weight(1f), enabled = !vm.callOn, singleLine = true,
                        placeholder = { Text(s.t("en", "typePlaceholder"), maxLines = 1) }, shape = RoundedCornerShape(12.dp),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send), keyboardActions = KeyboardActions(onSend = { send() }),
                        colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = Color.White, unfocusedContainerColor = Color.White,
                            unfocusedBorderColor = Birbal.rule, focusedBorderColor = Birbal.ink))
                    PrimaryButton(s.t(ui, "send"), enabled = typed.isNotBlank() && !vm.callOn) { send() }
                }
            }
            QuietButton(s.t(ui, "resetDemo"), Modifier.padding(top = 12.dp).fillMaxWidth(), enabled = !vm.callOn) { vm.resetDemo() }
        }
    }
}

/** One sample deal: the rust play mark, its title, its language, and why it is locked when it needs the AI. */
@Composable
private fun SampleTile(vm: BirbalViewModel, sample: JSONObject, hasAi: Boolean, modifier: Modifier, onPlay: () -> Unit) {
    val s = vm.strings
    val locked = sample.optBoolean("needs_ai") && !vm.aiKindsReady()
    Column(
        modifier.fillMaxWidth().fillMaxHeight().edge(18.dp).clip(RoundedCornerShape(18.dp)).background(Birbal.paper)
            .border(1.dp, Birbal.rule.copy(alpha = 0.6f), RoundedCornerShape(18.dp))
            .clickable(enabled = !locked && !vm.callOn, role = Role.Button, onClick = onPlay).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.size(36.dp).alpha(if (locked) 0.6f else 1f).background(Birbal.sindoor, CircleShape), contentAlignment = Alignment.Center) {
            Icon(Icons.playSolid, null, tint = Birbal.paper, modifier = Modifier.size(16.dp))
        }
        Text(sample.optString("title"), style = Birbal.strong.copy(fontSize = 14.sp, lineHeight = 19.sp), modifier = Modifier.alpha(if (locked) 0.6f else 1f))
        Spacer(Modifier.weight(1f))
        Text(s.language(sample.optString("lang")).label.uppercase(), style = Birbal.label.copy(fontSize = 10.sp, letterSpacing = 1.4.sp))
        if (locked) Text(s.t(vm.ui, if (hasAi) "kindsOff" else "needsAiKind").uppercase(), style = Birbal.label.copy(fontSize = 10.sp, letterSpacing = 0.6.sp, color = Birbal.sindoor))
    }
}

/** While a demo plays: a slim pill above the tabs with pause / play and stop. */
@Composable
fun DemoBar(vm: BirbalViewModel, modifier: Modifier = Modifier) {
    val s = vm.strings
    val ui = vm.ui
    val pauseLabel = s.t(ui, if (vm.demoPaused) "resumeDemo" else "pauseDemo")
    Row(modifier.shadow(12.dp, CircleShape).clip(CircleShape).background(Birbal.ink.copy(alpha = 0.95f)).height(44.dp).padding(start = 16.dp, end = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.size(8.dp).background(Birbal.haldi, CircleShape))
        Text(s.t(ui, "tabDemo").uppercase(), style = Birbal.label.copy(fontSize = 10.sp, color = Birbal.paper, letterSpacing = 1.2.sp), modifier = Modifier.padding(end = 4.dp))
        Box(Modifier.size(32.dp).clip(CircleShape).background(Birbal.haldi).clickable(role = Role.Button, onClickLabel = pauseLabel) { vm.toggleDemoPause() },
            contentAlignment = Alignment.Center) {
            Icon(if (vm.demoPaused) Icons.resume else Icons.pause, pauseLabel, tint = Birbal.ink, modifier = Modifier.size(16.dp))
        }
        Box(Modifier.size(32.dp).clip(CircleShape).border(1.dp, Birbal.paper.copy(alpha = 0.6f), CircleShape)
            .clickable(role = Role.Button, onClickLabel = s.t(ui, "stopDemo")) { vm.stopDemo() }, contentAlignment = Alignment.Center) {
            Icon(Icons.stop, s.t(ui, "stopDemo"), tint = Birbal.paper, modifier = Modifier.size(14.dp))
        }
    }
}
