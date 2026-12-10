package app.birbal

import org.json.JSONObject

/** A language in the picker. `locale` is for speech recognition and the phone's voice. */
data class Language(val code: String, val label: String, val locale: String, val tier: Int)

/**
 * The UI strings, the same file the web app uses (assets/i18n.json, made from
 * frontend/src/lib/i18n.js by android/scripts/sync_i18n.mjs). Missing keys fall back to English.
 */
class Strings(json: String) {
    private val tables: Map<String, Map<String, String>>
    val languages: List<Language>

    init {
        val root = JSONObject(json)
        val strings = root.getJSONObject("strings")
        tables = strings.keys().asSequence().associateWith { lang ->
            val table = strings.getJSONObject(lang)
            table.keys().asSequence().associateWith { table.optString(it) }
        }
        val list = root.getJSONArray("languages")
        languages = (0 until list.length()).map { i ->
            val l = list.getJSONObject(i)
            Language(l.getString("code"), l.getString("label"), l.getString("locale"), l.getInt("tier"))
        }
    }

    fun t(lang: String, key: String): String = tables[lang]?.get(key) ?: tables["en"]?.get(key) ?: key

    /** The small English line under main actions, when the screen isn't in English. */
    fun en(lang: String, key: String): String =
        if (lang == "en" || tables[lang] == null) "" else tables["en"]?.get(key) ?: ""

    fun language(code: String): Language = languages.firstOrNull { it.code == code } ?: languages.first()
}
