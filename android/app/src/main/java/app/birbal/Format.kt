package app.birbal

import org.json.JSONObject
import java.text.Normalizer
import kotlin.math.roundToLong

/** Indian digit grouping: 120000 -> "1,20,000". */
fun groupIndian(n: Long): String {
    val neg = n < 0
    val s = kotlin.math.abs(n).toString()
    if (s.length <= 3) return (if (neg) "-" else "") + s
    val last3 = s.takeLast(3)
    val rest = s.dropLast(3).reversed().chunked(2).joinToString(",").reversed()
    return (if (neg) "-" else "") + "$rest,$last3"
}

fun inr(n: Double): String = "₹" + groupIndian(n.roundToLong())

fun num(x: Double): String = if (x == Math.floor(x) && !x.isInfinite()) x.toLong().toString()
else ((x * 10).roundToLong() / 10.0).toString()

fun formatPct(x: Double): String = if (x >= 10) groupIndian(x.roundToLong()) else num(x)

/** 840 -> "840 ms", 1530 -> "1.5 s" */
fun duration(ms: Long): String = if (ms < 1000) "${ms.coerceAtLeast(1)} ms" else String.format(java.util.Locale.US, "%.1f s", ms / 1000.0)

/** A term's value shown by its unit (mirror of the web's termValue). */
fun termValue(value: Any?, unit: String?, currency: String?): String {
    if (unit == "text" || value !is Number) return value.toString()
    val v = value.toDouble()
    return when (unit) {
        "rupees" -> inr(v)
        "money" -> listOfNotNull(currency, java.text.NumberFormat.getNumberInstance(java.util.Locale.US)
            .apply { maximumFractionDigits = 2 }.format(v)).joinToString(" ")
        else -> {
            val n = if (v == Math.floor(v)) groupIndian(v.toLong()) else ((v * 100).roundToLong() / 100.0).toString()
            if (unit == "percent") "$n%" else n
        }
    }
}

private val LOAN_WORDS = setOf("loan", "karz", "karza", "qarz", "qarza", "कर्ज", "ऋण", "लोन", "ঋণ", "লোন", "কর্জ")

/** Mirror of the backend's is_loan_kind: no kind, or any word of it is a loan word. */
fun isLoanKind(kind: String?): Boolean {
    val words = Normalizer.normalize(kind ?: "", Normalizer.Form.NFC).lowercase()
        .replace(Regex("[\\u093C\\u09BC]"), "")
        .split(Regex("[^\\p{L}\\p{M}\\p{N}_]+")).filter { it.isNotEmpty() }
    return words.isEmpty() || words.any { it in LOAN_WORDS }
}

private val DIGITS = "०१२३४५६७८९".mapIndexed { i, c -> c to ('0' + i) }.toMap() +
    "০১২৩৪৫৬৭৮৯".mapIndexed { i, c -> c to ('0' + i) }.toMap()

/** Mirror of backend normalize(), per word, for underlining money words the server highlighted. */
fun normWord(word: String): String {
    var w = Normalizer.normalize(word, Normalizer.Form.NFC).map { DIGITS[it] ?: it }.joinToString("").lowercase()
    w = Normalizer.normalize(Normalizer.normalize(w, Normalizer.Form.NFD).replace(Regex("[\\u0300-\\u036f]"), ""), Normalizer.Form.NFC)
    w = w.replace(Regex("[\\u093C\\u09BC]"), "").replace('ँ', 'ं')
    w = w.replace(Regex("(\\d),(?=\\d)"), "$1")
    return w.replace(Regex("^[^\\p{L}\\p{M}\\p{N}₹%]+|[^\\p{L}\\p{M}\\p{N}₹%]+$"), "")
}

/** One column of the deal sheet: Amount / Interest (or Instalment) / Time. */
data class Slot(val label: String, val value: String? = null, val extra: String? = null, val missing: Boolean = false)

private fun JSONObject.dbl(key: String): Double? = if (has(key) && !isNull(key)) optDouble(key).takeUnless { it.isNaN() } else null

/** The three columns of the deal sheet, filled from the deal the server sent (mirror of Live.jsx slots). */
fun slots(deal: JSONObject, s: Strings, lang: String): List<Slot> {
    val principal = deal.dbl("principal")
    val perGram = deal.dbl("price_per_gram")
    val amount = when {
        principal != null -> Slot(s.t(lang, "slotAmount"), inr(principal))
        perGram != null -> Slot(s.t(lang, "slotAmount"), "${inr(perGram)}/g", missing = true)
        else -> Slot(s.t(lang, "slotAmount"))
    }
    val rate = deal.dbl("rate_value")
    val instalment = deal.dbl("instalment")
    val middle = if (instalment != null && rate == null) {
        val period = mapOf("month" to "perMonth", "week" to "perWeek", "day" to "perDay")[deal.optString("instalment_period")]
        Slot(s.t(lang, "slotInstalment"), inr(instalment), period?.let { s.t(lang, it) }, missing = period == null)
    } else if (rate != null) {
        val perHundred = deal.optString("rate_basis") == "per_hundred"
        val periods = mapOf("month" to "perMonth", "quarter" to "perQuarter", "half_year" to "perHalfYear",
            "year" to "perYear", "week" to "perWeek", "day" to "perDay")
        val period = periods[deal.optString("rate_period")]
        val extra = listOfNotNull(if (perHundred) s.t(lang, "perHundred") else null, period?.let { s.t(lang, it) })
            .joinToString(" ").ifEmpty { null }
        Slot(s.t(lang, "slotRate"), num(rate) + if (perHundred) "" else "%", extra, missing = period == null)
    } else Slot(s.t(lang, "slotRate"))
    val count = deal.dbl("instalment_count")
    val months = deal.dbl("duration_months")
    val time = when {
        count != null && instalment != null -> Slot(s.t(lang, "slotTime"), num(count), s.t(lang, "timesWord"))
        months != null -> Slot(s.t(lang, "slotTime"), num(months), s.t(lang, "monthsWord"))
        else -> Slot(s.t(lang, "slotTime"))
    }
    return listOf(amount, middle, time)
}

/** A named term of a deal that isn't a plain loan (or a term the loan fields don't cover). */
data class TermRow(val label: String, val value: String?, val unclear: Boolean, val unverified: Boolean)

fun termRows(deal: JSONObject): List<TermRow> {
    val unclearArr = deal.optJSONArray("unclear")
    val unclear = (0 until (unclearArr?.length() ?: 0)).mapNotNull { unclearArr?.optJSONObject(it)?.optString("term") }.toSet()
    val terms = deal.optJSONArray("terms") ?: return emptyList()
    val rows = (0 until terms.length()).map { i ->
        val t = terms.getJSONObject(i)
        TermRow(t.optString("label", t.optString("name")), termValue(t.opt("value"), t.optString("unit"), t.optString("currency").ifEmpty { null }),
            t.optString("name") in unclear, t.optBoolean("unverified"))
    }
    val named = (0 until terms.length()).map { terms.getJSONObject(it).optString("name") }.toSet()
    return rows + (unclear - named).map { TermRow(it.replace('_', ' '), null, unclear = true, unverified = false) }
}

/** Does the deal sheet have anything to show yet? */
fun hasTerms(deal: JSONObject): Boolean =
    listOf("principal", "rate_value", "instalment", "price_per_gram", "total_repayable").any { deal.has(it) } ||
        (deal.optJSONArray("terms")?.length() ?: 0) > 0 || (deal.optJSONArray("unclear")?.length() ?: 0) > 0

/** A string field, with JSON null as "" (org.json's optString turns null into "null"). */
fun JSONObject.text(key: String): String = if (!has(key) || isNull(key)) "" else optString(key)
