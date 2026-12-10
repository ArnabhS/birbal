package app.birbal.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.R

// The deck's poster look, as the web app has it (frontend/tailwind.config.js). All text pairs pass WCAG AA.
object Birbal {
    val ink = Color(0xFF22285A)
    val inkSoft = Color(0xFF555A80)
    val paper = Color(0xFFF3EEE3)
    val grid = Color(0xFFE4DDCC)
    val rule = Color(0xFFD9D0BC)
    val sindoor = Color(0xFFB9423A)
    val haldi = Color(0xFFE6B04B)
    val haldiSoft = Color(0xFFFBEFD3)
    val bank = Color(0xFF2E7A4E)
    val card = Color(0xFFFCFAF5)

    val poster = FontFamily(Font(R.font.anton))
    val serif = FontFamily(Font(R.font.instrument_serif_italic, FontWeight.Normal, FontStyle.Italic))
    val mono = FontFamily(Font(R.font.jetbrains_mono))
    val body = FontFamily(Font(R.font.hind_regular), Font(R.font.hind_semibold, FontWeight.SemiBold))

    val label = TextStyle(fontFamily = mono, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.2.sp, color = inkSoft)
    val said = TextStyle(fontFamily = serif, fontStyle = FontStyle.Italic, fontSize = 20.sp, color = ink)
    val text = TextStyle(fontFamily = body, fontSize = 16.sp, color = ink)
}

@Composable
fun BirbalTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Birbal.ink, onPrimary = Birbal.paper, secondary = Birbal.haldi, onSecondary = Birbal.ink,
            background = Birbal.paper, onBackground = Birbal.ink, surface = Birbal.card, onSurface = Birbal.ink,
            error = Birbal.sindoor,
        ),
        content = content,
    )
}

/** The faint 36 dp graph paper behind every screen. */
fun Modifier.graphPaper(): Modifier = background(Birbal.paper).drawBehind {
    val step = 36.dp.toPx()
    var x = 0f
    while (x < size.width) { drawLine(Birbal.grid, Offset(x, 0f), Offset(x, size.height), 1f); x += step }
    var y = 0f
    while (y < size.height) { drawLine(Birbal.grid, Offset(0f, y), Offset(size.width, y), 1f); y += step }
}

/** A card pinned to the page: a border and a hard offset shadow, like the deck's. */
fun Modifier.pinned(radius: Dp = 18.dp, shadow: Color = Birbal.rule): Modifier = drawBehind {
    drawRoundRect(shadow, topLeft = Offset(0f, 3.dp.toPx()), size = size, cornerRadius = CornerRadius(radius.toPx()))
}.background(Birbal.card, RoundedCornerShape(radius)).border(BorderStroke(1.dp, Birbal.rule), RoundedCornerShape(radius))

// Material icon paths, so no icon library is needed.
private fun icon(name: String, path: String): ImageVector = ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
    .addPath(addPathNodes(path), fill = SolidColor(Color.Black)).build()

object Icons {
    val mic = icon("mic", "M12,14c1.66,0 2.99,-1.34 2.99,-3L15,5c0,-1.66 -1.34,-3 -3,-3S9,3.34 9,5v6c0,1.66 1.34,3 3,3zM17.3,11c0,3 -2.54,5.1 -5.3,5.1S6.7,14 6.7,11L5,11c0,3.41 2.72,6.23 6,6.72L11,21h2v-3.28c3.28,-0.48 6,-3.3 6,-6.72h-1.7z")
    val stop = icon("stop", "M6,6h12v12H6z")
    val play = icon("play", "M8,5v14l11,-7z")
    val plus = icon("plus", "M19,13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z")
    val list = icon("list", "M3,13h2v-2H3v2zm0,4h2v-2H3v2zm0,-8h2V7H3v2zm4,4h14v-2H7v2zm0,4h14v-2H7v2zM7,7v2h14V7H7z")
    val headphones = icon("headphones", "M12,1c-4.97,0 -9,4.03 -9,9v7c0,1.66 1.34,3 3,3h3v-8H5v-2c0,-3.87 3.13,-7 7,-7s7,3.13 7,7v2h-4v8h3c1.66,0 3,-1.34 3,-3v-7c0,-4.97 -4.03,-9 -9,-9z")
    val tune = icon("tune", "M3,17v2h6v-2H3zM3,5v2h10V5H3zm10,16v-2h8v-2h-8v-2h-2v6h2zM7,9v2H3v2h4v2h2V9H7zm14,4v-2H11v2h10zm-6,-4h2V7h4V5h-4V3h-2v6z")
    val speaker = icon("speaker", "M3,9v6h4l5,5V4L7,9H3zm13.5,3c0,-1.77 -1.02,-3.29 -2.5,-4.03v8.05c1.48,-0.73 2.5,-2.25 2.5,-4.02z")
    val muted = icon("muted", "M16.5,12c0,-1.77 -1.02,-3.29 -2.5,-4.03v2.21l2.45,2.45c0.03,-0.2 0.05,-0.41 0.05,-0.63zM19,12c0,0.94 -0.2,1.82 -0.54,2.64l1.51,1.51C20.63,14.91 21,13.5 21,12c0,-4.28 -2.99,-7.86 -7,-8.77v2.06c2.89,0.86 5,3.54 5,6.71zM4.27,3L3,4.27 7.73,9H3v6h4l5,5v-6.73l4.25,4.25c-0.67,0.52 -1.42,0.93 -2.25,1.18v2.06c1.38,-0.31 2.63,-0.95 3.69,-1.81L19.73,21 21,19.73l-9,-9L4.27,3zM12,4L9.91,6.09 12,8.18V4z")
    val send = icon("send", "M2.01,21L23,12 2.01,3 2,10l15,2 -15,2z")
}

/** BIRBAL with the rust square full stop. */
@Composable
fun Wordmark(size: Int = 28) {
    Row(verticalAlignment = Alignment.Bottom) {
        Text("BIRBAL", style = TextStyle(fontFamily = Birbal.poster, fontSize = size.sp, color = Birbal.ink, letterSpacing = 0.5.sp))
        Box(Modifier.padding(start = 2.dp, bottom = (size / 5).dp).size((size / 5).dp).background(Birbal.sindoor))
    }
}
