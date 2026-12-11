package app.birbal.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.StartOffset
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInParent
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.min
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.Line
import app.birbal.hasTerms
import app.birbal.recording.RecordingText
import app.birbal.slots
import app.birbal.termRows
import app.birbal.text
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

fun liveStarted(vm: BirbalViewModel) = hasTerms(vm.deal) || vm.lines.isNotEmpty() || vm.reply != null || vm.interim != null

fun avatarState(vm: BirbalViewModel) = when {
    vm.speaking -> AvatarState.SPEAKING
    vm.listening -> AvatarState.LISTENING
    vm.working -> AvatarState.WORKING
    else -> AvatarState.IDLE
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

/** The live coach: Birbal front and centre before the deal, then his stage, the deal sheet, the latest card and the conversation. */
@Composable
fun LiveScreen(vm: BirbalViewModel, env: CardEnv, onDemo: () -> Unit, onAllCards: () -> Unit) {
    if (!liveStarted(vm)) {
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val h = maxHeight
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = h).padding(horizontal = 20.dp).padding(bottom = 16.dp),
                verticalArrangement = Arrangement.SpaceBetween) {
                Column { Chips(vm); NoticeCard(vm); RecordingCard(vm) }
                Welcome(vm, orb = min(230.dp, h * 0.36f), onDemo = onDemo)
                HowItHelps(vm)
            }
        }
        return
    }
    val scroll = rememberScrollState()
    // A new card scrolls into view from its top, so its big figure shows first.
    var replyTop by remember { mutableStateOf(0f) }
    LaunchedEffect(vm.reply?.key) {
        if (vm.reply != null) {
            kotlinx.coroutines.delay(50) // let it lay out
            scroll.animateScrollTo((replyTop - 24f).toInt().coerceAtLeast(0))
        }
    }
    Column(Modifier.fillMaxSize().verticalScroll(scroll).padding(horizontal = 20.dp).padding(bottom = 20.dp)) {
        Chips(vm)
        NoticeCard(vm)
        RecordingCard(vm)
        Spacer(Modifier.height(8.dp))
        BirbalStage(vm)
        Box(Modifier.fillMaxWidth().padding(bottom = 20.dp)) {
            Column(Modifier.fillMaxWidth().padding(horizontal = 4.dp).padding(bottom = 12.dp)) {
                if (hasTerms(vm.deal)) DealSheet(vm, Modifier.offset(y = (-6).dp))
                vm.reply?.let { reply ->
                    Box(Modifier.padding(top = 16.dp).onGloballyPositioned { c -> replyTop = c.positionInParent().y }) { ReplyCard(reply, env, vm.latencyMs) }
                }
                if (vm.receiptButton && !vm.callOn) ReceiptPrompt(vm)
            }
            if (vm.cards.isNotEmpty()) ViewAllButton(vm, Modifier.align(Alignment.BottomEnd).offset(y = 8.dp), onAllCards)
        }
        Conversation(vm)
    }
}

// --- the chips under the header: earbud control and the deal recording ---------------------------

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Chips(vm: BirbalViewModel) {
    FlowRow(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        EarbudChip(vm)
        RecordChip(vm)
    }
}

@Composable
private fun Chip(dot: Color, text: String, tone: Color, fill: Color, border: Color, onClick: (() -> Unit)?, trailing: (@Composable () -> Unit)? = null) {
    Row(
        Modifier.edge(17.dp, Birbal.edge, 2.dp).clip(CircleShape).background(fill).border(1.dp, border, CircleShape)
            .then(if (onClick != null) Modifier.clickable(role = Role.Button, onClick = onClick) else Modifier)
            .defaultMinSize(minHeight = 34.dp).padding(start = 12.dp, end = if (trailing != null) 4.dp else 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(Modifier.size(8.dp).background(dot, CircleShape))
        Text(text, style = Birbal.strong.copy(fontSize = 11.sp, color = tone), maxLines = 1, overflow = TextOverflow.Ellipsis)
        trailing?.invoke()
    }
}

/** Earbud control: off, tap to turn on; on, green. Double tap starts listening; triple tap says yes on a read-back. */
@Composable
private fun EarbudChip(vm: BirbalViewModel) {
    val on = vm.earbudArmed
    Chip(dot = if (on) Birbal.bank else Birbal.ink.copy(alpha = 0.3f), text = vm.strings.t(vm.ui, if (on) "earbudOn" else "earbudOff"),
        tone = if (on) Birbal.ink else Birbal.inkSoft, fill = if (on) Color(0xFFE5EEE6) else Birbal.card,
        border = if (on) Birbal.bank.copy(alpha = 0.4f) else Birbal.rule, onClick = if (on) null else ({ vm.setEarbuds(true) }))
}

/** "Record this deal": off by default, only with Scribe; a red mark and the time while it records. */
@Composable
private fun RecordChip(vm: BirbalViewModel) {
    val ui = vm.ui
    val available = vm.scribeOn
    val live = vm.recordingLive
    val text = when {
        live -> "${RecordingText.t(ui, "recordingNow")} · ${"%d:%02d".format(vm.recordingSeconds / 60, vm.recordingSeconds % 60)}"
        !available -> RecordingText.t(ui, "needsScribe")
        else -> RecordingText.t(ui, "switch")
    }
    Box(Modifier.alpha(if (available || live) 1f else 0.7f)) {
        Chip(dot = if (live) Birbal.sindoor else if (vm.recordOn) Birbal.sindoor.copy(alpha = 0.6f) else Birbal.ink.copy(alpha = 0.3f), text = text,
            tone = if (live) Birbal.sindoor else Birbal.inkSoft, fill = Birbal.card, border = if (vm.recordOn || live) Birbal.sindoor.copy(alpha = 0.4f) else Birbal.rule,
            onClick = null) {
            Switch(
                checked = vm.recordOn || live, onCheckedChange = { vm.toggleRecord() }, enabled = available && !vm.callOn,
                colors = SwitchDefaults.colors(checkedTrackColor = Birbal.sindoor, uncheckedTrackColor = Birbal.paper, uncheckedBorderColor = Birbal.rule),
                modifier = Modifier.scale(0.7f).height(28.dp).semantics { contentDescription = RecordingText.t(ui, "switch") },
            )
        }
    }
}

/** A calm notice (the web's `Notice`): what happened and what to do next. Tap to dismiss. */
@Composable
private fun NoticeCard(vm: BirbalViewModel) {
    val note = vm.notice ?: return
    Row(Modifier.padding(top = 10.dp).fillMaxWidth().haldiCard().clickable { vm.dismissNotice() }.padding(horizontal = 16.dp, vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.info, null, tint = Birbal.ledger, modifier = Modifier.size(20.dp))
        Text(note, style = Birbal.text.copy(fontSize = 15.sp), modifier = Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite })
    }
}

// --- before the deal: Birbal is the button -------------------------------------------------------

@Composable
private fun Welcome(vm: BirbalViewModel, orb: Dp, onDemo: () -> Unit) {
    val s = vm.strings
    val ui = vm.ui
    Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        VoiceOrb(vm, orb)
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(s.t(ui, if (vm.listening) "stop" else "start").uppercase(), style = Birbal.poster(30).copy(textAlign = TextAlign.Center))
            Text(statusLine(vm), style = Birbal.said.copy(fontSize = 19.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center),
                modifier = Modifier.padding(top = 4.dp).semantics { liveRegion = LiveRegionMode.Polite })
            if (!vm.listening && !vm.working) {
                val bounce = rememberInfiniteTransition(label = "tap").animateFloat(0f, -3f, infiniteRepeatable(tween(500), RepeatMode.Reverse), label = "y")
                Row(Modifier.padding(top = 8.dp).background(Birbal.sindoor.copy(alpha = 0.1f), CircleShape).padding(horizontal = 12.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.arrowUp, null, tint = Birbal.sindoor, modifier = Modifier.size(13.dp).offset(y = bounce.value.dp))
                    Text(" " + s.t(ui, "tapBirbal").uppercase(), style = Birbal.label.copy(color = Birbal.sindoor, fontWeight = androidx.compose.ui.text.font.FontWeight.SemiBold, letterSpacing = 1.3.sp),
                        textAlign = TextAlign.Center)
                }
            }
        }
        QuietButton(s.t(ui, "demoFirst"), icon = Icons.circlePlay, onClick = onDemo)
    }
}

/** The voice button: Birbal himself in a rust ring; ripples spread while he listens or speaks. */
@Composable
fun VoiceOrb(vm: BirbalViewModel, size: Dp) {
    val s = vm.strings
    val state = avatarState(vm)
    val rings = state == AvatarState.LISTENING || state == AvatarState.SPEAKING
    val t = rememberInfiniteTransition(label = "orb")
    val r1 by t.animateFloat(0f, 1f, infiniteRepeatable(tween(1800, easing = LinearEasing)), label = "r1")
    val r2 by t.animateFloat(0f, 1f, infiniteRepeatable(tween(1800, easing = LinearEasing), initialStartOffset = StartOffset(700)), label = "r2")
    val ringColour = if (state == AvatarState.SPEAKING) Birbal.haldi else Birbal.sindoor.copy(alpha = 0.6f)
    val label = s.t(vm.ui, if (vm.listening) "stop" else "start")
    Box(Modifier.size(size), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            drawCircle(Birbal.sindoor, style = Stroke(1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 4.dp.toPx()))))
            drawCircle(Birbal.sindoor.copy(alpha = 0.12f), radius = this.size.minDimension * 0.4f)
            if (rings) listOf(r1, r2).forEach { p ->
                drawCircle(ringColour, radius = this.size.minDimension * 0.288f * (0.6f + 0.9f * p), alpha = 0.55f * (1 - p), style = Stroke(2.dp.toPx()))
            }
        }
        Box(
            Modifier.fillMaxSize(0.576f).shadow(16.dp, CircleShape, ambientColor = Birbal.sindoor, spotColor = Birbal.sindoor)
                .clip(CircleShape).background(androidx.compose.ui.graphics.Brush.verticalGradient(listOf(Birbal.haldi.copy(alpha = 0.5f), Birbal.card)))
                .border(4.dp, Birbal.sindoor, CircleShape)
                .clickable(enabled = !vm.callOn, role = Role.Button, onClickLabel = label) { vm.toggleListening() }
                .semantics { contentDescription = label },
        ) { BirbalAvatar(state, Modifier.fillMaxSize()) }
    }
}

/** "How Birbal helps": three steps and a phrase to try, folded away until asked for. */
@Composable
private fun HowItHelps(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    var open by rememberSaveable { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().pinned()) {
        Row(Modifier.fillMaxWidth().clickable(role = Role.Button) { open = !open }.heightIn(min = 48.dp).padding(horizontal = 16.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Text(s.t(ui, "howTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.weight(1f))
            Icon(Icons.chevronDown, null, tint = Birbal.inkSoft, modifier = Modifier.size(16.dp).rotate(if (open) 180f else 0f))
        }
        AnimatedVisibility(open) {
            Column(Modifier.fillMaxWidth().drawBehind { drawLine(Birbal.rule.copy(alpha = 0.7f), Offset(0f, 0f), Offset(size.width, 0f), 1f) }
                .padding(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("step1", "step2", "step3").forEachIndexed { i, key ->
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.size(24.dp).background(Birbal.ink, CircleShape), contentAlignment = Alignment.Center) {
                            Text("${i + 1}", style = Birbal.poster(12, Birbal.paper))
                        }
                        Text(s.t(ui, key), style = Birbal.text.copy(fontSize = 12.sp, lineHeight = 16.sp), modifier = Modifier.padding(top = 3.dp))
                    }
                }
                Column(Modifier.fillMaxWidth().background(Birbal.paper, RoundedCornerShape(10.dp)).padding(horizontal = 12.dp, vertical = 8.dp)) {
                    Text(s.t(ui, "tryLine").uppercase(), style = Birbal.label)
                    Text("“${s.t(ui, "tryExample")}”", style = Birbal.said.copy(fontSize = 15.sp))
                }
            }
        }
    }
}

// --- during the deal: Birbal's stage -------------------------------------------------------------

// A sound wave drawn as bars: tall in the middle, gold at the edges (the web's WAVE).
private val WAVE = List(30) { i -> (14 + 70 * abs(sin(i * 0.55) * cos(i * 0.17))).roundToInt() / 100f }

/** Birbal during the deal: a dark voice card with the sound wave and one big Start / Stop button. */
@Composable
fun BirbalStage(vm: BirbalViewModel) {
    val s = vm.strings
    val state = avatarState(vm)
    val label = if (vm.callOn) s.t(vm.ui, "callListening") else s.t(vm.ui, if (vm.listening) "stop" else "start")
    val live = vm.listening || vm.speaking
    val pulse by rememberInfiniteTransition(label = "stage").animateFloat(1f, 0.35f, infiniteRepeatable(tween(1000), RepeatMode.Reverse), label = "dot")
    val ripple by rememberInfiniteTransition(label = "mic").animateFloat(0f, 1f, infiniteRepeatable(tween(1800, easing = LinearEasing)), label = "ripple")
    Column(Modifier.fillMaxWidth().edge(22.dp, Birbal.edgeInk, 4.dp).background(Birbal.ink, RoundedCornerShape(22.dp)).padding(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(48.dp).clip(CircleShape).background(Birbal.haldi.copy(alpha = 0.4f)).border(2.dp, Birbal.paper.copy(alpha = 0.25f), CircleShape)) {
                BirbalAvatar(state, Modifier.fillMaxSize(), wave = false)
            }
            Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.size(8.dp).alpha(if (live) pulse else 1f).background(if (live) Birbal.sindoor else Birbal.paper.copy(alpha = 0.4f), CircleShape))
                Text(statusLine(vm).uppercase(), style = Birbal.label.copy(color = Birbal.haldi), maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            }
            Box(contentAlignment = Alignment.Center) {
                if (vm.listening) Box(Modifier.size(56.dp).scale(0.6f + 0.9f * ripple).alpha(0.55f * (1 - ripple)).background(Birbal.sindoor.copy(alpha = 0.4f), CircleShape))
                Box(
                    Modifier.size(56.dp).alpha(if (vm.callOn) 0.5f else 1f).shadow(12.dp, CircleShape, spotColor = Birbal.sindoor).clip(CircleShape).background(Birbal.sindoor)
                        .clickable(enabled = !vm.callOn, role = Role.Button, onClickLabel = label) { vm.toggleListening() }
                        .semantics { contentDescription = label },
                    contentAlignment = Alignment.Center,
                ) {
                    if (vm.listening) Box(Modifier.size(16.dp).background(Birbal.paper, RoundedCornerShape(3.dp)))
                    else Icon(Icons.mic, null, tint = Birbal.paper, modifier = Modifier.size(24.dp))
                }
            }
        }
        WaveRow(state, Modifier.padding(top = 12.dp).fillMaxWidth().height(56.dp))
    }
}

/** Thirty bars, each with its own rhythm: calm when idle, lively while anyone speaks. */
@Composable
private fun WaveRow(state: AvatarState, modifier: Modifier) {
    var now by remember { mutableLongStateOf(0L) }
    LaunchedEffect(Unit) { while (true) withFrameMillis { now = it } }
    val idle = state == AvatarState.IDLE
    Canvas(modifier) {
        val n = WAVE.size
        val bar = 4.dp.toPx()
        val gap = (size.width - n * bar) / (n - 1)
        WAVE.forEachIndexed { i, h ->
            val period = (if (idle) 2.4 else 0.8) + ((i * 37) % 50) / 100.0
            val phase = ((now / 1000.0) / period + ((i * 131) % 1000) / 1000.0) % 1.0
            // Idle: a slow breath between full and 62%. Active: down to 30%, up to 85%, down to 20%, back.
            val k = if (idle) 0.81 + 0.19 * cos(2 * PI * phase) else when {
                phase < 0.25 -> 1 - 0.7 * (phase / 0.25)
                phase < 0.6 -> 0.3 + 0.55 * ((phase - 0.25) / 0.35)
                phase < 0.8 -> 0.85 - 0.65 * ((phase - 0.6) / 0.2)
                else -> 0.2 + 0.8 * ((phase - 0.8) / 0.2)
            }
            val barH = size.height * h * k.toFloat()
            val colour = if (i < 5 || i > 24) Birbal.haldi else Color.White
            drawRoundRect(colour, Offset(i * (bar + gap), (size.height - barH) / 2), Size(bar, barH), CornerRadius(bar / 2),
                alpha = if (idle) 0.45f else 1f)
        }
    }
}

// --- the deal sheet: an entry that fills in as the deal is heard ---------------------------------

@Composable
fun DealSheet(vm: BirbalViewModel, modifier: Modifier = Modifier) {
    val s = vm.strings
    val ui = vm.ui
    Column(modifier.fillMaxWidth().pinned().padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 16.dp)) {
        Row(Modifier.fillMaxWidth().drawBehind { drawLine(Birbal.rule, Offset(0f, size.height), Offset(size.width, size.height), 1f) }.padding(bottom = 10.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(8.dp).background(Birbal.bank, CircleShape))
            Text(s.t(ui, "sheetTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.padding(start = 8.dp).weight(1f))
            Text(s.t(ui, "newDealShort"), style = Birbal.strong.copy(fontSize = 13.sp),
                modifier = Modifier.alpha(if (vm.callOn) 0.5f else 1f).clip(CircleShape).background(Birbal.card).border(1.dp, Birbal.ink.copy(alpha = 0.2f), CircleShape)
                    .clickable(enabled = !vm.callOn, role = Role.Button) { vm.newDeal() }.defaultMinSize(minHeight = 36.dp).padding(horizontal = 14.dp, vertical = 8.dp))
        }
        val rows = termRows(vm.deal)
        val isLoan = app.birbal.isLoanKind(vm.deal.text("kind").ifEmpty { null })
        if (!isLoan) Text(vm.deal.text("kind").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.padding(top = 12.dp))
        if (isLoan) {
            Row(Modifier.fillMaxWidth().padding(top = 12.dp).height(IntrinsicSize.Min)) {
                slots(vm.deal, s, ui).forEachIndexed { i, slot ->
                    Column(Modifier.weight(1f).fillMaxSize().drawBehind {
                        if (i > 0) drawLine(Birbal.rule, Offset(0f, 0f), Offset(0f, size.height), 1.dp.toPx(),
                            pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 3.dp.toPx())))
                    }.padding(start = if (i == 0) 0.dp else 12.dp, end = 8.dp, top = 4.dp, bottom = 4.dp)) {
                        Text(slot.label.uppercase(), style = Birbal.label)
                        if (slot.value != null) {
                            Text(slot.value, style = Birbal.poster(26), modifier = Modifier.padding(top = 4.dp))
                            slot.extra?.let { Text(it, style = Birbal.said.copy(fontSize = 17.sp, lineHeight = 20.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 4.dp)) }
                            if (slot.missing) QuestionDot(Modifier.padding(top = 4.dp))
                        } else {
                            Text(s.t(ui, "notHeard"), style = Birbal.said.copy(fontSize = 16.sp, lineHeight = 19.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                }
            }
        }
        if (rows.isNotEmpty()) {
            Column(Modifier.padding(top = 12.dp).then(if (isLoan) Modifier.drawBehind { drawLine(Birbal.rule, Offset(0f, -6.dp.toPx()), Offset(size.width, -6.dp.toPx()), 1f) } else Modifier),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                rows.chunked(2).forEach { pair ->
                    Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                        pair.forEach { row ->
                            Column(Modifier.weight(1f).drawBehind { drawLine(Birbal.rule.copy(alpha = 0.7f), Offset(0f, size.height), Offset(size.width, size.height), 1f) }.padding(bottom = 8.dp)) {
                                Text(row.label.uppercase() + if (row.unverified) " · ${s.t(ui, "unverified").uppercase()}" else "", style = Birbal.label)
                                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 2.dp)) {
                                    row.value?.let { Text(it, style = Birbal.poster(22)) }
                                    if (row.unclear) QuestionDot(Modifier.padding(start = 4.dp))
                                }
                            }
                        }
                        if (pair.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            }
        }
    }
}

@Composable
private fun QuestionDot(modifier: Modifier = Modifier) {
    Box(modifier.size(24.dp).background(Birbal.haldi, CircleShape), contentAlignment = Alignment.Center) {
        Text("?", style = Birbal.poster(14))
    }
}

/** "Deal pakki? Rasid banao.": the navy button that starts the read-back. */
@Composable
private fun ReceiptPrompt(vm: BirbalViewModel) {
    Row(Modifier.padding(top = 20.dp).fillMaxWidth().shadow(10.dp, RoundedCornerShape(16.dp)).clip(RoundedCornerShape(16.dp)).background(Birbal.ink)
        .clickable(role = Role.Button) { vm.makeReceipt() }.padding(horizontal = 20.dp, vertical = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(vm.strings.t(vm.ui, "receiptPrompt"), style = Birbal.said.copy(color = Birbal.paper, lineHeight = 25.sp), modifier = Modifier.weight(1f))
        Box(Modifier.size(32.dp).background(Birbal.haldi, CircleShape), contentAlignment = Alignment.Center) {
            Icon(Icons.plus, null, tint = Birbal.ink, modifier = Modifier.size(16.dp))
        }
    }
}

/** "Sab dekhein": every card from this deal on one page; floats at the panel's corner. */
@Composable
private fun ViewAllButton(vm: BirbalViewModel, modifier: Modifier, onClick: () -> Unit) {
    Row(modifier.padding(end = 8.dp).shadow(12.dp, CircleShape).clip(CircleShape).background(Birbal.ink).clickable(role = Role.Button, onClick = onClick)
        .heightIn(min = 44.dp).padding(start = 16.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Icon(Icons.grid, null, tint = Birbal.paper, modifier = Modifier.size(16.dp))
        Text(vm.strings.t(vm.ui, "viewAll"), style = Birbal.strong.copy(fontSize = 13.sp, color = Birbal.paper))
        Box(Modifier.defaultMinSize(minWidth = 28.dp).height(28.dp).background(Birbal.haldi, CircleShape).padding(horizontal = 6.dp), contentAlignment = Alignment.Center) {
            Text("${vm.cards.size}", style = Birbal.strong.copy(fontSize = 13.sp))
        }
    }
}

// --- the conversation: what was said, with Birbal's earlier whispers -----------------------------

@Composable
private fun Conversation(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    var all by rememberSaveable { mutableStateOf(false) }
    val lines = vm.lines.toList()
    if (lines.isEmpty() && vm.interim == null) return
    Row(Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(s.t(ui, "conversation").uppercase(), style = Birbal.label.copy(color = Birbal.ink), modifier = Modifier.weight(1f))
        if (lines.size > 4) Text(s.t(ui, if (all) "showLess" else "showAll"), style = Birbal.strong.copy(fontSize = 13.sp),
            modifier = Modifier.clickable(role = Role.Button) { all = !all }.padding(vertical = 4.dp))
    }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Birbal.card.copy(alpha = 0.8f))
        .border(1.dp, Birbal.rule.copy(alpha = 0.6f), RoundedCornerShape(18.dp)).padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        (if (all) lines else lines.takeLast(4)).forEach { TranscriptLine(it) }
        vm.interim?.let { TranscriptLine(Line(0, Line.Kind.SAID, it.text, it.highlights), interim = true) }
    }
}
