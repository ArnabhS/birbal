package app.birbal.recording

import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class RecordingTextTest {
    private val langs = listOf("en", "hi-Latn", "hi", "bn")

    /** CLAUDE.md: never say audio stays on the phone without saying Scribe still hears the speech. */
    @Test fun the_kept_line_says_scribe_still_hears_the_speech_in_every_language() {
        for (lang in langs) assertTrue(lang, RecordingText.t(lang, "kept").contains("Scribe"))
    }

    @Test fun an_encoder_failure_is_explained_in_every_language() {
        val en = RecordingText.t("en", "reasonEncoder")
        assertNotEquals("reasonEncoder", en)
        for (lang in langs.drop(1)) assertNotEquals(lang, en, RecordingText.t(lang, "reasonEncoder"))
    }
}
