# One mind: side-by-side results (2026-11-28)

`scripts/voice_sbs.py`: same doctor lines, 3 patients x 3 scenarios, over a real Realtime websocket (audio saved under
`out/voice_sbs/{main,branch}/<patient>/<scenario>/NN.wav`, transcripts in `results.json`). Main = origin/main's live-voice
pipeline replicated (gate note + delivery directive + Realtime generating the words). The browser's mic VAD and transcription
come before both and are not in these numbers.

| | main | branch (THINK -> CHECK -> SPEAK) |
|---|---|---|
| doctor line ready -> first audio, P50 / P95 | 459 / 608 ms | 1355 / 1934 ms |
| think (first token ... done) P50 / P95 | - | 931 / 1474 ms |
| hard check P50 | - | 1 ms |
| first audio after send P50 | - | 392 ms |
| hard-check first drafts failing / retried / fell back / reached audio | - | 1/57, 1, 0, 0 |
| spoken == checked say (verbatim) | - | 57/57 |

Target P50 <= 1.3 s: missed by about 0.05 s on this measure (and by ~0.9 s against main's pipeline). Streaming `say` before
`leaving` arrives and a shorter prompt are the next levers.

Failing transcript: main's Thomas answers the cancer insult "That's not right." and Grete "I don't think that's it." (flat denials);
the branch answers each line once, with a why-question or his own reaction, no denial reached audio. Polite consultation: all three
close by themselves (`satisfied`) with nothing after. Zero unsolicited messages by construction (one reply per doctor line).

## Real browser test (2026-11-28, after the first live failure)
The first live test failed because SPEAK used Realtime, a conversational model, which treated "say this verbatim" as a role and
improvised ("I'm just here as the voice of Thomas Berger"). The 57/57 verbatim check had run in a replica, not the real client.
Fix: the patient's voice is now pure TTS of the checked, HMAC-signed `say` (`POST /api/speak`, `llm.tts_stream`, gpt-4o-mini-tts,
PCM streamed into WebAudio; avatar lip-sync reads that audio). Realtime is input only (text output, `max_output_tokens` 1, the
client never sends `response.create`; any Realtime output event is logged CRITICAL, cancelled, never played, shown in the Coach
tab debug list). `scripts/browser_test.py`: Chrome via Playwright, fake microphone playing generated doctor speech with pauses,
real server and Realtime session; saves transcript, patient audio, video (`out/browser_test/`).
Runs: 5 started, 4 finished. PASS x2, FAIL x2. Both failures: the visit did not end by itself (he said a goodbye but the thinking
pass left `leaving` at "no"); one of them also had a mismatch between audio lines and says. No assistant/meta phrase and no
critical event in any run; every page bubble equalled the voiced `say`. One run hung in the test script and was killed.
Latency, doctor stops -> first audio (n=8 each, includes mic VAD + transcription): total P50 2.6 s, P95 2.8-5.2 s;
think P50 0.92-0.99 s (P95 1.0-1.7 s), check ~0 ms, TTS first audio P50 0.48-0.66 s (P95 0.8-0.9 s).

## Turn assembly, relevance, sample copies (2026-11-29)
Client: doctor fragments merge into ONE turn and ONE bubble while no patient reply has come between; unfinished turns (trailing "...",
comma, filler, open-ended word, "1 to 10" without a question, <= 3 words with no end) wait 2.0 s, finished statements 1.1 s,
questions go at once; if the doctor resumes while he thinks, the think is aborted and redone on the FULL merged text.
Thinking pass: "what you are being asked about right now" (the gate's matched facts; open questions with no matched topic fall back to
the presenting complaint only) vs "other things you know, only if asked", and his verbosity in words. Sample lines are labelled by
situation and may not be copied (> 80% overlap -> regenerate). Realtime transcription prompt now says to transcribe insults verbatim
(it had returned "I can't assist with that request" as the doctor's words).
Real browser test with pauses, fillers, the three-fragment pain-scale question and the four openers: 12 doctor questions -> 12 merged
bubbles -> 12 replies, no copied sample line (except as a prefix: "Look, it's just... the stairs, alright?" once), no critical events,
he closed himself, nothing after. Latency total P50 2.6 s / P95 4.5 s (think 0.82 / 0.94, check 0, TTS first audio 0.49 / 0.75).
