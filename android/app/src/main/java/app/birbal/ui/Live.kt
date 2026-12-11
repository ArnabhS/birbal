package app.birbal.ui

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInParent
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.text
import app.birbal.Line
import app.birbal.hasTerms
import app.birbal.slots
import app.birbal.termRows

/** The live coach: the first-visit welcome, or the deal sheet, the latest card and the conversation. */
@Composable
fun LiveScreen(vm: BirbalViewModel, env: CardEnv, onReplyTop: (Float) -> Unit = {}) {
    val s = vm.strings
    val ui = vm.ui
    val started = hasTerms(vm.deal) || vm.lines.isNotEmpty() || vm.reply != null || vm.interim != null
    Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        RecordingCard(vm)
        if (!started) {
            Welcome(vm)
        } else {
            DealSheet(vm)
            vm.reply?.let { Box(Modifier.onGloballyPositioned { c -> onReplyTop(c.positionInParent().y) }) { ReplyCard(it, env, vm.latencyMs) } }
            if (vm.receiptButton && !vm.callOn) {
                Column(Modifier.fillMaxWidth().pinned().padding(16.dp)) {
                    Text(s.t(ui, "receiptPrompt"), style = Birbal.said.copy(fontSize = 18.sp))
                    PrimaryButton(s.t(ui, "makeReceipt"), Modifier.padding(top = 10.dp).fillMaxWidth()) { vm.makeReceipt() }
                }
            }
            Conversation(vm)
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun Welcome(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    Column(Modifier.fillMaxWidth().padding(top = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text("akbar had birbal.", style = Birbal.said.copy(color = Birbal.inkSoft))
        Wordmark(56)
        Text("now you have one in your ear.", style = Birbal.said.copy(color = Birbal.inkSoft))
        Spacer(Modifier.height(24.dp))
        VoiceOrb(vm, big = true)
        Text(statusLine(vm), style = Birbal.said.copy(fontSize = 22.sp), modifier = Modifier.padding(top = 16.dp))
        Spacer(Modifier.height(16.dp))
        PrimaryButton(s.t(ui, if (vm.listening) "stop" else "start"), Modifier.fillMaxWidth(), enabled = !vm.callOn) { vm.toggleListening() }
        s.en(ui, "start").takeIf { it.isNotEmpty() && !vm.listening }?.let { Text(it, style = Birbal.label, modifier = Modifier.padding(top = 4.dp)) }
        QuietButton(s.t(ui, "demoFirst"), Modifier.padding(top = 10.dp).fillMaxWidth()) { vm.screen = app.birbal.Screen.DEMO }
        Column(Modifier.padding(top = 20.dp).fillMaxWidth().pinned().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(s.t(ui, "howTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
            listOf("step1", "step2", "step3").forEachIndexed { i, key ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(28.dp).background(Birbal.ink, CircleShape), contentAlignment = Alignment.Center) {
                        Text("${i + 1}", style = Birbal.text.copy(color = Birbal.paper, fontSize = 13.sp, fontWeight = FontWeight.SemiBold))
                    }
                    Text(s.t(ui, key), style = Birbal.text.copy(fontSize = 15.sp))
                }
            }
            Column(Modifier.fillMaxWidth().background(Birbal.paper, RoundedCornerShape(12.dp)).padding(14.dp)) {
                Text(s.t(ui, "tryLine").uppercase(), style = Birbal.label)
                Text("“${s.t(ui, "tryExample")}”", style = Birbal.said.copy(fontSize = 22.sp))
            }
        }
    }
}

fun statusLine(vm: BirbalViewModel): String {
    val s = vm.strings
    val ui = vm.ui
    return when {
        vm.callOn -> s.t(ui, "callListening")
        vm.speaking -> s.t(ui, "speakingNow")
        vm.working -> s.t(ui, "thinking")
        vm.listening -> s.t(ui, "hearing")
        else -> s.t(ui, "idleHint")
    }
}

/** The big round button: Birbal's five bars, moving while anyone speaks. */
@Composable
fun VoiceOrb(vm: BirbalViewModel, big: Boolean) {
    val s = vm.strings
    val active = vm.listening || vm.speaking
    val pulse = rememberInfiniteTransition(label = "orb")
    val beat by pulse.animateFloat(1f, if (active) 1.06f else 1f, infiniteRepeatable(tween(900), RepeatMode.Reverse), label = "beat")
    val sizeDp = if (big) 150.dp else 56.dp
    Box(
        Modifier.size(sizeDp).scale(beat).clip(CircleShape)
            .background(if (vm.listening) Birbal.sindoor else Birbal.haldi.copy(alpha = 0.5f))
            .border(if (big) 5.dp else 2.dp, Birbal.card, CircleShape)
            .clickable(enabled = !vm.callOn) { vm.toggleListening() }
            .semantics { contentDescription = s.t(vm.ui, if (vm.listening) "stop" else "start") },
        contentAlignment = Alignment.Center,
    ) {
        Bars(vm, if (big) 60.dp else 26.dp, if (vm.listening) Birbal.paper else Birbal.ink)
    }
}

private val BAR_SHAPE = listOf(1f, 0.46f, 0.72f, 0.46f, 1f)

@Composable
private fun Bars(vm: BirbalViewModel, height: androidx.compose.ui.unit.Dp, colour: androidx.compose.ui.graphics.Color) {
    val wave = rememberInfiniteTransition(label = "bars")
    val phase by wave.animateFloat(0f, 1f, infiniteRepeatable(tween(800), RepeatMode.Reverse), label = "phase")
    val moving = vm.listening || vm.speaking
    Row(Modifier.height(height), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(height / 12)) {
        BAR_SHAPE.forEachIndexed { i, h ->
            val live = when {
                vm.speaking -> 0.55f + 0.45f * (if (i % 2 == 0) phase else 1 - phase)
                vm.listening -> 0.35f + 0.65f * vm.level.coerceIn(0f, 1f) * (if (i % 2 == 0) 1f else 0.7f)
                else -> 1f
            }
            Box(Modifier.width(height / 8).fillMaxHeight(if (moving) (h * live).coerceIn(0.2f, 1f) else h).background(colour, CircleShape))
        }
    }
}

/** The deal sheet: Amount / Interest / Time, filled in as the terms are heard. */
@Composable
private fun DealSheet(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    Column(Modifier.fillMaxWidth().pinned().padding(16.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
            Text(s.t(ui, "sheetTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
            TextButton(onClick = { vm.newDeal() }, enabled = !vm.callOn) { Text(s.t(ui, "newDealShort"), style = Birbal.text.copy(fontSize = 14.sp, fontWeight = FontWeight.SemiBold)) }
        }
        val rows = termRows(vm.deal)
        val isLoan = app.birbal.isLoanKind(vm.deal.text("kind").ifEmpty { null })
        if (isLoan) {
            Row(Modifier.fillMaxWidth().padding(top = 8.dp)) {
                slots(vm.deal, s, ui).forEachIndexed { i, slot ->
                    Column(Modifier.weight(1f).padding(start = if (i == 0) 0.dp else 10.dp)) {
                        Text(slot.label.uppercase(), style = Birbal.label)
                        if (slot.value != null) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(slot.value, style = TextStyle(fontFamily = Birbal.poster, fontSize = 24.sp, color = Birbal.ink))
                                if (slot.missing) QuestionDot()
                            }
                            slot.extra?.let { Text(it, style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft)) }
                        } else {
                            Text(s.t(ui, "notHeard"), style = Birbal.said.copy(fontSize = 15.sp, color = Birbal.inkSoft))
                        }
                    }
                }
            }
        }
        if (rows.isNotEmpty()) {
            Column(Modifier.padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                rows.forEach { row ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text(row.label.uppercase() + if (row.unverified) " · ${s.t(ui, "unverified")}" else "", style = Birbal.label, modifier = Modifier.weight(1f))
                        row.value?.let { Text(it, style = TextStyle(fontFamily = Birbal.poster, fontSize = 20.sp, color = Birbal.ink)) }
                        if (row.unclear) QuestionDot()
                    }
                }
            }
        }
    }
}

@Composable
private fun QuestionDot() {
    Box(Modifier.padding(start = 4.dp).size(22.dp).background(Birbal.haldi, CircleShape), contentAlignment = Alignment.Center) {
        Text("?", style = TextStyle(fontFamily = Birbal.poster, fontSize = 13.sp, color = Birbal.ink))
    }
}

/** What was said and what Birbal said, newest last; three shown until "Show all". */
@Composable
private fun Conversation(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    var all by remember { mutableStateOf(false) }
    val lines = vm.lines.toList()
    if (lines.isEmpty() && vm.interim == null) return
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text(s.t(ui, "conversation").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
            if (lines.size > 3) TextButton(onClick = { all = !all }) { Text(s.t(ui, if (all) "showLess" else "showAll"), style = Birbal.text.copy(fontSize = 14.sp)) }
        }
        (if (all) lines else lines.takeLast(3)).forEach { TranscriptLine(it) }
        vm.interim?.let { TranscriptLine(Line(0, Line.Kind.SAID, it.text, it.highlights), interim = true) }
    }
}

/** The dock above the tabs: Birbal's state, the level, and the listen button at the thumb. */
@Composable
fun ListenDock(vm: BirbalViewModel) {
    val s = vm.strings
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp).clip(RoundedCornerShape(22.dp)).background(Birbal.ink).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(Modifier.size(10.dp).background(if (vm.listening || vm.speaking) Birbal.sindoor else Birbal.paper.copy(alpha = 0.4f), CircleShape))
        Text(statusLine(vm).uppercase(), style = Birbal.label.copy(color = Birbal.haldi), modifier = Modifier.weight(1f), maxLines = 1)
        Box(
            Modifier.size(56.dp).clip(CircleShape).background(Birbal.sindoor).clickable(enabled = !vm.callOn) { vm.toggleListening() }
                .semantics { contentDescription = s.t(vm.ui, if (vm.listening) "stop" else "start") },
            contentAlignment = Alignment.Center,
        ) {
            Icon(if (vm.listening) Icons.stop else Icons.mic, null, tint = Birbal.paper, modifier = Modifier.size(26.dp))
        }
    }
}
