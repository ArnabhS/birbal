package app.birbal.ui

import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import app.birbal.BirbalViewModel
import app.birbal.Screen
import app.birbal.hasTerms

/** The whole app: the first-run walk-through, then the header, the chosen screen and the navy tab bar. */
@Composable
fun BirbalApp(vm: BirbalViewModel) {
    if (!vm.onboarded) {
        Onboarding(lang = vm.lang, onLang = { vm.changeLanguage(it) }, askMic = { vm.askMicPermission(it) },
            onArmEarbuds = { vm.setEarbuds(true) }, onDemo = { vm.demoOpen = true }, onDone = { vm.finishOnboarding() })
        return
    }
    var settings by rememberSaveable { mutableStateOf(false) }
    var allCards by rememberSaveable { mutableStateOf(false) }
    val env = CardEnv(vm.strings, vm.ui, vm.openFp, vm.receiptStatus, vm.callOn,
        onTap = { vm.confirmByTaps(it) }, onPlay = { vm.playReceipt(it) }, onNewQr = { vm.newSignQr(it) })
    LaunchedEffect(vm.screen) { if (vm.screen == Screen.DEALS) vm.loadDeals() }
    BackHandler(enabled = vm.screen == Screen.DEALS) { vm.screen = Screen.LIVE }

    Column(Modifier.fillMaxSize().appBackground()) {
        Header(vm, Modifier.statusBarsPadding(), onDetails = { settings = true })
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when (vm.screen) {
                Screen.DEALS -> Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) { DealsScreen(vm, env) }
                Screen.LIVE -> LiveScreen(vm, env, onDemo = { vm.demoOpen = true }, onAllCards = { allCards = true })
            }
            if (vm.playing) DemoBar(vm, Modifier.align(Alignment.BottomCenter).padding(bottom = 8.dp))
        }
        Tabs(vm)
    }
    if (vm.demoOpen) DemoPanel(vm) { vm.demoOpen = false }
    if (allCards) AllCards(vm, env) { allCards = false }
    if (settings) SettingsSheet(vm) { settings = false }
    DropRecordingDialog(vm)
}

@Composable
private fun Header(vm: BirbalViewModel, modifier: Modifier, onDetails: () -> Unit) {
    val s = vm.strings
    val ui = vm.ui
    var open by remember { mutableStateOf(false) }
    Row(modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 12.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.weight(1f)) { Wordmark(28) }
        Box {
            Row(Modifier.height(40.dp).widthIn(max = 132.dp).alpha(if (vm.callOn) 0.5f else 1f).clip(CircleShape).border(1.5.dp, Birbal.ink, CircleShape)
                .clickable(enabled = !vm.callOn, role = Role.DropdownList) { open = true }.padding(start = 14.dp, end = 10.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Text(s.language(vm.lang).label.uppercase(), style = Birbal.label.copy(color = Birbal.ink, fontWeight = FontWeight.SemiBold, letterSpacing = 1.3.sp),
                    maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
                Icon(Icons.chevronDown, null, tint = Birbal.ink.copy(alpha = 0.7f), modifier = Modifier.padding(start = 6.dp).size(14.dp))
            }
            DropdownMenu(open, { open = false }) {
                s.languages.forEach { l -> DropdownMenuItem(text = { Text(l.label) }, onClick = { open = false; vm.changeLanguage(l.code) }) }
            }
        }
        RingButton(if (vm.muted) Icons.muted else Icons.speaker, s.t(ui, if (vm.muted) "unmute" else "mute")) { vm.toggleMute() }
        RingButton(Icons.info, s.t(ui, "details"), onClick = onDetails)
    }
}

/** A navy tab bar docked to the bottom: icon over a small mono label; the active one lights up. */
@Composable
private fun Tabs(vm: BirbalViewModel) {
    val s = vm.strings
    val ui = vm.ui
    Row(Modifier.fillMaxWidth().background(Birbal.ink).navigationBarsPadding().padding(horizontal = 8.dp).padding(top = 6.dp, bottom = 4.dp)) {
        Tab(s.t(ui, "newDealShort"), Icons.plus, vm.screen == Screen.LIVE, Modifier.weight(1f), enabled = !vm.callOn) {
            vm.stopDemo()
            if (vm.screen == Screen.LIVE) vm.newDeal() else vm.screen = Screen.LIVE
        }
        Tab(s.t(ui, "tabDeals"), Icons.book, vm.screen == Screen.DEALS, Modifier.weight(1f)) { vm.screen = Screen.DEALS }
        Tab(s.t(ui, "tabDemo"), Icons.circlePlay, vm.demoOpen, Modifier.weight(1f)) { vm.demoOpen = !vm.demoOpen }
    }
}

@Composable
private fun Tab(label: String, icon: ImageVector, selected: Boolean, modifier: Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Column(modifier.heightIn(min = 54.dp).alpha(if (enabled) 1f else 0.5f).clickable(enabled = enabled, role = Role.Tab, onClick = onClick)
        .semantics { this.selected = selected }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp, Alignment.CenterVertically)) {
        Icon(icon, null, tint = if (selected) Birbal.haldi else Birbal.tabIdle, modifier = Modifier.size(22.dp))
        Text(label.uppercase(), style = Birbal.label.copy(fontSize = 10.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.sp,
            color = if (selected) Birbal.paper else Birbal.tabIdle), maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** Every card from this deal on one page, with the deal sheet on top. */
@Composable
private fun AllCards(vm: BirbalViewModel, env: CardEnv, onClose: () -> Unit) {
    Dialog(onClose, DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        Column(Modifier.fillMaxSize().background(Birbal.paper).statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(vm.strings.t(vm.ui, "allCards").uppercase(), style = Birbal.poster(28), modifier = Modifier.weight(1f))
                QuietButton(vm.strings.t(vm.ui, "close"), icon = Icons.close, onClick = onClose)
            }
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 40.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                if (hasTerms(vm.deal)) DealSheet(vm)
                vm.cards.forEach { ReplyCard(it, env, null) }
            }
        }
    }
}
