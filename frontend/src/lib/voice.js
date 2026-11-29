// The whisper voice from ElevenLabs (used when the server has an ElevenLabs key).
// Our backend streams the audio from /api/tts; the browser starts playing as the
// first bytes arrive. On any failure the caller falls back to the browser voice.

const START_TIMEOUT_MS = 4000;

let current = null;

/**
 * Speak a whisper with the ElevenLabs voice. `speakId` is the single-use ticket the
 * server sent with the whisper (it only speaks its own whispers). Resolves
 * { startedAt } when playback ends; rejects if it never starts, so the caller can
 * use the browser voice.
 */
export function speakCloud(speakId) {
  stopCloud();
  return new Promise((resolve, reject) => {
    const audio = new Audio(`/api/tts?id=${encodeURIComponent(speakId)}`);
    current = audio;
    let startedAt = null;
    const startGuard = setTimeout(() => {
      if (startedAt === null) fail(new Error("tts did not start"));
    }, START_TIMEOUT_MS);
    function fail(err) {
      clearTimeout(startGuard);
      audio.pause();
      if (startedAt === null) reject(err);
      else resolve({ startedAt });
    }
    audio.onplaying = () => {
      if (startedAt === null) startedAt = performance.now();
      clearTimeout(startGuard);
    };
    audio.onended = () => {
      clearTimeout(startGuard);
      resolve({ startedAt });
    };
    audio.onerror = () => fail(new Error("tts error"));
    audio.play().catch(fail);
  });
}

/** Pause and resume what is playing (the demo's pause button). */
export function pauseCloud() {
  current?.pause();
}

export function resumeCloud() {
  current?.play().catch(() => {});
}

export function stopCloud() {
  if (current) {
    current.pause();
    current.onended?.();
    current = null;
  }
}
