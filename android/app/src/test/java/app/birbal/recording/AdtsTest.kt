package app.birbal.recording

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test

class AdtsTest {
    @Test fun header_for_a_100_byte_frame() {
        val expected = intArrayOf(0xFF, 0xF1, 0x60, 0x40, 0x0D, 0x7F, 0xFC).map { it.toByte() }.toByteArray()
        assertArrayEquals(expected, adtsHeader(100))
    }

    @Test fun header_carries_the_full_frame_length() {
        val h = adtsHeader(8184) // the largest: 8191 with the header
        val length = ((h[3].toInt() and 0x03) shl 11) or ((h[4].toInt() and 0xFF) shl 3) or ((h[5].toInt() and 0xE0) ushr 5)
        assertEquals(8191, length)
    }

    @Test(expected = IllegalArgumentException::class) fun too_long_frame_refused() {
        adtsHeader(8185)
    }
}
