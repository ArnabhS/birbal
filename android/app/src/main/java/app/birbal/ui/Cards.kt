package app.birbal.ui

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.Role
import androidx.compose.material3.Icon
import androidx.compose.foundation.layout.heightIn
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.Card
import app.birbal.Line
import app.birbal.Strings
import app.birbal.duration
import app.birbal.formatPct
import app.birbal.normWord
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import kotlinx.coroutines.delay
import org.json.JSONObject

/** What the cards need from the app: the strings, the language, and the actions. */
class CardEnv(
    val s: Strings,
    val lang: String,
    val openFp: String?,
    val statuses: Map<Int, String>,
    val locked: Boolean,
    val onTap: (String) -> Unit,
    val onPlay: (Int?) -> Unit,
    val onNewQr: (Int?) -> Unit,
) {
    fun t(key: String) = s.t(lang, key)
}

/** Whichever card a server reply calls for. */
@Composable
fun ReplyCard(card: Card, env: CardEnv, latencyMs: Long? = null) {
    when (card) {
        is Card.Ask -> AskCard(card, env)
        is Card.Server -> when (card.w.optString("type")) {
            "memory" -> MemoryCard(card.w, env)
            "calc" -> CalcCard(card.w, env)
            "question" -> QuestionCard(card.w, env)
            else -> WhisperCard(card.w, env, latencyMs)
        }
    }
}

/** A line of the conversation, money words marked in haldi as the server marked them; Birbal's own lines in a haldi bubble. */
@Composable
fun TranscriptLine(line: Line, interim: Boolean = false) {
    if (line.kind == Line.Kind.BIRBAL) {
        Text(buildAnnotatedString {
            withStyle(SpanStyle(fontFamily = Birbal.mono, fontStyle = FontStyle.Normal, fontSize = 11.sp, letterSpacing = 2.sp, color = Birbal.ledger)) { append("BIRBAL  ") }
            append(line.text)
        }, style = Birbal.said.copy(fontSize = 18.sp, lineHeight = 23.sp),
            modifier = Modifier.fillMaxWidth().background(Birbal.haldi.copy(alpha = 0.15f), RoundedCornerShape(12.dp)).padding(horizontal = 12.dp, vertical = 8.dp))
        return
    }
    val marks = line.highlights
    val text = buildAnnotatedString {
        if (line.speaker.isNotEmpty()) withStyle(SpanStyle(fontFamily = Birbal.mono, fontSize = 11.sp, letterSpacing = 2.sp, color = Birbal.inkSoft)) { append(line.speaker.uppercase() + "  ") }
        Regex("\\s+|\\S+").findAll(line.text).forEach { m ->
            val part = m.value
            val n = normWord(part)
            val hit = part.isNotBlank() && n.isNotEmpty() && (n in marks || (n.contains('%') && n.replace("%", "") in marks))
            if (hit) withStyle(SpanStyle(background = Birbal.haldi.copy(alpha = 0.35f))) { append(part) } else append(part)
        }
    }
    Text(text, style = Birbal.text.copy(lineHeight = 24.sp, color = if (interim) Birbal.inkSoft else Birbal.ink))
}

private fun splitFigure(headline: String): Pair<String, String> {
    val m = Regex("₹?\\d[\\d.,]*\\s*%?").find(headline) ?: return headline to ""
    return m.value.trim() to headline.replace(m.value, "").replace(Regex("\\s+"), " ").trim()
}

/** The whisper: what was said resolving into what it really costs. */
@Composable
fun WhisperCard(w: JSONObject, env: CardEnv, latencyMs: Long?) {
    val (figure, unit) = splitFigure(w.optString("headline"))
    Column(Modifier.fillMaxWidth().edge(22.dp, Birbal.ledger, 4.dp).clip(RoundedCornerShape(22.dp)).background(Birbal.card)) {
        Column(Modifier.fillMaxWidth().background(Birbal.sindoor).padding(20.dp)) {
            Text(env.t("heardLabel").uppercase(), style = Birbal.label.copy(color = Birbal.paper.copy(alpha = 0.8f)))
            w.optString("heard").takeIf { it.isNotEmpty() }?.let {
                Text("“$it.”", style = Birbal.said.copy(color = Birbal.paper.copy(alpha = 0.9f)), modifier = Modifier.padding(top = 6.dp))
            }
            Row(verticalAlignment = Alignment.Bottom, modifier = Modifier.padding(top = 8.dp)) {
                Text(figure, style = TextStyle(fontFamily = Birbal.poster, fontSize = 84.sp, lineHeight = 80.sp, color = Birbal.paper))
                if (unit.isNotEmpty()) Text(" $unit.", style = Birbal.said.copy(color = Birbal.paper, fontSize = 22.sp), modifier = Modifier.padding(bottom = 10.dp))
            }
        }
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            w.optJSONObject("bars")?.let { bars ->
                val their = bars.optDouble("their")
                val bank = bars.optDouble("bank")
                val max = maxOf(their, bank)
                Bar(env.t("theirRate"), their, max, Birbal.sindoor)
                Bar(env.t("bankRate"), bank, max, Birbal.bank)
            }
            w.optJSONArray("lines")?.let { ls -> for (i in 0 until ls.length()) Text(ls.optString(i), style = Birbal.text.copy(fontSize = 15.sp)) }
            w.optString("say").takeIf { it.isNotEmpty() }?.let { say ->
                Row(Modifier.fillMaxWidth().background(Birbal.haldiSoft, RoundedCornerShape(14.dp)).padding(14.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(28.dp).background(Birbal.haldi, RoundedCornerShape(8.dp)), contentAlignment = Alignment.Center) {
                        Text("!", style = TextStyle(fontFamily = Birbal.poster, fontSize = 17.sp, color = Birbal.ink))
                    }
                    Text(say, style = Birbal.text.copy(fontWeight = FontWeight.SemiBold))
                }
            }
            if (latencyMs != null) Text("${duration(latencyMs)} ${env.t("whisperIn")}", style = Birbal.label, modifier = Modifier.align(Alignment.End))
        }
    }
}

@Composable
private fun Bar(label: String, value: Double, max: Double, colour: Color) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft), modifier = Modifier.width(104.dp))
        Box(Modifier.weight(1f).height(10.dp).clip(CircleShape).background(Birbal.ink.copy(alpha = 0.07f))) {
            Box(Modifier.fillMaxWidth((value / max).toFloat().coerceIn(0.02f, 1f)).height(10.dp).background(colour, CircleShape))
        }
        Text("${formatPct(value)}%", style = TextStyle(fontFamily = Birbal.poster, fontSize = 18.sp, color = colour), modifier = Modifier.width(52.dp))
    }
}

/** Ask when unsure: the question for the other side, in large type, no number. */
@Composable
fun QuestionCard(w: JSONObject, env: CardEnv) {
    val headline = w.optString("headline")
    val parts = headline.split(Regex(":\\s*"), limit = 2)
    val cue = if (parts.size == 2) parts[0] else env.t("askLabel")
    val question = if (parts.size == 2) parts[1] else headline
    Column(Modifier.fillMaxWidth().haldiCard().padding(20.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(Modifier.size(20.dp).background(Birbal.haldi, CircleShape), contentAlignment = Alignment.Center) {
                Text("?", style = TextStyle(fontFamily = Birbal.poster, fontSize = 12.sp, color = Birbal.ink))
            }
            Text(cue.uppercase(), style = Birbal.label.copy(color = Birbal.ink))
        }
        w.optString("heard").takeIf { it.isNotEmpty() }?.let { Text("“$it”", style = Birbal.said.copy(color = Birbal.inkSoft), modifier = Modifier.padding(top = 8.dp)) }
        Text(question, style = TextStyle(fontFamily = Birbal.poster, fontSize = 30.sp, lineHeight = 34.sp, color = Birbal.ink), modifier = Modifier.padding(top = 12.dp))
    }
}

/** A figure from the calculate tool: the label, the number, how it was worked out, and a web source if any. */
@Composable
fun CalcCard(w: JSONObject, env: CardEnv) {
    val uri = LocalUriHandler.current
    Column(Modifier.fillMaxWidth().pinned().padding(20.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(w.optString("label").uppercase(), style = Birbal.label)
            if (w.optBoolean("unverified")) Chip(env.t("unverified"), Birbal.inkSoft)
            if (w.has("source")) Chip(env.t("fromWeb"), Birbal.bank)
        }
        Text(w.optString("figure"), style = TextStyle(fontFamily = Birbal.poster, fontSize = 44.sp, color = Birbal.sindoor), modifier = Modifier.padding(top = 4.dp))
        w.optString("formula").takeIf { it.isNotEmpty() }?.let {
            Text(it, style = Birbal.said.copy(fontSize = 18.sp, color = Birbal.inkSoft),
                modifier = Modifier.padding(top = 12.dp).fillMaxWidth().background(Birbal.paper, RoundedCornerShape(12.dp)).padding(horizontal = 14.dp, vertical = 10.dp))
        }
        w.optJSONObject("source")?.let { src ->
            src.optString("quote").takeIf { it.isNotEmpty() }?.let { Text("“$it”", style = Birbal.said.copy(fontSize = 17.sp), modifier = Modifier.padding(top = 6.dp)) }
            val site = src.optString("site")
            val url = src.optString("url")
            val line = env.t("webSource").replace("{site}", site) + (src.optString("published").take(10).takeIf { it.isNotEmpty() }?.let { ", $it" } ?: "")
            Text(line, style = Birbal.text.copy(fontSize = 14.sp, color = Birbal.inkSoft, textDecoration = if (url.startsWith("http")) TextDecoration.Underline else null),
                modifier = Modifier.padding(top = 4.dp).let { m -> if (url.startsWith("http")) m.clickableNoRipple { uri.openUri(url) } else m })
        }
    }
}

@Composable
private fun Chip(text: String, colour: Color) {
    Text(text.uppercase(), style = Birbal.label.copy(fontSize = 10.sp, color = colour),
        modifier = Modifier.padding(start = 8.dp).border(1.dp, colour, CircleShape).padding(horizontal = 8.dp, vertical = 1.dp))
}

/** The AI's answer, filling in as it streams. Numbers in it come from the server's calculator. */
@Composable
fun AskCard(a: Card.Ask, env: CardEnv) {
    val providers = mapOf("gemini" to "Gemini", "groq" to "Groq", "openrouter" to "OpenRouter")
    Column(Modifier.fillMaxWidth().pinned().padding(20.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(Modifier.size(8.dp).background(Birbal.sindoor, CircleShape))
            Text((env.t("aiAnswer") + (a.provider?.let { " · ${providers[it] ?: it}" } ?: "")).uppercase(), style = Birbal.label)
        }
        Text(a.text + if (a.done) "" else " ▍", style = Birbal.said.copy(fontSize = 21.sp), modifier = Modifier.padding(top = 8.dp))
    }
}

// --- deal memory: receipt, balance, mismatch, short replies ----------------------------------------------

private val SAVED_RECEIPT_EVENTS = setOf("receipt_user_signed", "receipt_sign_qr", "receipt_signed_both", "receipt_lender_refused",
    "receipt_already_saved", "play_receipt")

@Composable
fun MemoryCard(w: JSONObject, env: CardEnv) {
    val event = w.optString("event")
    val receipt = w.optJSONObject("receipt")
    when {
        event == "receipt_readback" && receipt != null -> ReceiptCard(receipt, env, note = w.optJSONArray("lines")?.optString(0))
        (event == "receipt_tap_needed" || event == "receipt_stale") && receipt != null -> ReceiptCard(receipt, env, note = w.optString("headline"))
        event in SAVED_RECEIPT_EVENTS && receipt != null -> {
            // An older card follows the receipt's latest status: once answered, no QR is shown.
            val status = env.statuses[receipt.optInt("id")] ?: receipt.optString("status")
            val changed = status != receipt.optString("status")
            val r = if (changed) JSONObject(receipt.toString()).put("status", status) else receipt
            val sign = if (w.has("sign_qr_svg") && status == "borrower_only") w.optString("sign_url") to w.optLong("sign_until") else null
            ReceiptCard(r, env, saved = true, note = if (event == "play_receipt" || changed) null else w.optString("headline"), sign = sign)
        }
        event == "mismatch" -> {
            val unit = { v: String -> if (w.optString("unit") == "rate") "$v/100" else v }
            Column(Modifier.fillMaxWidth().pinned().padding(20.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Figure(env.t("theirs"), unit(w.optString("theirs")), Birbal.sindoor, Modifier.weight(1f))
                    Figure(env.t("yours"), unit(w.optString("yours")), Birbal.bank, Modifier.weight(1f))
                }
                Text(w.optString("headline"), style = Birbal.text.copy(fontSize = 15.sp), modifier = Modifier.padding(top = 12.dp))
            }
        }
        event == "balance" -> Column(Modifier.fillMaxWidth().pinned().padding(20.dp)) {
            Text(w.optString("figure"), style = TextStyle(fontFamily = Birbal.poster, fontSize = 40.sp, color = Birbal.bank))
            Text(w.optString("headline"), style = Birbal.text, modifier = Modifier.padding(top = 8.dp))
        }
        else -> {
            val asking = event == "payment_logged"
            val m = if (asking) Modifier.fillMaxWidth().background(Birbal.haldiSoft, RoundedCornerShape(18.dp)).border(1.dp, Birbal.haldi, RoundedCornerShape(18.dp))
            else Modifier.fillMaxWidth().pinned()
            Text(w.optString("headline"), modifier = m.padding(20.dp),
                style = if (asking) TextStyle(fontFamily = Birbal.poster, fontSize = 20.sp, color = Birbal.ink) else Birbal.said)
        }
    }
}

@Composable
private fun Figure(label: String, value: String, colour: Color, modifier: Modifier) {
    Column(modifier.background(colour.copy(alpha = 0.08f), RoundedCornerShape(12.dp)).padding(horizontal = 14.dp, vertical = 12.dp)) {
        Text(label.uppercase(), style = Birbal.label)
        Text(value, style = TextStyle(fontFamily = Birbal.poster, fontSize = 24.sp, color = colour))
    }
}

@Composable
private fun Stamp(label: String, colour: Color = Birbal.bank) {
    Text("✓ $label", style = Birbal.strong.copy(fontSize = 13.sp, color = colour),
        modifier = Modifier.clip(CircleShape).background(colour.copy(alpha = 0.1f)).border(1.dp, colour.copy(alpha = 0.3f), CircleShape)
            .padding(horizontal = 12.dp, vertical = 4.dp))
}

/** A read-back waiting for the three taps, or a saved receipt with its signing state and links. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ReceiptCard(r: JSONObject, env: CardEnv, saved: Boolean = false, note: String? = null, sign: Pair<String, Long>? = null) {
    val uri = LocalUriHandler.current
    Column(Modifier.fillMaxWidth().pinned()) {
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(topStart = 18.dp, topEnd = 18.dp)).background(Birbal.paper.copy(alpha = 0.7f))
            .drawBehind { drawLine(Birbal.rule, androidx.compose.ui.geometry.Offset(0f, size.height), androidx.compose.ui.geometry.Offset(size.width, size.height), 1f) }
            .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(32.dp).background(Birbal.ink, RoundedCornerShape(8.dp)), contentAlignment = Alignment.Center) {
                    Icon(Icons.receipt, null, tint = Birbal.paper, modifier = Modifier.size(16.dp))
                }
                Text(env.t("receipt").uppercase(), style = TextStyle(fontFamily = Birbal.poster, fontSize = 24.sp, color = Birbal.ink))
            }
            if (saved) Text(r.optString("date_text"), style = Birbal.label.copy(color = Birbal.ink))
        }
        Column(Modifier.padding(20.dp)) {
            if (!note.isNullOrEmpty()) Text(note, style = Birbal.said.copy(fontSize = 18.sp, color = Birbal.inkSoft), modifier = Modifier.padding(bottom = 8.dp))
            Text(r.optString("readback"), style = Birbal.said.copy(fontSize = 22.sp))
            Spacer(Modifier.height(16.dp))
            if (saved) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Stamp(env.t("youYes"))
                    when (r.optString("status")) {
                        "signed_both" -> Stamp(env.t("lenderYes"))
                        "lender_refused" -> Stamp(env.t("lenderRefused"), Birbal.sindoor)
                        "borrower_only" -> Text(env.t("borrowerOnly"), style = Birbal.label)
                    }
                }
                if (r.optBoolean("earlier_signed_both")) Text(env.t("earlierSignedBoth"), style = Birbal.said.copy(fontSize = 18.sp, color = Birbal.bank), modifier = Modifier.padding(top = 8.dp))
                Text("${env.t("fingerprint")}: ${r.optString("fingerprint_short")}" + if (r.optInt("version") > 1) " (${env.t("version")} ${r.optInt("version")})" else "",
                    style = Birbal.label, modifier = Modifier.padding(top = 12.dp))
                FlowRow(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    // wa.me links: the user picks who gets it in WhatsApp; Birbal stores no contact.
                    r.optString("whatsapp_other_url").takeIf { it.isNotEmpty() }?.let { PrimaryButton(env.t("sendToLender")) { uri.openUri(it) } }
                    r.optString("whatsapp_trusted_url").takeIf { it.isNotEmpty() }?.let { QuietButton(env.t("sendToTrusted")) { uri.openUri(it) } }
                    r.optString("agreement_url").takeIf { it.startsWith("http") }?.let { QuietButton(env.t("openAgreement")) { uri.openUri(it) } }
                    QuietButton(env.t("playReceipt")) { env.onPlay(r.optInt("deal_id").takeIf { r.has("deal_id") }) }
                }
                if (r.optString("status") == "borrower_only") SignQr(sign, env) { env.onNewQr(r.optInt("deal_id").takeIf { r.has("deal_id") }) }
            } else if (r.optBoolean("tap") && r.optString("fingerprint") == env.openFp) {
                TripleTap(env.t("tapThree"), env.t("tapThreeAria"), env.t("tapsCount"), enabled = !env.locked) { env.onTap(r.optString("fingerprint")) }
            }
        }
    }
}

/** The QR the lender scans with their own phone to sign this version: single use, 2 minutes. */
@Composable
private fun SignQr(sign: Pair<String, Long>?, env: CardEnv, onNewQr: () -> Unit) {
    var left by remember(sign) { mutableLongStateOf(sign?.let { ((it.second - System.currentTimeMillis()) / 1000).coerceAtLeast(0) } ?: 0) }
    LaunchedEffect(sign) {
        while (sign != null && left > 0) {
            delay(1000)
            left = ((sign.second - System.currentTimeMillis()) / 1000).coerceAtLeast(0)
        }
    }
    val qr = remember(sign?.first) { sign?.first?.let { qrBitmap(it) } }
    Column(Modifier.padding(top = 16.dp)) {
        Text(env.t("qrTitle").uppercase(), style = Birbal.label.copy(color = Birbal.ink))
        if (qr != null && left > 0) {
            Text(env.t("qrScan"), style = Birbal.said.copy(fontSize = 18.sp), modifier = Modifier.padding(top = 4.dp))
            Image(qr.asImageBitmap(), env.t("qrAlt"), Modifier.padding(top = 12.dp).size(208.dp).background(Color.White, RoundedCornerShape(12.dp)).padding(8.dp))
            Text(env.t("qrExpiresIn").replace("{time}", "${left / 60}:${(left % 60).toString().padStart(2, '0')}"), style = Birbal.label, modifier = Modifier.padding(top = 8.dp))
        } else {
            if (qr != null) Text(env.t("qrExpired"), style = Birbal.said.copy(fontSize = 18.sp), modifier = Modifier.padding(top = 4.dp))
            Spacer(Modifier.height(8.dp))
            PrimaryButton(env.t("newQr"), enabled = !env.locked, onClick = onNewQr)
        }
    }
}

private fun qrBitmap(text: String): Bitmap {
    val matrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, 512, 512)
    val bmp = Bitmap.createBitmap(matrix.width, matrix.height, Bitmap.Config.RGB_565)
    for (x in 0 until matrix.width) for (y in 0 until matrix.height) bmp.setPixel(x, y, if (matrix[x, y]) android.graphics.Color.BLACK else android.graphics.Color.WHITE)
    return bmp
}

/** Three taps within 1.5 s of each other on one button: the borrower's final yes. Three dots fill in. */
@Composable
fun TripleTap(label: String, aria: String, countWord: String, enabled: Boolean, onConfirm: () -> Unit) {
    var count by remember { mutableIntStateOf(0) }
    var last by remember { mutableLongStateOf(0L) }
    LaunchedEffect(count, last) {
        if (count in 1..2) {
            delay(1500)
            count = 0
        }
    }
    Column(
        Modifier.fillMaxWidth().alpha(if (enabled) 1f else 0.5f).clip(RoundedCornerShape(28.dp)).background(Birbal.ink)
            .clickable(enabled = enabled, role = Role.Button) {
                val now = System.currentTimeMillis()
                count = if (now - last <= 1500) count + 1 else 1
                last = now
                if (count >= 3) {
                    count = 0
                    onConfirm()
                }
            }
            .semantics { contentDescription = aria; stateDescription = if (count > 0) "$count / 3 $countWord" else "" }
            .heightIn(min = 56.dp).padding(horizontal = 20.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Text(label, style = Birbal.strong.copy(fontSize = 16.sp, color = Birbal.paper, textAlign = TextAlign.Center))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            repeat(3) { i ->
                Box(Modifier.size(12.dp).border(2.dp, Birbal.haldi, CircleShape).background(if (i < count) Birbal.haldi else Color.Transparent, CircleShape))
            }
        }
    }
}

fun Modifier.clickableNoRipple(onClick: () -> Unit): Modifier = this.clickable(onClick = onClick)
