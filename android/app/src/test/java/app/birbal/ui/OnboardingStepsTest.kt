package app.birbal.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class OnboardingStepsTest {
    @Test
    fun theWalkThroughEndsReadyWithEarbudsBeforeIt() {
        assertEquals(listOf("welcome", "language", "how", "honest", "mic", "earbuds", "ready"), onboardingSteps(micDenied = false))
    }

    @Test
    fun aRefusedMicAddsTheHelpStepRightAfterIt() {
        assertEquals(listOf("welcome", "language", "how", "honest", "mic", "blocked", "earbuds", "ready"), onboardingSteps(micDenied = true))
    }

    @Test
    fun theStepIndexNeverRunsPastTheEnd() {
        assertEquals("ready", stepAt(onboardingSteps(micDenied = false), 99))
        assertEquals("welcome", stepAt(onboardingSteps(micDenied = false), -1))
    }
}
