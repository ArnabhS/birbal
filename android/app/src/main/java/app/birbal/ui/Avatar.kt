package app.birbal.ui

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.StartOffset
import androidx.compose.animation.core.StartOffsetType
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.keyframes
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.vector.PathParser

enum class AvatarState { IDLE, LISTENING, WORKING, SPEAKING }

private fun path(d: String): Path = PathParser().parsePathString(d).toPath()

/** The web's BirbalAvatar.jsx paths (a 200-unit square), parsed once. */
private object Shapes {
    val shoulders = path("M14 204 C14 162 52 150 100 150 C148 150 186 162 186 204 Z")
    val collar = path("M80 150 L100 184 L120 150 Z")
    val plume = path("M100 38 C96 28 104 20 112 14")
    val turban = path("M63 84 C62 52 80 36 100 36 C120 36 138 52 137 84 C128 71 114 66 100 66 C86 66 72 71 63 84 Z")
    val fold = path("M68 66 C86 52 114 52 132 66")
    val band = path("M65 78 C84 66 116 66 135 78")
    val brows = path("M81 91 q9 -6 17 0 M102 91 q9 -6 17 0")
    val nose = path("M100 102 q-4 9 1 12")
    val smile = path("M91 124 Q100 130 109 124")
    val moustache = path("M100 114 C92 107 80 110 74 120 C82 121 92 120 100 117 C108 120 118 121 126 120 C120 110 108 107 100 114 Z")
}

/**
 * Birbal, drawn in the app's colours. He sits still and blinks, waves now and then while nothing is
 * going on, leans in while the user speaks, and his mouth moves while he speaks. The round frame
 * around him (the caller's clip) hides the hand until it comes up.
 */
@Composable
fun BirbalAvatar(state: AvatarState, modifier: Modifier = Modifier, wave: Boolean = true) {
    val t = rememberInfiniteTransition(label = "birbal")
    val bob by t.animateFloat(0f, 1f, infiniteRepeatable(tween(2250, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "bob")
    val nod by t.animateFloat(0f, 1f, infiniteRepeatable(tween(350, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "nod")
    val blink by t.animateFloat(0f, 0f, infiniteRepeatable(keyframes {
        durationMillis = 5000
        0f at 4700; 1f at 4850; 0f at 5000
    }), label = "blink")
    val talkY by t.animateFloat(0.15f, 1f, infiniteRepeatable(tween(320), RepeatMode.Reverse), label = "talkY")
    val talkX by t.animateFloat(0.75f, 1.1f, infiniteRepeatable(tween(500), RepeatMode.Reverse), label = "talkX")
    // The wave: every 10 s the hand comes up, waves three times and goes down; the first after 1.6 s.
    val lift by t.animateFloat(100f, 100f, infiniteRepeatable(keyframes {
        durationMillis = 10_000
        100f at 500 using FastOutSlowInEasing; 0f at 1300; 0f at 3600; 100f at 4500
    }, initialStartOffset = StartOffset(8400, StartOffsetType.FastForward)), label = "lift")
    val turn by t.animateFloat(0f, 0f, infiniteRepeatable(keyframes {
        durationMillis = 10_000
        0f at 1300; 16f at 1700; -12f at 2100; 16f at 2500; -12f at 2900; 8f at 3300; 0f at 3600
    }, initialStartOffset = StartOffset(8400, StartOffsetType.FastForward)), label = "turn")

    val waving = wave && state == AvatarState.IDLE
    val shapes = remember { Shapes }
    Canvas(modifier) {
        val k = size.minDimension / 200f
        scale(k, k, pivot = Offset.Zero) {
            if (waving) hand(lift, turn) else hand(100f, 0f)
            body(shapes)
            val (dy, angle) = when (state) {
                AvatarState.LISTENING -> -1f to 3f
                AvatarState.SPEAKING -> 1.5f * nod to 1.2f * nod
                else -> -1.5f * bob to -1f * bob
            }
            withTransform({ translate(0f, dy); rotate(angle, Offset(100f, 150f)) }) {
                head(shapes, eyeScale = 1f - 0.9f * blink, speaking = state == AvatarState.SPEAKING, talkX, talkY)
            }
        }
    }
}

private val ink = Birbal.ink
private val inkLine = { w: Float -> Stroke(w, cap = StrokeCap.Round, join = StrokeJoin.Round) }

private fun DrawScope.filledOutlined(p: Path, fill: Color, w: Float) {
    drawPath(p, fill)
    drawPath(p, ink, style = inkLine(w))
}

private fun DrawScope.circle(cx: Float, cy: Float, r: Float, fill: Color, stroke: Float? = null, alpha: Float = 1f) {
    drawCircle(fill, r, Offset(cx, cy), alpha = alpha)
    stroke?.let { drawCircle(ink, r, Offset(cx, cy), style = Stroke(it)) }
}

private fun DrawScope.oval(cx: Float, cy: Float, rx: Float, ry: Float, fill: Color, stroke: Float? = null) {
    drawOval(fill, Offset(cx - rx, cy - ry), Size(rx * 2, ry * 2))
    stroke?.let { drawOval(ink, Offset(cx - rx, cy - ry), Size(rx * 2, ry * 2), style = Stroke(it)) }
}

private fun DrawScope.finger(x: Float, y: Float, w: Float, h: Float, deg: Float, pivot: Offset) {
    rotate(deg, pivot) {
        drawRoundRect(Birbal.skin, Offset(x, y), Size(w, h), CornerRadius(3f))
        drawRoundRect(ink, Offset(x, y), Size(w, h), CornerRadius(3f), style = Stroke(2.5f, join = StrokeJoin.Round))
    }
}

/** The waving hand: comes up from the bottom corner, turning about the wrist. */
private fun DrawScope.hand(lift: Float, turn: Float) {
    translate(0f, lift) {
        rotate(turn, Offset(156f, 140f)) {
            drawRoundRect(ink, Offset(146f, 124f), Size(20f, 90f), CornerRadius(10f))
            drawRect(Birbal.haldi, Offset(146f, 124f), Size(20f, 7f))
            finger(147f, 95f, 6f, 18f, -10f, Offset(150f, 113f))
            finger(154f, 92f, 6f, 20f, 0f, Offset(157f, 112f))
            finger(161f, 94f, 6f, 18f, 8f, Offset(164f, 112f))
            oval(156f, 118f, 12f, 11f, Birbal.skin, 2.5f)
            rotate(-30f, Offset(143f, 119f)) { oval(143f, 119f, 4.5f, 7f, Birbal.skin, 2.5f) }
        }
    }
}

private fun DrawScope.body(s: Shapes) {
    drawPath(s.shoulders, ink)
    drawPath(s.collar, Birbal.card)
    drawLine(Birbal.haldi, Offset(100f, 184f), Offset(100f, 204f), 3f)
    circle(100f, 176f, 2.6f, Birbal.haldi)
    drawRoundRect(Birbal.skin, Offset(88f, 124f), Size(24f, 30f), CornerRadius(9f))
    drawRoundRect(ink, Offset(88f, 124f), Size(24f, 30f), CornerRadius(9f), style = Stroke(3f))
}

private fun DrawScope.head(s: Shapes, eyeScale: Float, speaking: Boolean, talkX: Float, talkY: Float) {
    circle(66f, 101f, 6.5f, Birbal.skin, 3f)
    circle(134f, 101f, 6.5f, Birbal.skin, 3f)
    oval(100f, 98f, 34f, 38f, Birbal.skin, 3f)
    circle(82f, 110f, 6f, Birbal.sindoor, alpha = 0.16f)
    circle(118f, 110f, 6f, Birbal.sindoor, alpha = 0.16f)

    // The turban: rust wrap, haldi band and a small plume.
    drawPath(s.plume, ink, style = inkLine(3f))
    circle(113f, 13f, 4f, Birbal.haldi, 2.5f)
    filledOutlined(s.turban, Birbal.sindoor, 3f)
    drawPath(s.fold, ink.copy(alpha = 0.55f), style = inkLine(2f))
    drawPath(s.band, Birbal.haldi, style = inkLine(5f))
    circle(100f, 69f, 4.5f, Birbal.haldi, 2.5f)

    drawPath(s.brows, ink, style = inkLine(3f))
    scale(1f, eyeScale, Offset(90f, 100f)) { oval(90f, 100f, 3.4f, 4.2f, ink) }
    scale(1f, eyeScale, Offset(110f, 100f)) { oval(110f, 100f, 3.4f, 4.2f, ink) }
    drawPath(s.nose, ink.copy(alpha = 0.55f), style = inkLine(2f))

    // The mouth: a smile when still, an opening shape while he speaks.
    if (speaking) {
        scale(talkX, talkY, Offset(100f, 126f)) { oval(100f, 126f, 8f, 6f, Birbal.ledger, 2.5f) }
    } else {
        drawPath(s.smile, ink, style = inkLine(3f))
    }
    drawPath(s.moustache, ink)
    drawPath(s.moustache, ink, style = inkLine(2f))
}
