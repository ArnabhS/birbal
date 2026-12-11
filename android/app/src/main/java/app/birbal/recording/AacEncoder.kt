package app.birbal.recording

import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import java.io.ByteArrayOutputStream

private const val ADTS_HEADER = 7
private const val MAX_FRAME = 8191 // 13 bits of frame length, header included

/**
 * The 7-byte ADTS header before each AAC frame, so the bytes play as an `.aac` file on any phone:
 * MPEG-4, AAC-LC, 16,000 Hz (sampling index 8), one channel, no CRC, one frame.
 */
fun adtsHeader(payloadBytes: Int): ByteArray {
    val length = payloadBytes + ADTS_HEADER
    require(payloadBytes >= 0 && length <= MAX_FRAME) { "AAC frame too long" }
    val profile = 1 // AAC-LC (object type 2, stored minus one)
    val rateIndex = 8 // 16,000 Hz
    val channels = 1
    return byteArrayOf(
        0xFF.toByte(),
        0xF1.toByte(),
        ((profile shl 6) or (rateIndex shl 2) or (channels shr 2)).toByte(),
        (((channels and 3) shl 6) or (length shr 11)).toByte(),
        ((length shr 3) and 0xFF).toByte(),
        (((length and 7) shl 5) or 0x1F).toByte(),
        0xFC.toByte(),
    )
}

/** AAC-LC at 32 kbps through the phone's own encoder. Used from one thread only (the recorder's). */
class MediaCodecAac : AudioEncoder {
    private val codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_AUDIO_AAC).apply {
        val format = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, Recorder.SAMPLE_RATE, 1).apply {
            setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC)
            setInteger(MediaFormat.KEY_BIT_RATE, 32_000)
            setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, 16_384)
        }
        configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        start()
    }
    private val info = MediaCodec.BufferInfo()
    private var samples = 0L

    override fun encode(pcm: ShortArray): ByteArray {
        val bytes = ByteArray(pcm.size * 2)
        for (i in pcm.indices) {
            bytes[2 * i] = (pcm[i].toInt() and 0xFF).toByte()
            bytes[2 * i + 1] = (pcm[i].toInt() shr 8).toByte()
        }
        val out = ByteArrayOutputStream()
        var offset = 0
        while (offset < bytes.size) {
            val index = codec.dequeueInputBuffer(10_000)
            if (index < 0) {
                drain(out, untilEnd = false)
                continue
            }
            val buffer = codec.getInputBuffer(index)!!
            buffer.clear()
            val n = minOf(buffer.remaining(), bytes.size - offset)
            buffer.put(bytes, offset, n)
            codec.queueInputBuffer(index, 0, n, samples * 1_000_000 / Recorder.SAMPLE_RATE, 0)
            samples += n / 2
            offset += n
        }
        drain(out, untilEnd = false)
        return out.toByteArray()
    }

    override fun finish(): ByteArray {
        val out = ByteArrayOutputStream()
        var index = codec.dequeueInputBuffer(10_000)
        while (index < 0) {
            drain(out, untilEnd = false)
            index = codec.dequeueInputBuffer(10_000)
        }
        codec.queueInputBuffer(index, 0, 0, samples * 1_000_000 / Recorder.SAMPLE_RATE, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
        drain(out, untilEnd = true)
        return out.toByteArray()
    }

    override fun release() {
        runCatching { codec.stop() }
        codec.release()
    }

    /** Appends every encoded frame ready now (or, at the end, every one left), each with its header. */
    private fun drain(out: ByteArrayOutputStream, untilEnd: Boolean) {
        var waits = 0
        while (true) {
            val index = codec.dequeueOutputBuffer(info, if (untilEnd) 10_000 else 0)
            when {
                index == MediaCodec.INFO_TRY_AGAIN_LATER -> if (!untilEnd || ++waits > 200) return
                index < 0 -> Unit // the output format: nothing to write
                else -> {
                    val config = info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
                    if (!config && info.size > 0) {
                        val frame = ByteArray(info.size)
                        codec.getOutputBuffer(index)!!.apply { position(info.offset); get(frame) }
                        out.write(adtsHeader(frame.size))
                        out.write(frame)
                    }
                    codec.releaseOutputBuffer(index, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) return
                }
            }
        }
    }
}
