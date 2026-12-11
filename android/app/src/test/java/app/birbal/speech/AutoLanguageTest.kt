package app.birbal.speech

import app.birbal.Language
import org.junit.Assert.assertEquals
import org.junit.Test

class AutoLanguageTest {
    private val languages = listOf(
        Language("auto", "Auto", "hi-IN", 1), Language("hi-Latn", "Hinglish", "hi-IN", 1),
        Language("hi", "Hindi", "hi-IN", 1), Language("en", "English", "en-IN", 1),
        Language("bn", "Bengali", "bn-IN", 1), Language("ta", "Tamil", "ta-IN", 2),
    )
    private val localeOf = { code: String -> (languages.firstOrNull { it.code == code } ?: languages.first()).locale }

    @Test fun aBengaliPhoneStartsInBengali() =
        assertEquals("bn", AutoLanguage.deviceLanguage(listOf("bn-IN", "en-US"), languages))

    @Test fun aHindiPhoneStartsInHindi() = assertEquals("hi", AutoLanguage.deviceLanguage(listOf("hi_IN"), languages))

    @Test fun anEnglishPhoneStartsInHinglish() =
        assertEquals("hi-Latn", AutoLanguage.deviceLanguage(listOf("en-IN"), languages))

    @Test fun aTierTwoPhoneStartsInItsLanguage() =
        assertEquals("ta", AutoLanguage.deviceLanguage(listOf("ta-IN"), languages))

    @Test fun anUnknownPhoneStartsInHinglish() =
        assertEquals("hi-Latn", AutoLanguage.deviceLanguage(listOf("fr-FR"), languages))

    @Test fun autoOnABengaliPhoneListensForBengaliFirst() = assertEquals(
        AutoLanguage.Locales("bn-IN", listOf("hi-IN", "en-IN")),
        AutoLanguage.recognizerLocales("auto", null, "bn", localeOf))

    @Test fun autoFollowsTheLanguageLastHeard() = assertEquals(
        AutoLanguage.Locales("en-IN", listOf("hi-IN", "bn-IN")),
        AutoLanguage.recognizerLocales("auto", "en", "hi-Latn", localeOf))

    @Test fun aPickedLanguageIsListenedForAlone() = assertEquals(
        AutoLanguage.Locales("bn-IN", emptyList<String>()),
        AutoLanguage.recognizerLocales("bn", "en", "hi-Latn", localeOf))
}
