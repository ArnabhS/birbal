# Speaker Diarization Trial Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure whether ElevenLabs Scribe realtime diarization can tell the user from the other side, and, behind an off-by-default flag, label each phrase `user`, `other` or unknown.

**Architecture:**
- **Labels in the browser.** With `ELEVENLABS_DIARIZE=1`, `/api/config` says so, and `scribe_stt.js` opens the realtime connection with diarization on. It reads the `speaker_id` of each final word.
- **Mapping labels to people.** A pure module, `speakers.js`, maps the anonymous labels: the first label heard after Listen is the user. It handles `speakers_merged` and resets on reconnect. Each phrase goes to `/ws` with `speaker`.
- **Scoring.** A scoring script, run by the user with their key, streams the team's labelled recordings and prints accuracy.

**Tech Stack:** ElevenLabs Scribe realtime (`scribe_v3_live`) over WebSocket; Python `websockets` and `wave` (already installed); plain ES modules, tested with Node's built-in `node --test`.

**Spec:** `docs/ROUND3_PLAN.md` (stage 2). Provider docs: https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/diarization. Read it before Task 2, and check the parameter and message names it uses (`diarize`, `speaker_id`, `speakers_merged`, and whether words need `include_timestamps=true`).

## Global Constraints

- Off by default (`ELEVENLABS_DIARIZE` empty). The app behaves exactly as today when it's off, with or without keys.
- Speaker labels are never used for confirmations, payments or changes of terms. They are only shown, used as a hint to the AI, and used for warnings.
- No audio is written to disk or logs by the app. The scoring script reads committed recordings only (`demo/recordings/`, consented role-plays).
- Never run the scoring script with the user's key yourself: it spends ElevenLabs credits. The user runs it.
- No new dependencies. Frontend unit tests use `node --test` (Node 20 built-in).
- Commits are under the user's identity only, with no `Co-Authored-By` trailer.
- Python tests: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest -q`.
- Node tests: `docker run --rm -v "$PWD/frontend:/f" -w /f node:20.18.1-slim node --test src/lib/`.

## Review Focus

1. **The connection closes after quiet and the next phrase reconnects with fresh labels.** Expected: the map resets, and the first label after the reconnect is unknown, not assumed to be the user, until the AI or the turn structure fixes it. Test in Task 1.
2. **`speakers_merged` after a phrase was already labelled.** Expected: later phrases use the merged id. Already-sent phrases aren't relabelled. Test in Task 1.
3. **A phrase whose words have mixed speaker ids, or `null` ids.** Expected: the majority non-null id wins, and all-null means unknown (`null`). Test in Task 1.
4. **A client sending `speaker: "lender"` or a long string.** Expected: the server keeps only `user` or `other`, and anything else becomes `None`. Test in Task 3.
5. **The flag on with browser speech (no ElevenLabs key).** Expected: no speaker sent, no error. Test in Task 3.

---

### Task 1: Speaker map (pure module)

**Files:**
- Create: `frontend/src/lib/speakers.js`
- Test: `frontend/src/lib/speakers.test.js`

**Interfaces:**
- Produces:
  - `createSpeakerMap() -> { roles: Map<string, "user"|"other">, fresh: boolean }`
  - `phraseSpeaker(words: {speaker_id: string|null}[]) -> string|null`: the majority non-null id.
  - `roleFor(map, speakerId: string|null) -> "user"|"other"|null`:
    - On a map created with Listen (`fresh: true`), the first id becomes `"user"` and the next new id becomes `"other"`.
    - After `reset`, ids are unknown (`null`) until `assign` is called.
  - `assign(map, speakerId, role)`
  - `mergeSpeakers(map, fromId, toId)`
  - `resetOnReconnect(map)`: clears the ids and sets `fresh = false`.

- [ ] **Step 1: Write the failing tests**

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { createSpeakerMap, phraseSpeaker, roleFor, assign, mergeSpeakers, resetOnReconnect } from "./speakers.js";

test("first voice after Listen is the user, the next is the other side", () => {
  const m = createSpeakerMap();
  assert.equal(roleFor(m, "speaker_0"), "user");
  assert.equal(roleFor(m, "speaker_1"), "other");
  assert.equal(roleFor(m, "speaker_0"), "user");
});
test("majority id wins; all null is unknown", () => {
  assert.equal(phraseSpeaker([{ speaker_id: "speaker_1" }, { speaker_id: "speaker_1" }, { speaker_id: "speaker_0" }]), "speaker_1");
  assert.equal(phraseSpeaker([{ speaker_id: null }]), null);
});
test("a merge carries the role over", () => {
  const m = createSpeakerMap();
  roleFor(m, "speaker_0");
  mergeSpeakers(m, "speaker_2", "speaker_0");
  assert.equal(roleFor(m, "speaker_2"), "user");
});
test("after a reconnect, labels are unknown until assigned", () => {
  const m = createSpeakerMap();
  roleFor(m, "speaker_0");
  resetOnReconnect(m);
  assert.equal(roleFor(m, "speaker_0"), null);
  assign(m, "speaker_0", "other");
  assert.equal(roleFor(m, "speaker_0"), "other");
});
```

- [ ] **Step 2: Run them and check they fail**

Run: `docker run --rm -v "$PWD/frontend:/f" -w /f node:20.18.1-slim node --test src/lib/`
Expected: FAIL: the module isn't found.

- [ ] **Step 3: Implement `frontend/src/lib/speakers.js`** with the signatures above.

- [ ] **Step 4: Run them and check they pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/speakers.js frontend/src/lib/speakers.test.js
git commit -m "Speaker map: anonymous diarization labels to user and other side"
```

### Task 2: Ask Scribe for diarization and send the speaker with each phrase

**Files:**
- Modify: `frontend/src/lib/scribe_stt.js`:
  - `open()` (params, lines 36–40)
  - `handle()` (around line 70)
  - reconnect handling
- Modify: `frontend/src/App.jsx`:
  - `submitUtterance` sends `speaker` for live speech
  - the speaker map is created on Listen
- Modify: `frontend/src/components/Live.jsx`, `Conversation`: show a small role label (`t(lang, "you")` / the role word) when a phrase has one, and "?" when it's unknown and diarization is on

**Interfaces:**
- Consumes:
  - Task 1's module
  - `config.speech.diarize: boolean` (Task 3)
- Produces:
  - **Opening the connection:** when `diarize` is true, the params include `diarize: "true"`, plus `include_timestamps: "true"` if the docs say words need it.
  - **On a final transcript:** `onCommitted(text, words)` gets the word list, with `speaker_id`.
  - **On `speakers_merged`:** call `mergeSpeakers(map, from_speaker_id, to_speaker_id)`.
  - **On close or reconnect:** `resetOnReconnect(map)`.
  - **The utterance message:** `{"type": "utterance", ..., "speaker": "user"|"other"}`, with the field left out when unknown.

- [ ] **Step 1: Build and record the baseline**

Run: `docker compose build -q`. Expected: it builds.

- [ ] **Step 2: Implement the changes above**

When `diarize` is false, nothing changes: no new params and no `speaker` field.

- [ ] **Step 3: Build, and run the Node tests**

Run: `docker compose build -q && docker run --rm -v "$PWD/frontend:/f" -w /f node:20.18.1-slim node --test src/lib/`
Expected: it builds; the tests PASS.

- [ ] **Step 4: Commit**

```bash
git add frontend/src
git commit -m "Scribe: ask for speaker labels when diarization is on; send who spoke with each phrase"
```

### Task 3: Server side: flag, config, speaker field, AI hint

**Files:**
- Modify: `backend/main.py`:
  - `feature_config` (the `speech` block)
  - `parsed()` (line 619, the allowed fields)
  - `handle_message` (pass `speaker` on)
- Modify: `backend/agent.py`, `conversation()`: label each user turn with the speaker when known, e.g. `"(other side) Bees hazaar le lo"`. `session["history"]` entries carry the speaker.
- Modify: `.env.example`, `docker-compose.yml` (`${ELEVENLABS_DIARIZE:-}`), `render.yaml`, `tests/conftest.py` (`PROVIDER_VARS`)
- Test: `tests/test_speech_voice.py`, `tests/test_agent.py`

**Interfaces:**
- Produces:
  - `/api/config` → `speech.diarize: bool`, true only when `ELEVENLABS_DIARIZE == "1"` and Scribe is configured
  - `parsed()` keeps `speaker` only when it is `"user"` or `"other"`
  - `conversation(session, text, speaker: str | None = None)`

- [ ] **Step 1: Write the failing tests**

```python
def test_config_reports_diarization_only_with_scribe(eleven_env, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    assert TestClient(app).get("/api/config").json()["speech"]["diarize"] is False
    monkeypatch.setenv("ELEVENLABS_DIARIZE", "1")
    assert TestClient(app).get("/api/config").json()["speech"]["diarize"] is True

def test_speaker_field_is_kept_only_when_valid():
    assert main.clean_speaker("other") == "other" and main.clean_speaker("lender") is None
    assert main.clean_speaker("x" * 500) is None

def test_ai_sees_who_spoke():
    session = {"history": [("user", "(other side) Bees hazaar le lo")]}
    msgs = agent.conversation(session, "Mahine ka?", speaker="user")
    assert msgs[-1] == ("user", "(you) Mahine ka?")
```

Add `def clean_speaker(value) -> str | None` to `main.py` and use it in `parsed()`.

- [ ] **Step 2: Run them and check they fail**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" app pytest -q -k "diariz or speaker or who_spoke"`
Expected: FAIL.

- [ ] **Step 3: Implement**

- The labels the AI sees are English: "(you)" and "(other side)". The prompt isn't changed.
- Document `ELEVENLABS_DIARIZE` in `.env.example` with one line: "1 = label who spoke (trial); empty = off".

- [ ] **Step 4: Run the whole suite**

Run: the full pytest command. Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend tests .env.example docker-compose.yml render.yaml
git commit -m "Diarization flag: config, speaker on each phrase, the AI sees who spoke"
```

### Task 4: Recordings format and the scoring script

**Files:**
- Modify: `demo/recordings/README.md`: the format for recordings and labels
- Create: `scripts/diarize_trial.py`
- Test: `tests/test_diarize_trial.py` (scoring maths only, no network)

**Interfaces:**
- Produces:
  - **The recordings format:** each recording is `demo/recordings/<name>.wav` (16 kHz mono PCM) with `demo/recordings/<name>.speakers.json` = `[{"start": float, "end": float, "speaker": "user"|"other"}]`.
  - `score(segments: list[dict], words: list[dict]) -> dict`, in `scripts/diarize_trial.py`:
    - Each truth segment gets the majority `speaker_id` of the words whose time falls inside it.
    - Accuracy is computed two ways: `best_map` (the best assignment of ids to roles) and `first_voice` (the first id is the user, as the app does).
    - Short segments (under 1.5 s) and overlapping segments are scored separately.
    - Returns `{"segments": n, "best_map": float, "first_voice": float, "short": float, "overlap": float}`.
  - **The command:** `python scripts/diarize_trial.py <name>... [--app-like]`.
    - It streams each WAV to Scribe realtime with diarization on, using `ELEVENLABS_API_KEY` from the environment.
    - With `--app-like`, it sends only the audio inside truth segments and reconnects when a gap is over 20 s, as the app does.
    - It prints `score()` for each recording and in total.
    - It refuses to run without the key.

- [ ] **Step 1: Write the failing scoring test**

```python
from scripts.diarize_trial import score

def test_score_counts_right_segments_both_ways():
    segs = [{"start": 0, "end": 2, "speaker": "user"}, {"start": 2, "end": 3, "speaker": "other"}]
    words = [{"start": 0.5, "end": 0.9, "speaker_id": "speaker_1"}, {"start": 1.0, "end": 1.5, "speaker_id": "speaker_1"},
             {"start": 2.2, "end": 2.6, "speaker_id": "speaker_0"}]
    out = score(segs, words)
    assert out["segments"] == 2 and out["best_map"] == 1.0 and out["first_voice"] == 1.0 and out["short"] == 1.0
```

- [ ] **Step 2: Run it and check it fails**

Run: `docker compose run --rm -v "$PWD/backend:/app/backend" -v "$PWD/tests:/app/tests" -v "$PWD/scripts:/app/scripts" app pytest tests/test_diarize_trial.py -q`
Expected: FAIL: the import fails.

- [ ] **Step 3: Implement**

- `score`, and the streaming client (`websockets`, `wave`).
- Add an empty `scripts/__init__.py` if the import needs it.
- The README tells the team to record role-plays covering:
  - short "haan" and "nahi"
  - people talking over each other
  - a noisy shop
  - two similar voices

- [ ] **Step 4: Run it and check it passes**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/diarize_trial.py tests/test_diarize_trial.py demo/recordings/README.md
git commit -m "Diarization trial: recording format and a scoring script the team runs with its key"
```

**After this plan:** the team records the role-plays, and the user runs `python scripts/diarize_trial.py <names> --app-like` with their key. The spec's decision rule then applies: labels are shown at 85% `first_voice` accuracy or better, and below that they're used only for warnings or switched off.
