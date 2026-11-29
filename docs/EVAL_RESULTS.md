# Birbal: accuracy test

A small test, not a field study. 20 phrases written by the team before testing (`docs/eval/phrases.json`): 9 Hinglish, 4 Hindi, 4 English and 3 Bengali, mixing clear rates, missing periods, number words (*dedh lakh*, *saade teen*) and two messy spoken-style lines. Six are deliberately unclear (no per-month or per-year).

## Pass mark (fixed before running)

| Measure | Pass mark |
|---|---|
| Silent wrong numbers (a wrong value shown, no question) | 0 of 20 (1 at most) |
| Asked when unsure | every unclear phrase gets a question |
| Field accuracy (amount, rate and period all correct, when it answered) | at least 90% |
| Time to whisper (end of phrase to start of whisper) | median under 2 seconds |

## Part 1: typed text (done)

The 20 phrases were typed into Birbal's offline rules, so the words arrive perfectly. Re-run with `scripts/eval_baseline.py`.

| Result | Count |
|---|---|
| Right (all fields correct) | 13 |
| Asked (unclear phrase, question shown, no rate) | 6 of 6 unclear phrases |
| Wrong number shown silently | 0 |
| Missed (nothing extracted, nothing shown) | 1 |

Field accuracy when it answered: 13 of 13.

**The miss:** phrase 18, *"Haan toh bhai, woh bol raha tha bees hazaar, teen rupaye sainkda, mahine ke hisaab se."* The words around the deal terms were enough to extract nothing, and Birbal stayed silent. No wrong number was shown, but no help was given either. Not yet investigated.

This part only checks the parser. Real speech can only be worse, because speech-to-text adds its own errors.

## Informal spoken testing (done, not measured)

Before this table was planned, 4 people (two friends, a team member and a family member) tried the app by speaking in English, Hindi, Hinglish and Bengali, with the language picker on Auto (automatic detection) as well. They did not score each phrase, so there are no accuracy numbers from it. It found three problems, all fixed afterwards:

- The app got stuck in a loop.
- There was no automatic language detection. It was added: the picker now starts on Auto and each phrase's language sets the reply.
- Several UI bugs.

Phrase 18 above is left as a reported miss; it was not changed after the test.

## Part 2: scored spoken phrases (not done yet)

Not yet run. To do: 3 or 4 people say the phrases into the live app in a normal room, and the results go in `docs/eval/spoken_results_template.csv`. This section will report the same four measures, including time to whisper (median and slowest), with misses and examples. Phrases are not re-recorded until they work.

Until this is filled in, no accuracy on real speech is claimed.
