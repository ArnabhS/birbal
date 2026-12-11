package app.birbal.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.BirbalViewModel
import app.birbal.recording.RecordingText
import app.birbal.recording.StopReason
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private fun clock(seconds: Int) = "%d:%02d".format(seconds / 60, seconds % 60)

/** "Record this deal": off by default, only with Scribe; a red mark and the time while it records. */
@Composable
fun RecordSwitch(vm: BirbalViewModel) {
    val ui = vm.ui
    val available = vm.scribeOn
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp).background(Birbal.card, RoundedCornerShape(14.dp))
            .padding(horizontal = 14.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        if (vm.recordingLive) Box(Modifier.size(10.dp).background(Birbal.sindoor, CircleShape))
        Column(Modifier.weight(1f)) {
            Text(
                if (vm.recordingLive) "${RecordingText.t(ui, "recordingNow")} · ${clock(vm.recordingSeconds)}" else RecordingText.t(ui, "switch"),
                style = Birbal.text.copy(fontSize = 15.sp, fontWeight = FontWeight.SemiBold,
                    color = if (vm.recordingLive) Birbal.sindoor else Birbal.ink),
            )
            if (!available) Text(RecordingText.t(ui, "needsScribe"), style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
        }
        Switch(
            checked = vm.recordOn || vm.recordingLive,
            onCheckedChange = { vm.toggleRecord() },
            enabled = available && !vm.callOn,
            colors = SwitchDefaults.colors(checkedTrackColor = Birbal.sindoor),
            modifier = Modifier.semantics { contentDescription = RecordingText.t(ui, "switch") },
        )
    }
}

/** The finished recording: on this phone only, until the person saves, shares or deletes it. */
@Composable
fun RecordingCard(vm: BirbalViewModel) {
    val r = vm.recording ?: return
    val ui = vm.ui
    val context = LocalContext.current
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("audio/aac")) { uri ->
        if (uri != null) vm.saveRecording(uri)
    }
    val started = SimpleDateFormat("d MMM, HH:mm", Locale.getDefault()).format(Date(r.startedAt))
    Column(Modifier.fillMaxWidth().pinned().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(RecordingText.t(ui, "title").uppercase(), style = Birbal.label)
        Text("${clock(r.seconds)} · $started", style = Birbal.said.copy(fontSize = 22.sp))
        when (r.reason) {
            StopReason.LIMIT -> RecordingText.t(ui, "reasonLimit")
            StopReason.SCRIBE_FAILED -> RecordingText.t(ui, "reasonScribe")
            else -> null
        }?.let { Text(it, style = Birbal.text.copy(fontSize = 14.sp, color = Birbal.sindoor)) }
        Text("SHA-256 ${r.sha256.take(8)}…", style = Birbal.label.copy(color = Birbal.ink))
        Text(RecordingText.t(ui, when (vm.recordingStatus) {
            "saved" -> "fpSaved"
            "waiting" -> "fpWaiting"
            "refused" -> "fpRefused"
            else -> "fpSending"
        }), style = Birbal.text.copy(fontSize = 14.sp))
        Text(RecordingText.t(ui, "kept"), style = Birbal.text.copy(fontSize = 14.sp, color = Birbal.inkSoft))
        PrimaryButton(RecordingText.t(ui, "save"), Modifier.fillMaxWidth()) { vm.recordingFileName()?.let(save::launch) }
        QuietButton(RecordingText.t(ui, "share"), Modifier.fillMaxWidth()) {
            vm.shareRecording()?.let { runCatching { context.startActivity(it) } }
        }
        Text(RecordingText.t(ui, "shareHint"), style = Birbal.text.copy(fontSize = 13.sp, color = Birbal.inkSoft))
        TextButton(onClick = { vm.deleteRecording() }) {
            Text(RecordingText.t(ui, "delete"), style = Birbal.text.copy(fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = Birbal.sindoor))
        }
    }
}

/** New deal with a recording not saved or shared yet: the person decides. */
@Composable
fun DropRecordingDialog(vm: BirbalViewModel) {
    if (!vm.confirmDropRecording) return
    val ui = vm.ui
    AlertDialog(
        onDismissRequest = { vm.answerDropRecording(false) },
        title = { Text(RecordingText.t(ui, "dropTitle")) },
        text = { Text(RecordingText.t(ui, "dropBody")) },
        confirmButton = { TextButton(onClick = { vm.answerDropRecording(true) }) { Text(RecordingText.t(ui, "dropYes"), color = Birbal.sindoor) } },
        dismissButton = { TextButton(onClick = { vm.answerDropRecording(false) }) { Text(RecordingText.t(ui, "dropNo")) } },
    )
}
