# 3-minute pitch plan (2026-11-28)

Audience: Avelios judges + teams solving the same challenge, so nobody needs the problem explained.
Judging = naturalness, medical consistency, personality, a demo that works (slide 12). Avelios said
"a working patient, not a polished deck", so the demo is the pitch.

## Order: demo first, architecture second, UI/UX never as its own block

- Open with the demo. The UI is the demo; name a UX choice only while it is on screen ("hands-free, no buttons").
- Explain architecture after, 35 s, ONE picture ([architecture-pitch.png](../06-prototype/architecture-pitch.png)),
  tied to what they just watched ("that silence you saw happened here").
- Reason: judges decide in the first 20 s; the architecture only impresses once they have seen it work.

## What every other team will show, and what only we can

Others: a voice patient with a good prompt. Ours: **a patient that cannot be talked into the facts.**
A single prompt leaks hidden facts under hostile questioning 36/60 times; our fact gate 0/60. Trust
(empathy up; jargon, judgement, pressure, interruptions down) decides which tier unlocks.

## Script (3:00)

| Time | Beat | Say / do |
| --- | --- | --- |
| 0:00-0:15 | Meme hook | Show nothing but the patient's face. "Every AI patient says: 'Doctor, I have chest pain radiating to my left arm, I smoke 20 a day and my dad died at 58.' Real patients say: 'It's probably nothing.'" |
| 0:15-1:25 | Live demo, judge or teammate plays doctor | (1) Rude/rushed: patient clams up, trust bar drops. (2) Same patient, "that sounds scary, take your time": opens up, hidden fear surfaces (father at 58). Trust bar visibly moves. (3) Switch to Grete, 76: same disease class, different person. |
| 1:25-1:50 | Memory beat | Come back to the patient next visit: "Last time you rushed me." Toast "will remember that". |
| 1:50-2:30 | Architecture | One picture: browser (RNNoise, lip-sync viseme avatar) -> realtime voice -> **fact gate + trust engine + validator + write-once ledger** -> case JSON as single source of truth. "The model never sees a hidden fact until the gate releases it." |
| 2:30-2:50 | Proof | Bars: leaks 36 -> 0, stress errors 7 -> 0 over 6 hostile doctor bots, naturalness scored against 57 real consults (PriMock57), 517 ms human gap. |
| 2:50-3:00 | Close, callback | "Other patients answer questions. Ours decides whether you've earned the answer." Then: "It's probably nothing." (smile, stop). |

## Hook ideas ranked

1. **Expectation vs reality** (the dump line above). Everyone in the room knows chatbot patients; instant laugh.
2. **"It's probably nothing"** as a running gag and closing callback.
3. Volunteer from the audience (an Avelios person) as the doctor: they are the judge, now invested. Prepare a trickster line as a fallback.
4. The patient staying silent for a beat when insulted (silence is the surprise, and it shows engine behaviour).

## Rules

- No slides except the architecture image; no intro about the team; no UX tour.
- Both patients, same engine: personality is shown by contrast, not claimed.
- Numbers only the ones above (all measured, see current-version.md).
- Backup: recorded run on the laptop, text mode if the room is loud, headset mic, page warm before going up.
- Rehearse twice with a timer; cut the memory beat first if over time.
