package app.birbal.speech

import app.birbal.Language

/**
 * The language picker's "Auto": what the screen starts in and what Android's recognizer
 * listens for. Android recognises one main language per phrase, so Auto gives it the most
 * likely one (the language last heard, else the phone's own) and the other Tier 1
 * languages as extras, for recognizers that can switch or detect.
 */
object AutoLanguage {
    /** Hindi (and Hinglish), English and Bengali: the languages the rules understand offline. */
    val TIER1_LOCALES = listOf("hi-IN", "en-IN", "bn-IN")

    data class Locales(val primary: String, val extras: List<String>)

    /**
     * The phone's own language as a Birbal language, like the web's browserLanguage():
     * Bengali and Hindi phones start in their language, a Tier 2 language in itself, and
     * English (or anything else) in Hinglish, the most common mix.
     */
    fun deviceLanguage(tags: List<String>, languages: List<Language>): String {
        for (tag in tags) {
            when (val base = tag.lowercase().substringBefore('-').substringBefore('_')) {
                "bn" -> return "bn"
                "hi" -> return "hi"
                "en" -> return "hi-Latn"
                else -> languages.firstOrNull { it.code == base && it.tier > 1 }?.let { return it.code }
            }
        }
        return "hi-Latn"
    }

    /** What to listen for. A picked language is listened for alone. */
    fun recognizerLocales(lang: String, heard: String?, device: String, localeOf: (String) -> String): Locales {
        if (lang != "auto") return Locales(localeOf(lang), emptyList())
        val primary = localeOf(heard ?: device)
        return Locales(primary, TIER1_LOCALES - primary)
    }
}
