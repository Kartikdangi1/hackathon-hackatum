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
