package app.birbal.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.inr
import app.birbal.recording.RecordingText
import org.json.JSONObject

/** My deals: "your repayment record" and a passbook page per deal. Never called a credit score. */
@Composable
fun DealsScreen(vm: BirbalViewModel, env: CardEnv) {
    val s = vm.strings
    val ui = vm.ui
    Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Row(Modifier.padding(top = 16.dp)) {
            Text(s.t(ui, "myDeals").uppercase(), style = Birbal.poster(38), modifier = Modifier.alignByBaseline())
            Box(Modifier.alignBy { it.measuredHeight }.padding(start = 3.dp).size(8.dp).background(Birbal.sindoor))
        }
        // A reply asked for from this screen (balance, receipt playback) shows here.
        vm.reply?.let { if (vm.screen == app.birbal.Screen.DEALS) ReplyCard(it, env) }
        val data = vm.deals
        if (data == null) {
            Text(s.t(ui, "connecting"), style = Birbal.said)
            return@Column
        }
        val deals = data.optJSONArray("deals")?.let { a -> (0 until a.length()).map { a.getJSONObject(it) } } ?: emptyList()
        data.optJSONObject("record")?.let { RecordPanel(it, deals, vm) }
        if (deals.isEmpty()) Text(s.t(ui, "noDeals"), style = Birbal.said)
        deals.forEach { DealPage(it, vm) }
    }
}

@Composable
private fun RecordPanel(record: JSONObject, deals: List<JSONObject>, vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    val owed = if (deals.isNotEmpty() && deals.all { it.has("balance") && !it.isNull("balance") }) deals.sumOf { it.optDouble("balance") } else null
    val onTime = if (record.isNull("on_time_rate")) "—" else "${record.optInt("on_time_rate")}%"
    Column {
        Row(Modifier.fillMaxWidth().edge(22.dp, Birbal.edgeInk, 4.dp).clip22().background(Birbal.ink).padding(20.dp), verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f)) {
                Text(s.t(ui, if (owed == null) "record" else "left").uppercase(), style = Birbal.label.copy(color = Birbal.tabIdle))
                Text(inr(owed ?: record.optDouble("total_repaid")), style = TextStyle(fontFamily = Birbal.poster, fontSize = 36.sp, color = Birbal.paper))
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(s.t(ui, "onTime").uppercase(), style = Birbal.label.copy(color = Birbal.haldi))
                Text(onTime, style = TextStyle(fontFamily = Birbal.poster, fontSize = 26.sp, color = Birbal.paper))
            }
        }
        Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Stat(s.t(ui, "receipts"), record.optInt("receipts").toString(), Modifier.weight(1f))
            Stat(s.t(ui, "paymentsMade"), record.optInt("payments").toString(), Modifier.weight(1f))
        }
        Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Stat(s.t(ui, "lenderConfirmed"), "${record.optInt("lender_confirmed")}/${record.optInt("payments")}", Modifier.weight(1f))
            Stat(s.t(ui, "totalRepaid"), inr(record.optDouble("total_repaid")), Modifier.weight(1f))
        }
        Text(s.t(ui, "recordNote"), style = Birbal.said.copy(fontSize = 16.sp, color = Birbal.inkSoft), modifier = Modifier.padding(top = 10.dp))
    }
}

private fun Modifier.clip22() = this.clip(RoundedCornerShape(22.dp))

@Composable
private fun Stat(label: String, value: String, modifier: Modifier) {
    Column(modifier.pinned(14.dp).padding(horizontal = 14.dp, vertical = 12.dp)) {
        Text(value, style = TextStyle(fontFamily = Birbal.poster, fontSize = 22.sp, color = Birbal.ink))
        Text(label, style = Birbal.text.copy(fontSize = 12.sp, color = Birbal.inkSoft))
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DealPage(deal: JSONObject, vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    val receipt = deal.optJSONObject("receipt")
    val dealId = deal.optInt("id")
    Column(Modifier.fillMaxWidth().pinned().padding(20.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.Bottom) {
            Text(deal.optString("counterparty").ifEmpty { "—" }, style = TextStyle(fontFamily = Birbal.poster, fontSize = 28.sp, color = Birbal.ink))
            Text(deal.optString("date_text"), style = Birbal.label)
        }
        receipt?.let { Text(it.optString("readback"), style = Birbal.said.copy(fontSize = 20.sp), modifier = Modifier.padding(top = 10.dp)) }
        val status = mapOf("signed_both" to ("signedBoth" to Birbal.bank), "borrower_only" to ("borrowerOnly" to Birbal.inkSoft),
            "lender_refused" to ("lenderRefused" to Birbal.sindoor))[receipt?.optString("status")]
        status?.let { (key, colour) ->
            Text(s.t(ui, key), style = Birbal.strong.copy(fontSize = 13.sp, color = colour),
                modifier = Modifier.padding(top = 8.dp).background(colour.copy(alpha = 0.1f), CircleShape).padding(horizontal = 12.dp, vertical = 4.dp))
        }
        if (receipt?.optBoolean("earlier_signed_both") == true) Text(s.t(ui, "earlierSignedBoth"), style = Birbal.said.copy(fontSize = 18.sp, color = Birbal.bank))
        if (deal.has("balance") && !deal.isNull("balance")) {
            Row(Modifier.fillMaxWidth().padding(top = 10.dp).background(Birbal.bank.copy(alpha = 0.08f), RoundedCornerShape(12.dp)).padding(horizontal = 16.dp, vertical = 12.dp),
                horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                Text(s.t(ui, "left"), style = Birbal.text.copy(color = Birbal.inkSoft))
                Text(inr(deal.optDouble("balance")), style = TextStyle(fontFamily = Birbal.poster, fontSize = 28.sp, color = Birbal.bank))
            }
        }
        val payments = deal.optJSONArray("payments")?.let { a -> (0 until a.length()).map { a.getJSONObject(it) } }?.reversed() ?: emptyList()
        if (payments.isEmpty()) {
            Text(s.t(ui, "noPayments"), style = Birbal.text.copy(color = Birbal.inkSoft), modifier = Modifier.padding(top = 10.dp))
        } else {
            var running = deal.optDouble("paid")
            Column(Modifier.padding(top = 8.dp)) {
                payments.forEach { p ->
                    val shown = running
                    running -= p.optDouble("amount")
                    val confirmed = p.optBoolean("confirmed_by_lender")
                    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Box(Modifier.size(22.dp).then(if (confirmed) Modifier.background(Birbal.ink, CircleShape) else Modifier.border(2.dp, Birbal.rule, CircleShape)),
                            contentAlignment = Alignment.Center) { if (confirmed) androidx.compose.material3.Icon(Icons.check, null, tint = Birbal.paper, modifier = Modifier.size(12.dp)) }
                        Column(Modifier.weight(1f)) {
                            Text(p.optString("date_text"), style = Birbal.text.copy(fontSize = 14.sp))
                            Text("${s.t(ui, if (confirmed) "lenderStamp" else "byYou")} · ${inr(shown)}", style = Birbal.text.copy(fontSize = 12.sp, color = Birbal.inkSoft))
                        }
                        Text(inr(p.optDouble("amount")), style = TextStyle(fontFamily = Birbal.poster, fontSize = 20.sp, color = Birbal.ink))
                    }
                }
            }
        }
        FlowRow(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            PrimaryButton(s.t(ui, "askBalance"), enabled = !vm.callOn) { vm.askBalance(dealId) }
            if (receipt != null) QuietButton(s.t(ui, "playReceipt"), enabled = !vm.callOn) { vm.playReceipt(dealId) }
            if (receipt?.optString("status") == "borrower_only") QuietButton(s.t(ui, "newQr"), enabled = !vm.callOn) { vm.newSignQr(dealId) }
        }
        deal.optJSONObject("recording")?.optString("sha256")?.takeIf { it.length == 64 }?.let { sha ->
            RecordingCheck(dealId, sha, vm)
        }
    }
}

/** "Check a recording": the picked file is hashed on this phone and compared with the deal's fingerprint. */
@Composable
private fun RecordingCheck(dealId: Int, sha: String, vm: BirbalViewModel) {
    val ui = vm.ui
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) vm.checkRecording(dealId, sha, uri)
    }
    Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("${RecordingText.t(ui, "title").uppercase()} · SHA-256 ${sha.take(8)}…", style = Birbal.label)
        QuietButton(RecordingText.t(ui, "check")) { pick.launch(arrayOf("audio/*", "application/octet-stream")) }
        vm.recordingChecks[dealId]?.let { ok ->
            Text(RecordingText.t(ui, if (ok) "matches" else "noMatch"),
                style = Birbal.text.copy(fontSize = 14.sp, color = if (ok) Birbal.bank else Birbal.sindoor))
        }
    }
}
