package app.birbal.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.birbal.R

// The web app's look (frontend/tailwind.config.js and index.css): cream paper with a fine grid,
// navy condensed type, a rust full stop, haldi bars, tracked mono labels, italic serif voices.
// All text pairs pass WCAG AA.
object Birbal {
    val ink = Color(0xFF22285A)
    val inkSoft = Color(0xFF565C7E)
    val paper = Color(0xFFF3EEE3)
    val grid = Color(0xFFE4DDCC)
    val rule = Color(0xFFD9D1BE)
    val sindoor = Color(0xFFB9423A)
    val ledger = Color(0xFF8E2F28)
    val haldi = Color(0xFFE6B04B)
    val haldiSoft = Color(0xFFFBEFD3)
    val haldiEdge = Color(0xFFE8D3A0)
    val bank = Color(0xFF2E7A4E)
    val card = Color(0xFFFCFAF5)
    val edge = Color(0xFFE2DACA)
    val edgeInk = Color(0xFF11173A)
    val tabIdle = Color(0xFF9AA0C0)
    val skin = Color(0xFFEBCB9A)

    val poster = FontFamily(Font(R.font.anton))
    val serif = FontFamily(Font(R.font.instrument_serif_italic, FontWeight.Normal, FontStyle.Italic))
    val mono = FontFamily(Font(R.font.jetbrains_mono))
    val body = FontFamily(Font(R.font.hind_regular), Font(R.font.hind_semibold, FontWeight.SemiBold))

    /** Small tracked upper-case labels ("IS DEAL MEIN"); callers pass the text upper-cased. */
    val label = TextStyle(fontFamily = mono, fontSize = 11.sp, fontWeight = FontWeight.Medium, letterSpacing = 2.sp, color = inkSoft)
    val said = TextStyle(fontFamily = serif, fontStyle = FontStyle.Italic, fontSize = 20.sp, color = ink)
    val text = TextStyle(fontFamily = body, fontSize = 16.sp, color = ink)
    val strong = TextStyle(fontFamily = body, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = ink)

    fun poster(size: Int, colour: Color = ink, lineHeight: Int? = null) =
        TextStyle(fontFamily = poster, fontSize = size.sp, color = colour, lineHeight = (lineHeight ?: (size * 0.98).toInt()).sp)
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

/** The app screen: cream paper with a fine, veiled 32 dp graph grid (the web's `.app-bg`). */
fun Modifier.appBackground(): Modifier = background(Birbal.paper).drawBehind {
    val step = 32.dp.toPx()
    val line = Birbal.rule.copy(alpha = 0.16f)
    var x = 0f
    while (x < size.width) { drawLine(line, Offset(x, 0f), Offset(x, size.height), 1f); x += step }
    var y = 0f
    while (y < size.height) { drawLine(line, Offset(0f, y), Offset(size.width, y), 1f); y += step }
}

/** A solid lower edge under a rounded shape, like the web's `shadow-edge` (3 dp) and `shadow-edge-ink` (4 dp). */
fun Modifier.edge(radius: Dp, colour: Color = Birbal.edge, depth: Dp = 3.dp): Modifier = drawBehind {
    drawRoundRect(colour, topLeft = Offset(0f, depth.toPx()), size = size, cornerRadius = CornerRadius(radius.toPx()))
}

/** A card on the page: card colour, a hairline border and a solid lower edge (the web's `.pinned`). */
fun Modifier.pinned(radius: Dp = 18.dp, shadow: Color = Birbal.edge): Modifier = edge(radius, shadow)
    .background(Birbal.card, RoundedCornerShape(radius)).border(BorderStroke(1.dp, Birbal.rule.copy(alpha = 0.6f)), RoundedCornerShape(radius))

/** The haldi "ask" surface: a question card or a notice. */
fun Modifier.haldiCard(radius: Dp = 18.dp): Modifier = edge(radius, Birbal.haldiEdge)
    .background(Birbal.haldiSoft, RoundedCornerShape(radius)).border(BorderStroke(1.dp, Birbal.haldi.copy(alpha = 0.6f)), RoundedCornerShape(radius))

// Lucide icons (the web app's set), drawn as 1.8-stroke paths on a 24 grid, so no icon library is needed.
private fun lucide(name: String, vararg paths: String): ImageVector {
    val b = ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
    paths.forEach {
        b.addPath(addPathNodes(it), fill = null, stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f,
            strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round)
    }
    return b.build()
}

private fun filled(name: String, path: String): ImageVector = ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f)
    .addPath(addPathNodes(path), fill = SolidColor(Color.Black)).build()

private const val CIRCLE = "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0"

object Icons {
    val mic = lucide("mic", "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z", "M19 10v2a7 7 0 0 1-14 0v-2", "M12 19v3")
    val micOff = lucide("mic-off", "M2 2l20 20", "M18.89 13.23A7.12 7.12 0 0 0 19 12v-2", "M5 10v2a7 7 0 0 0 12 5",
        "M15 9.34V5a3 3 0 0 0-5.68-1.33", "M9 9v3a3 3 0 0 0 5.12 2.12", "M12 19v3")
    val speaker = lucide("volume", "M11 4.7a.7.7 0 0 0-1.2-.5L6.41 7.59A1.4 1.4 0 0 1 5.42 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.42a1.4 1.4 0 0 1 1 .41l3.38 3.39a.7.7 0 0 0 1.2-.5z",
        "M16 9a5 5 0 0 1 0 6", "M19.36 18.36a9 9 0 0 0 0-12.73")
    val muted = lucide("volume-x", "M11 4.7a.7.7 0 0 0-1.2-.5L6.41 7.59A1.4 1.4 0 0 1 5.42 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.42a1.4 1.4 0 0 1 1 .41l3.38 3.39a.7.7 0 0 0 1.2-.5z",
        "M22 9l-6 6", "M16 9l6 6")
    val info = lucide("info", CIRCLE, "M12 16v-4", "M12 8h.01")
    val chevronDown = lucide("chevron-down", "M6 9l6 6 6-6")
    val chevronLeft = lucide("chevron-left", "M15 18l-6-6 6-6")
    val chevronRight = lucide("chevron-right", "M9 18l6-6-6-6")
    val plus = lucide("plus", "M5 12h14", "M12 5v14")
    val book = lucide("book-open-text", "M12 7v14", "M16 12h2", "M16 8h2", "M6 12h2", "M6 8h2",
        "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z")
    val circlePlay = lucide("circle-play", CIRCLE, "M10 8l6 4-6 4z")
    val grid = lucide("layout-grid", "M4 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z",
        "M15 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z",
        "M15 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z",
        "M4 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1z")
    val pause = lucide("pause", "M15 4h2a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z",
        "M7 4h2a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z")
    val resume = lucide("play", "M6 3l14 9-14 9z")
    val stop = lucide("square", "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z")
    val receipt = lucide("receipt-text", "M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z", "M14 8H8", "M16 12H8", "M13 16H8")
    val check = lucide("check", "M20 6L9 17l-5-5")
    val arrowUp = lucide("arrow-up", "M5 12l7-7 7 7", "M12 19V5")
    val arrowDown = lucide("arrow-down", "M12 5v14", "M19 12l-7 7-7-7")
    val close = lucide("x", "M18 6L6 18", "M6 6l12 12")
    val playSolid = filled("play-solid", "M8 5v14l11-7z")
    /** The onboarding's pair of earbuds (the web's own drawing, on a 64 grid). */
    val earbuds: ImageVector = ImageVector.Builder("earbuds", 64.dp, 64.dp, 64f, 64f).addPath(addPathNodes(
        "M20 8c-6 0-10 5-10 11 0 5 3 9 7 10v19a3 3 0 0 0 6 0V29c4-1 7-5 7-10 0-6-4-11-10-11Zm24 0c-6 0-10 5-10 11 0 5 3 9 7 10v19a3 3 0 0 0 6 0V29c4-1 7-5 7-10 0-6-4-11-10-11Z"),
        fill = SolidColor(Color.Black)).build()
}

/** BIRBAL with the rust square full stop. */
@Composable
fun Wordmark(size: Int = 28) {
    // The rust square sits on the text's baseline, like the full stop in the deck.
    Row {
        Text("BIRBAL", style = Birbal.poster(size).copy(letterSpacing = 0.2.sp), modifier = Modifier.alignByBaseline())
        Box(Modifier.alignBy { it.measuredHeight }.padding(start = (size / 16).dp).size((size / 5).dp).background(Birbal.sindoor))
    }
}

/** The navy pill button (`.btn-primary`), with an optional small second line. */
@Composable
fun PrimaryButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, small: String? = null,
                  colour: Color = Birbal.ink, onClick: () -> Unit) {
    Column(
        modifier.alpha(if (enabled) 1f else 0.5f).edge(28.dp, if (colour == Birbal.ink) Birbal.edgeInk else colour.copy(alpha = 0.7f), 4.dp)
            .clip(RoundedCornerShape(28.dp)).background(colour)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .defaultMinSize(minHeight = 48.dp).padding(horizontal = 20.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center,
    ) {
        Text(text, style = Birbal.strong.copy(color = Birbal.paper, textAlign = TextAlign.Center))
        small?.let { Text(it, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.paper.copy(alpha = 0.7f), textAlign = TextAlign.Center)) }
    }
}

/** The outlined pill button (`.btn-quiet`), with an optional small second line. */
@Composable
fun QuietButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, small: String? = null,
                icon: ImageVector? = null, onClick: () -> Unit) {
    Row(
        modifier.alpha(if (enabled) 1f else 0.5f).clip(RoundedCornerShape(28.dp)).background(Birbal.card.copy(alpha = 0.7f))
            .border(1.5.dp, Birbal.ink, RoundedCornerShape(28.dp))
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .defaultMinSize(minHeight = 44.dp).padding(horizontal = 18.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center,
    ) {
        icon?.let { Icon(it, null, tint = Birbal.ink, modifier = Modifier.padding(end = 8.dp).size(16.dp)) }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(text, style = Birbal.strong.copy(fontSize = 14.sp, textAlign = TextAlign.Center))
            small?.let { Text(it, style = Birbal.text.copy(fontSize = 11.sp, color = Birbal.inkSoft, textAlign = TextAlign.Center)) }
        }
    }
}

/** A round 40 dp icon button with a navy ring, as in the web header. */
@Composable
fun RingButton(icon: ImageVector, description: String, enabled: Boolean = true, onClick: () -> Unit) {
    Box(
        Modifier.size(40.dp).alpha(if (enabled) 1f else 0.5f).clip(CircleShape).border(1.5.dp, Birbal.ink, CircleShape)
            .clickable(enabled = enabled, role = Role.Button, onClickLabel = description, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { Icon(icon, description, tint = Birbal.ink, modifier = Modifier.size(18.dp)) }
}
