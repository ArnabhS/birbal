package app.birbal.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.Screen

/** The whole app: header, the chosen screen, the listen dock and the tab bar. */
@Composable
fun BirbalApp(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    var settings by remember { mutableStateOf(false) }
    val env = CardEnv(s, ui, vm.openFp, vm.receiptStatus, vm.callOn,
        onTap = { vm.confirmByTaps(it) }, onPlay = { vm.playReceipt(it) }, onNewQr = { vm.newSignQr(it) })
    val scroll = rememberScrollState()
    // A new card scrolls into view from its top, so its big figure shows first.
    var replyTop by remember { mutableStateOf(0f) }
    LaunchedEffect(vm.reply?.key) {
        if (vm.screen == Screen.LIVE && vm.reply != null) {
            kotlinx.coroutines.delay(50) // let it lay out
            scroll.animateScrollTo((replyTop - 24f).toInt().coerceAtLeast(0))
        }
    }
    LaunchedEffect(vm.screen) {
        scroll.scrollTo(0)
        if (vm.screen == Screen.DEALS) vm.loadDeals()
    }

    Column(Modifier.fillMaxSize().graphPaper().statusBarsPadding().navigationBarsPadding()) {
        Header(vm, onSettings = { settings = true })
        vm.notice?.let { note ->
            Text(note, style = Birbal.text.copy(fontSize = 14.sp), modifier = Modifier.padding(horizontal = 16.dp).fillMaxWidth()
                .background(Birbal.haldiSoft, RoundedCornerShape(12.dp)).border(1.dp, Birbal.haldi, RoundedCornerShape(12.dp))
                .clickable { vm.dismissNotice() }.padding(12.dp))
        }
        Box(Modifier.weight(1f).fillMaxWidth().verticalScroll(scroll)) {
            when (vm.screen) {
                Screen.LIVE -> LiveScreen(vm, env) { replyTop = it }
                Screen.DEALS -> DealsScreen(vm, env)
                Screen.DEMO -> DemoScreen(vm)
            }
        }
        if (vm.screen == Screen.LIVE) RecordSwitch(vm)
        if (vm.screen == Screen.LIVE && (app.birbal.hasTerms(vm.deal) || vm.lines.isNotEmpty() || vm.reply != null || vm.interim != null || vm.listening)) ListenDock(vm)
        Tabs(vm)
    }
    if (settings) SettingsSheet(vm) { settings = false }
    DropRecordingDialog(vm)
}

@Composable
private fun Header(vm: BirbalViewModel, onSettings: () -> Unit) {
    val s = vm.strings
    var open by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 8.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.weight(1f)) { Wordmark(28) }
        Box {
            Text(s.language(vm.lang).label.uppercase(), style = Birbal.label.copy(color = Birbal.ink),
                modifier = Modifier.border(1.5.dp, Birbal.ink, CircleShape).clickable(enabled = !vm.callOn) { open = true }
                    .padding(horizontal = 14.dp, vertical = 10.dp))
            DropdownMenu(open, { open = false }) {
                s.languages.forEach { l ->
                    DropdownMenuItem(text = { Text(l.label) }, onClick = { open = false; vm.changeLanguage(l.code) })
                }
            }
        }
        IconButton(onClick = { vm.toggleMute() }) {
            Icon(if (vm.muted) Icons.muted else Icons.speaker, s.t(vm.ui, if (vm.muted) "unmute" else "mute"), tint = Birbal.ink)
        }
        IconButton(onClick = onSettings) {
            Box {
                Icon(Icons.tune, s.t(vm.ui, "details"), tint = Birbal.ink)
                if (vm.earbudArmed) Icon(Icons.headphones, null, tint = Birbal.bank, modifier = Modifier.size(12.dp).align(Alignment.BottomEnd))
            }
        }
    }
}

@Composable
private fun Tabs(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    Row(Modifier.fillMaxWidth().background(Birbal.ink).padding(horizontal = 8.dp, vertical = 6.dp)) {
        Tab(s.t(ui, "newDealShort"), Icons.plus, vm.screen == Screen.LIVE, Modifier.weight(1f), enabled = true) {
            if (vm.screen == Screen.LIVE) vm.newDeal() else vm.screen = Screen.LIVE
        }
        Tab(s.t(ui, "tabDeals"), Icons.list, vm.screen == Screen.DEALS, Modifier.weight(1f)) { vm.screen = Screen.DEALS }
        Tab(s.t(ui, "tabDemo"), Icons.play, vm.screen == Screen.DEMO, Modifier.weight(1f)) { vm.screen = Screen.DEMO }
    }
}

@Composable
private fun Tab(label: String, icon: ImageVector, selected: Boolean, modifier: Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Column(modifier.height(56.dp).clickable(enabled = enabled, onClick = onClick), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center) {
        Icon(icon, null, tint = if (selected) Birbal.haldi else Birbal.paper.copy(alpha = 0.6f), modifier = Modifier.size(22.dp))
        Text(label.uppercase(), style = Birbal.label.copy(fontSize = 10.sp, color = if (selected) Birbal.paper else Birbal.paper.copy(alpha = 0.6f)))
    }
}
