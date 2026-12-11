package app.birbal.ui

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** The walk-through's steps; "blocked" (how to allow the mic) only after a refusal. */
fun onboardingSteps(micDenied: Boolean): List<String> =
    listOf("welcome", "language", "how", "honest", "mic") + (if (micDenied) listOf("blocked") else emptyList()) + listOf("earbuds", "ready")

fun stepAt(steps: List<String>, i: Int): String = steps[i.coerceIn(0, steps.size - 1)]

private val PICKABLE = listOf("auto", "hi-Latn", "hi", "bn", "en")
private val LANG_NOTE = mapOf(
    "auto" to Triple("Auto", "Har baat ki bhasha khud pehchaanega", "Detects each phrase's language"),
    "hi-Latn" to Triple("Hinglish", "Hindi in English letters", null),
    "hi" to Triple("हिंदी", "Hindi", null),
    "bn" to Triple("বাংলা", "Bengali", null),
    "en" to Triple("English", "English", null),
)

// What goes where, said plainly for the Android app (CLAUDE.md: speech, recording, storage, advice).
private val HONEST = listOf(
    Triple("Server par awaaz kabhi save nahi hoti", "Sirf text banane ke liye speech service ko jaati hai.",
        "Our server never saves audio. Speech goes to the speech service only to become text."),
    Triple("Recording sirf aapki marzi se", "Switch on karenge tabhi, aur woh isi phone par rehti hai.",
        "A deal is recorded only if you switch it on, and the recording stays on this phone."),
    Triple("Sirf aap dabayenge tab sunega", "Mic aapke dabane ya earbuds ke double-tap par hi khulta hai.",
        "It listens only when you press the button or double-tap your earbuds."),
    Triple("Hisaab code karta hai, AI nahi", "Har number calculator se aata hai.",
        "Every number comes from the calculator, with its formula."),
    Triple("Deals hamare server par", "Is phone ki app se juda hua.",
        "Deals are stored on our server, tied to this app on this phone."),
    Triple("Faisla aapka", "Asli kharcha aur poochne wale sawaal. Salah sirf poochne par.",
        "Facts and questions to ask; a short suggestion only if you ask, and the decision is yours."),
)

/**
 * First-run walk-through: short, skippable, ends on the live screen. It only explains and asks for
 * what the person chooses to give; nothing is heard until they press Start. Hinglish first, English under.
 */
@Composable
fun Onboarding(
    lang: String,
    onLang: (String) -> Unit,
    askMic: ((Boolean) -> Unit) -> Unit,
    onArmEarbuds: () -> Unit,
    onDemo: () -> Unit,
    onDone: () -> Unit,
) {
    var i by rememberSaveable { mutableIntStateOf(0) }
    var mic by rememberSaveable { mutableStateOf("idle") } // idle | asking | denied | granted
    var pickedEarbuds by rememberSaveable { mutableStateOf(false) }
    val steps = onboardingSteps(mic == "denied")
    val step = stepAt(steps, i)
    val at = steps.indexOf(step)
    val next = { i = (i + 1).coerceAtMost(steps.size - 1) }
    val afterMic = { i = steps.indexOf("mic") + 1 }
    val context = LocalContext.current
    val ask = {
        mic = "asking"
        askMic { granted ->
            mic = if (granted) "granted" else "denied"
            i = onboardingSteps(!granted).indexOf("mic") + 1
        }
    }

    Column(Modifier.fillMaxSize().appBackground().statusBarsPadding().navigationBarsPadding().padding(horizontal = 20.dp).padding(top = 16.dp, bottom = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            if (step == "welcome") {
                Box(Modifier.weight(1f)) { Wordmark(22) }
            } else {
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    steps.forEachIndexed { n, _ ->
                        Box(Modifier.weight(1f).height(3.dp).clip(CircleShape)
                            .background(if (n < at) Birbal.ink else if (n == at) Birbal.sindoor else Birbal.rule))
                    }
                }
            }
            if (step != "ready") {
                Text("SKIP", style = Birbal.label.copy(textDecoration = TextDecoration.Underline),
                    modifier = Modifier.clickable(role = Role.Button, onClick = onDone).padding(vertical = 8.dp))
            }
        }

        Column(Modifier.weight(1f).fillMaxWidth().padding(top = 16.dp).verticalScroll(rememberScrollState())) {
            when (step) {
                "welcome" -> Welcome()
                "language" -> Language(lang, onLang)
                "how" -> How()
                "honest" -> Honest()
                "mic" -> MicAsk()
                "blocked" -> Blocked(onDemo = { onDemo(); onDone() })
                "earbuds" -> EarbudsStep()
                else -> Ready(pickedEarbuds)
            }
        }

        Column(Modifier.fillMaxWidth().padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally) {
            when (step) {
                "welcome" -> {
                    PrimaryButton("Get started", Modifier.fillMaxWidth(), small = "Takes about a minute") { next() }
                    QuietButton("Hear a demo first", Modifier.fillMaxWidth(), small = "No microphone needed") { onDemo(); onDone() }
                }
                "mic" -> {
                    PrimaryButton(if (mic == "asking") "…" else "Mic chalu karein", Modifier.fillMaxWidth(), small = "Allow microphone",
                        colour = Birbal.sindoor, enabled = mic != "asking") { ask() }
                    SkipLink("Abhi nahi, pehle demo · Not now") { afterMic() }
                }
                "blocked" -> {
                    PrimaryButton("Settings kholiye", Modifier.fillMaxWidth(), small = "Open Birbal's settings") {
                        runCatching {
                            context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))
                        }
                    }
                    QuietButton("Dobara koshish karein", Modifier.fillMaxWidth(), small = "Try again") { ask() }
                }
                "earbuds" -> {
                    PrimaryButton("Earbud control chalu karein", Modifier.fillMaxWidth(), small = "Turn on earbud control") {
                        onArmEarbuds(); pickedEarbuds = true; next()
                    }
                    SkipLink("Abhi nahi, screen use karunga · Not now") { next() }
                }
                "ready" -> PrimaryButton("Pehli deal shuru karein", Modifier.fillMaxWidth(), small = "You're ready · Start your first deal",
                    colour = Birbal.bank, onClick = onDone)
            }
            if (step != "welcome") {
                val footless = step in setOf("language", "how", "honest")
                Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StepButton("Previous", Icons.chevronLeft, before = true, filled = false, enabled = true, modifier = Modifier.weight(1f)) {
                        i = (i - 1).coerceAtLeast(0)
                    }
                    StepButton("Next", Icons.chevronRight, before = false, filled = footless, enabled = step != "ready", modifier = Modifier.weight(1f)) { next() }
                }
            }
        }
    }
}

@Composable
private fun SkipLink(text: String, onClick: () -> Unit) {
    Text(text, style = Birbal.text.copy(fontSize = 12.sp, color = Birbal.inkSoft, textDecoration = TextDecoration.Underline),
        modifier = Modifier.clickable(role = Role.Button, onClick = onClick).padding(vertical = 6.dp))
}

@Composable
private fun StepButton(text: String, icon: androidx.compose.ui.graphics.vector.ImageVector, before: Boolean, filled: Boolean, enabled: Boolean,
                       modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(28.dp)
    Row(
        modifier.then(if (filled) Modifier.edge(28.dp, Birbal.edgeInk, 4.dp) else Modifier)
            .clip(shape).background(if (filled) Birbal.ink else Birbal.card)
            .border(1.dp, if (filled) Birbal.ink else Birbal.rule, shape)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .padding(vertical = if (filled) 12.dp else 9.dp),
        horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically,
    ) {
        val tint = (if (filled) Birbal.paper else Birbal.ink).copy(alpha = if (enabled) 1f else 0.4f)
        if (before) Icon(icon, null, tint = tint, modifier = Modifier.size(16.dp))
        Text(text, style = Birbal.strong.copy(fontSize = 13.sp, color = tint), modifier = Modifier.padding(horizontal = 4.dp))
        if (!before) Icon(icon, null, tint = tint, modifier = Modifier.size(16.dp))
    }
}

@Composable
private fun Title(text: String, en: String) {
    Text(text.uppercase(), style = Birbal.poster(30))
    Text(en, style = Birbal.strong.copy(fontSize = 12.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 6.dp))
}

@Composable
private fun Sub(text: String, en: String) {
    Text(text, style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 8.dp))
    Text(en, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
}

@Composable
private fun SmallCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().pinned(16.dp).padding(horizontal = 14.dp, vertical = 12.dp), content = content)
}

/** Birbal in his rust ring, with a dashed halo: the welcome, the empty live screen. */
@Composable
fun AvatarRing(state: AvatarState, size: androidx.compose.ui.unit.Dp, wave: Boolean = true) {
    Box(Modifier.size(size), contentAlignment = Alignment.Center) {
        androidx.compose.foundation.Canvas(Modifier.fillMaxSize()) {
            drawCircle(Birbal.sindoor, style = Stroke(1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 4.dp.toPx()))))
        }
        Box(Modifier.fillMaxSize(0.82f).background(Birbal.sindoor.copy(alpha = 0.12f), CircleShape), contentAlignment = Alignment.Center) {
            Box(Modifier.fillMaxSize(0.78f).shadow(14.dp, CircleShape, ambientColor = Birbal.sindoor, spotColor = Birbal.sindoor)
                .clip(CircleShape).background(Brush.verticalGradient(listOf(Birbal.haldi.copy(alpha = 0.5f), Birbal.card)))
                .border(4.dp, Birbal.sindoor, CircleShape)) {
                BirbalAvatar(state, Modifier.fillMaxSize(), wave)
            }
        }
    }
}

@Composable
private fun Welcome() {
    Column(Modifier.fillMaxWidth().padding(top = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(contentAlignment = Alignment.Center) {
            AvatarRing(AvatarState.IDLE, 190.dp)
            Column(Modifier.align(Alignment.TopStart).offset(x = (-12).dp, y = 12.dp).widthIn(max = 130.dp).rotate(-3f)
                .pinned(8.dp).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Text("THEY SAY", style = Birbal.label.copy(fontSize = 8.sp))
                Text("“3 rupees per hundred”", style = Birbal.said.copy(fontSize = 12.sp, lineHeight = 14.sp))
            }
            Column(Modifier.align(Alignment.BottomEnd).offset(x = 16.dp, y = (-16).dp).widthIn(max = 120.dp).rotate(2f)
                .edge(8.dp, Birbal.edgeInk).background(Birbal.ink, RoundedCornerShape(8.dp)).padding(horizontal = 8.dp, vertical = 4.dp)) {
                Text("BIRBAL, IN YOUR EAR", style = Birbal.label.copy(fontSize = 8.sp, color = Birbal.haldi))
                Text("“That’s 36% a year.”", style = Birbal.said.copy(fontSize = 12.sp, lineHeight = 14.sp, color = Birbal.paper))
            }
        }
        Text("akbar had birbal.", style = Birbal.said.copy(fontSize = 14.sp, color = Birbal.sindoor), modifier = Modifier.padding(top = 24.dp))
        Text("NOW YOU HAVE ONE IN YOUR EAR.", style = Birbal.poster(36).copy(textAlign = TextAlign.Center), modifier = Modifier.padding(top = 4.dp))
        Text("While a loan is being discussed, Birbal listens and quietly tells you the real cost.",
            style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center),
            modifier = Modifier.padding(top = 12.dp).widthIn(max = 290.dp))
    }
}

@Composable
private fun Language(lang: String, onLang: (String) -> Unit) {
    Title("Aap kis bhasha mein baat karte hain?", "Which language do you speak?")
    Sub("Birbal wahi bhasha sunega aur usi mein bolega.", "Birbal listens in that language and answers in it.")
    Column(Modifier.padding(top = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        PICKABLE.forEach { code ->
            val on = lang == code
            val (name, hint, hintEn) = LANG_NOTE.getValue(code)
            val shape = RoundedCornerShape(14.dp)
            Row(
                Modifier.fillMaxWidth().then(if (on) Modifier.edge(14.dp) else Modifier).clip(shape)
                    .background(if (on) Color(0xFFF1DDB0) else Birbal.card)
                    .border(1.dp, if (on) Birbal.ink else Birbal.rule.copy(alpha = 0.7f), shape)
                    .clickable(role = Role.RadioButton) { onLang(code) }.padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(name, style = Birbal.strong)
                    Text(hint + (hintEn?.let { " · $it" } ?: ""), style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft),
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Box(Modifier.size(20.dp).clip(CircleShape).then(if (on) Modifier.background(Birbal.ink) else Modifier.border(1.dp, Birbal.rule, CircleShape)),
                    contentAlignment = Alignment.Center) {
                    if (on) Icon(Icons.check, null, tint = Birbal.paper, modifier = Modifier.size(12.dp))
                }
            }
        }
    }
    Text("Aur bhashayein AI key ke saath: Tamil, Telugu, Marathi…", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 12.dp))
    Text("More languages with an AI key.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
}

@Composable
private fun How() {
    Title("Birbal kaise madad karta hai", "How Birbal helps")
    Sub("Ek asli deal, 3 pal mein.", "One real deal, in three moments.")
    Column(Modifier.padding(top = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SmallCard {
            Text("WOH BOLTA HAI · THEY SAY", style = Birbal.label)
            Text(buildAnnotatedString {
                append("“Bees hazaar le lo, ")
                withStyle(SpanStyle(background = Birbal.haldi)) { append(" teen rupaye sainkda ") }
                append(".”")
            }, style = Birbal.said.copy(fontSize = 17.sp), modifier = Modifier.padding(top = 4.dp))
            Text("Take twenty thousand, three rupees per hundred.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
        }
        Column(Modifier.fillMaxWidth().edge(16.dp, Birbal.edgeInk, 4.dp).background(Birbal.ink, RoundedCornerShape(16.dp)).padding(horizontal = 14.dp, vertical = 12.dp)) {
            Text("BIRBAL, IN YOUR EAR ONLY", style = Birbal.label.copy(color = Birbal.haldi))
            Row(verticalAlignment = Alignment.Bottom, modifier = Modifier.padding(top = 4.dp)) {
                Text("36%", style = Birbal.poster(40, Color(0xFFF1A9A1)))
                Text("  saal ka · ₹7,200 byaaj", style = Birbal.said.copy(fontSize = 15.sp, color = Birbal.paper.copy(alpha = 0.8f)), modifier = Modifier.padding(bottom = 6.dp))
            }
            Text("That is 36% a year, ₹7,200 interest.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.paper.copy(alpha = 0.7f)))
        }
        SmallCard {
            Text("AAP YE KEH SAKTE HAIN · YOU CAN ASK", style = Birbal.label)
            Text("BOLO: 2 RUPAYE SAINKDA", style = Birbal.poster(20), modifier = Modifier.padding(top = 4.dp).background(Birbal.haldi).padding(horizontal = 8.dp))
        }
    }
}

@Composable
private fun Honest() {
    Title("Seedhi baat: kya kahan jaata hai", "Plain facts: what goes where")
    Sub("Bharosa chupaane se nahi, batane se banta hai.", "Trust comes from telling, not hiding.")
    Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        HONEST.forEach { (head, text, gloss) ->
            Row(Modifier.fillMaxWidth().pinned(14.dp).padding(horizontal = 12.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.padding(top = 2.dp).size(20.dp).background(Birbal.bank, CircleShape), contentAlignment = Alignment.Center) {
                    Icon(Icons.check, null, tint = Birbal.paper, modifier = Modifier.size(12.dp))
                }
                Column {
                    Text(head, style = Birbal.strong.copy(fontSize = 13.sp))
                    Text(text, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft, lineHeight = 15.sp))
                    Text(gloss, style = Birbal.said.copy(fontFamily = Birbal.body, fontSize = 10.sp, lineHeight = 13.sp, color = Birbal.inkSoft.copy(alpha = 0.8f)))
                }
            }
        }
    }
}

@Composable
private fun MicAsk() {
    Column(Modifier.fillMaxWidth().padding(top = 40.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(150.dp).background(Birbal.sindoor.copy(alpha = 0.12f), CircleShape), contentAlignment = Alignment.Center) {
            Box(Modifier.size(96.dp).shadow(16.dp, CircleShape, spotColor = Birbal.sindoor).background(Birbal.sindoor, CircleShape), contentAlignment = Alignment.Center) {
                Icon(Icons.mic, null, tint = Birbal.paper, modifier = Modifier.size(40.dp))
            }
        }
        Text("BIRBAL KO SUNNE DIJIYE", style = Birbal.poster(30).copy(textAlign = TextAlign.Center), modifier = Modifier.padding(top = 24.dp))
        Text("Let Birbal listen", style = Birbal.strong.copy(fontSize = 12.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 6.dp))
        Text("Agla popup aayega. Usme “Allow” dabaiye.", style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center), modifier = Modifier.padding(top = 8.dp))
        Text("A popup will appear. Tap “Allow”.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
        Row(Modifier.padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.arrowUp, null, tint = Birbal.sindoor, modifier = Modifier.size(14.dp))
            Text(" Mic tabhi khulega jab aap button dabayenge.", style = Birbal.text.copy(fontSize = 12.sp, color = Birbal.inkSoft))
        }
        Text("The mic opens only when you press the button.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
    }
}

@Composable
private fun Blocked(onDemo: () -> Unit) {
    Box(Modifier.size(56.dp).background(Birbal.haldi.copy(alpha = 0.2f), CircleShape).border(1.5.dp, Birbal.haldi, CircleShape), contentAlignment = Alignment.Center) {
        Icon(Icons.micOff, null, tint = Birbal.ink, modifier = Modifier.size(26.dp))
    }
    Text("MIC BAND HAI", style = Birbal.poster(32), modifier = Modifier.padding(top = 16.dp))
    Sub("Koi baat nahi. 3 kadam mein chalu ho jayega.", "The mic is off. No problem, it takes 3 steps.")
    Column(Modifier.padding(top = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        listOf(
            "Neeche “Settings kholiye” dabaiye" to "Tap “Open Birbal's settings” below",
            "Permissions mein Microphone chuniye" to "Open Permissions, then Microphone",
            "“Allow only while using the app” chuniye, phir wapas aaiye" to "Pick “Allow only while using the app”, then come back",
        ).forEachIndexed { n, (a, b) ->
            Row(Modifier.fillMaxWidth().pinned(14.dp).padding(horizontal = 12.dp, vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(20.dp).background(Birbal.ink, CircleShape), contentAlignment = Alignment.Center) {
                    Text("${n + 1}", style = Birbal.poster(11, Birbal.paper))
                }
                Column {
                    Text(a, style = Birbal.strong.copy(fontSize = 13.sp))
                    Text(b, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
                }
            }
        }
        Row(Modifier.fillMaxWidth().pinned(14.dp).clickable(role = Role.Button, onClick = onDemo).padding(horizontal = 12.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(32.dp).background(Birbal.sindoor, CircleShape), contentAlignment = Alignment.Center) {
                Icon(Icons.playSolid, null, tint = Birbal.paper, modifier = Modifier.size(14.dp))
            }
            Column {
                Text("Tab tak demo suniye", style = Birbal.strong.copy(fontSize = 13.sp))
                Text("Demo works without a mic", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
            }
        }
    }
}

@Composable
private fun EarbudsStep() {
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.padding(top = 8.dp).size(120.dp).background(Birbal.haldi.copy(alpha = 0.15f), CircleShape).border(1.5.dp, Birbal.haldi, CircleShape),
            contentAlignment = Alignment.Center) {
            Icon(Icons.earbuds, null, tint = Birbal.ink, modifier = Modifier.size(64.dp))
        }
        Text("EARBUDS LAGAIYE, PHONE JEB MEIN", style = Birbal.poster(28).copy(textAlign = TextAlign.Center), modifier = Modifier.padding(top = 16.dp))
        Text("Wear your earbuds, phone in your pocket", style = Birbal.strong.copy(fontSize = 12.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 4.dp))
        Text("Saamne wale ko screen nahi dikhegi. Sirf aap sunenge.", style = Birbal.said.copy(fontSize = 15.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center), modifier = Modifier.padding(top = 8.dp))
        Text("The other person can’t see a screen. Only you hear.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
        Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            listOf(Triple("2 TAP", "Start / stop listening", 2), Triple("3 TAP", "Say “yes” on the receipt", 3)).forEach { (h, s, dots) ->
                Column(Modifier.weight(1f).pinned(16.dp).padding(12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) { repeat(dots) { Box(Modifier.size(8.dp).background(Birbal.sindoor, CircleShape)) } }
                    Text(h, style = Birbal.strong.copy(fontSize = 14.sp), modifier = Modifier.padding(top = 4.dp))
                    Text(s, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center))
                }
            }
        }
        Text("Wired ya Bluetooth, koi bhi chalega. Optional. · Wired or Bluetooth, both work.",
            style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center), modifier = Modifier.padding(top = 12.dp))
    }
}

@Composable
private fun Ready(pickedEarbuds: Boolean) {
    Column(Modifier.fillMaxWidth().padding(top = 40.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.size(88.dp).edge(44.dp).background(Birbal.bank, CircleShape), contentAlignment = Alignment.Center) {
            Icon(Icons.check, null, tint = Birbal.paper, modifier = Modifier.size(44.dp))
        }
        Text("TAIYAAR!", style = Birbal.poster(34), modifier = Modifier.padding(top = 20.dp))
        Text("You’re ready", style = Birbal.strong.copy(fontSize = 12.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 4.dp))
        Text("Ek baar bolkar dekhiye.", style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 8.dp))
        Text("Say it once to try.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
        Spacer(Modifier.height(20.dp))
        SmallCard {
            Text("BOLKAR DEKHIYE", style = Birbal.label)
            Text(buildAnnotatedString {
                append("“Bees hazaar le lo, ")
                withStyle(SpanStyle(background = Birbal.haldi)) { append(" teen rupaye sainkda ") }
                append(" mahina.”")
            }, style = Birbal.said.copy(fontSize = 18.sp), modifier = Modifier.padding(top = 4.dp))
            Text("Take twenty thousand, three rupees per hundred a month.", style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft))
        }
        if (pickedEarbuds) Text("Earbud control chalu hai: 2 tap se sunna shuru.", style = Birbal.text.copy(fontSize = 12.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 12.dp))
    }
}
