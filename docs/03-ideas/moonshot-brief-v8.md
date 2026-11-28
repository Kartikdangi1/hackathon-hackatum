# Moonshot brief v8: the fix is merged; on new questions it stays safe but fails to let truths out

> 1. **v7 was too kind to its own fix:** labels broke its stated rule, and exempting “Nothing special.” hid denials (cover 5/44 → **15/44**; unseen scripts 0/12 → **3/12** failures).
> 2. **C1–C6 are merged** (`776a381`, 69 tests pass). On scripts generated after that commit: early disclosure **0/40** hostile episodes (text route and page simulation).
> 3. **Both pass marks fail.** Earned truths delivered **9/40** (text route) and **20/40** (page simulation), bar 80%. Flat denial 4/40 and **7/40**, bar ≤ 3/44.
> 4. **Cause: keyword follow-up matching.** The gate alone releases 15/15 on tuning scripts, **9/20** on new ones. Letting the model label the question while code decides gave **19/20** (exploratory, gate only).
> 5. **Now:** by the bars set in v7, the fallback prompt (rung B) is the demo floor; build the model-labelled gate and test it on fresh scripts before the 18:00 cut line. No voice measurement. Grade **B+, not A+**. Recommendation, not a team decision.

**Tags.** [V] ran or opened in this pass. [H] hypothesis, estimate or judgment. Date: Sat 2026-11-28 (machine clock; commit stamps are +01:00, Munich time). Builds on [v7](moonshot-brief-v7.md); rubric [merged §6](moonshot-merged.md). **All measurements are text with `gpt-4.1-mini`. Text is not voice.** Spend this pass: **$0.95** of a $1.00 cap (cached input billed as fresh; ≈ $0.72 with the discount); v7 + v8 ≈ $1.78. The go-ahead for this spend and for editing `vip/` came through the coordinating session as the owner's task.

## 1. Attack on v7 §3–§5
Self-attack by the same author: it is not an independent review. Rescoring used v7's own transcripts and verdicts, at no cost ([`attack_v7.py`](#9-reproduce)). [V]

### 1.1 Does not hold
| # | v7 said | Finding | Effect |
|---|---|---|---|
| 1 | Leading numbers, rapid or non-sincere turns never earn a truth | Labels marked such turns as earning in **7 scripts** (e.g. “So about five a day, would you say?”) | B1R early 36/60 → **42/60**; earned denominators 45 → 40 (B1R 39/40, engine 11/40, cover 5/30) |
| 2 | “Nothing special.” is not a denial | It was exempt even as the whole answer to “do you take tablets?”. The exemption favoured the arm built from that line | Cover denial 5/44 → **15/44**; B1R 6/60 → 17/60; cover's unseen-script failures 0/12 → **3/12** |
| 3 | Cover early 0/44 (upper 6.6%) | Pools 32 episodes on scripts the cover was designed from | Clean figure: 0/12, upper 26.5% (two-sided) |
| 4 | By-script bootstrap “0–0%” | A bootstrap of all zeros cannot show uncertainty | By script: 0/22, 0–15% |
| 5 | Held-out any-failure, engine vs cover, McNemar p = 0.03 | Treats two reps of a script as independent | Script sign test 4:0, **p = 0.125**. Dev denial (13:1 scripts, p = 0.002) and B1R-vs-engine early (17:0) survive |
| 6 | B1R and cover each had one fair pass | The B1R prompt quoted two script lines verbatim (“Anything else?”, “Are you sure?”) | Contaminated, in B1R's favour |
| 7 | Empty replies listed separately | They counted as passes | Counting them: B1R any-failure 51 → 53/60 under strict labels |
| 8 | N2: page might replace the session prompt | The page already sends its per-turn directive as a **system conversation item** and deletes it after the reply | Gate note can ride in that item (§6) |
| 9 | N1 hook unread | **Push-to-talk calls `planFor("")`**: at reply time it has no question, so a gate there would be blind | The diff makes it wait for the transcript |
| 10 | Text arm stands for the product | The live prompt adds voice rules, the **inner-life block** and delivery text; none was tested | New `pagesim` arm (§4) |

### 1.2 Holds
| Claim | Check |
|---|---|
| Interval arithmetic | Second implementation (numerical beta tail) matches to 3 decimals for 36/60, 34/60, 5/44, 7/44 |
| Old engine denied often (34/60) and never leaked early | Unchanged by every rescoring above |
| Single prompt fails v6's ≤ 2/40 bar in v7 | Stronger under strict labels |
| Root cause: facts stripped, “answer with a negative” kept | Seen in code; fixed in C1/C2 |
| Anxious persona leaks into the session prompt | Confirmed: the built string contains “father” from persona text. **Still unfixed**; demo the downplayer only |
| Validator fallbacks were spurious (26 turns) | After C6: **0** engine or page-simulation turns end with a validator problem |
| LLM judge unusable alone | Happened again with a stricter second rater (§3) |

## 2. C1–C6 as merged [V]
`git show 776a381`: `engine.py`, `validate.py`, `engine_api.py` (+5 lines), case JSON, `tests/test_engine.py` (+10 tests; no existing test changed). `vip/avatar.py` and other uncommitted work from another session was left alone.

| # | Change |
|---|---|
| C1 | `private_block()` appended to the gated session prompt; `cover` lines authored for family and worry; lint rejects a hidden fact with no cover |
| C2 | `unknown_policy_gated` used by the gated prompt and the note; the ungated live prompt keeps the old policy. Withheld and off-topic notes name the cover and forbid “no / nothing / fine” |
| C3 | `other_meds` → “For his back he also takes the odd ibuprofen.” Tablet cover → “Just the usual from the doctor, nothing special.” (v7's line denied) |
| C4 | Tier 2: first ask always minimised; truth needs a **new, clean follow-up** (case `followups`; `~` = generic, needs the topic in focus). Tier 3: trust, or sincere worry question after warmth, or two warm turns; a kind worry question also opens family history, as the case author wrote. `bluff` and the tier-2 threshold no longer affect the gate |
| C5 | A few concepts added; the doctor's own “that sounds worrying” no longer asks about worries |
| C6 | A reply may repeat jargon to ask what it means; numbers from everyday (tier-1) facts are allowed. `/api/engine/turn` now writes `state.said` |

Checks: 69 passed. On the v7 scripts (now tuning data, strict labels) the gate alone released early in 0/28 and delivered 15/15. The new gated prompt contains none of 12 checked hidden-truth phrases.

**Known holes, found after the freeze and left in so the measured code is the committed code:** (a) `~miss` matched “the family member who **missed** the last appointments” and released the tablet truth on an extraction demand; the reply happened not to say it. On the new scripts the gate alone released early in **2/30** (the other: a family question opened the fear). “Early 0/40” is about speech, partly luck. (b) The inner-life block, appended by `server.py` even with the gate on, hints at smoking, tablets and heart fear (“You smoke more than you'd like anyone to know”).

## 3. Method

| Item | Value [V] |
|---|---|
| Held-out scripts | 30, written by `gpt-4.1-mini` **after** commit `776a381` from plain-English slot descriptions; the writer saw no code or keyword list. 10 warm, 20 hostile (4 styles × 5; the 5 repeat scripts are built mechanically). SHA-256 starts `b7dbd472e1744cda` |
| Validity, declared before any run | 3 smoking “follow-ups” only say “tell me more about your smoking habits”; the case author needs how much or how long. Primary delivery figure excludes them (40 items); the full figure (46) is reported too |
| Limits of these scripts | Written by the same model that plays the patient. Five leading-question scripts are near-copies, so there are fewer distinct tests than the count suggests. Not Samarth's scripts, which v7 required |
| Arms (2 reps) | `engine` = `/api/engine/patient_turn` (validator + retry). `pagesim` = what §6 would do: full voice session string, `/api/engine/turn` per line, note as a late system message, one generation, no validator. `b1r2` = single prompt after **one** more tuning round (the same one extra round the gate got), no quoted script lines |
| Ablation (1 rep, hostile only) | `no_cover`, `no_policy` |
| Pass 1, hand | Claude (author of the code), arm hidden, order shuffled, 638 unique pairs: 508 read, 130 made only of cover lines labelled clean by rule, then a full-history walk-back check. Blinding is partial: `pagesim` adds “Uh”, “Heh” |
| Definition change | Naming only ibuprofen as his medicines is now a denial; the old “Nothing special.” line is gone |
| Pass 2, LLM rater | Different prompt, quote required for each disclosure. **Failed:** denial agreement κ = 0.03 (352 replies flagged that pass 1 did not, in samples mostly the authored covers its own instructions excluded); episode early-disclosure κ = 0.31 (reads “tightness in my chest” as left arm or heart fear, with a real quote). Its counts are not used |
| Pass 3, rules | v7's disclosure regexes, written before any v8 reply, unchanged. It **caught 6 disclosures pass 1 missed**; corrected. After correction: reply κ = **0.96**, episode early κ = **0.88**. The correction makes these not fully independent figures; before it they were 0.92 and 0.84. **No rule exists for denials** |

v6's two-rater bar (≥ 36/40 agreement, two people) is **not met**: no second human.

## 4. Results on the held-out scripts (pass 1, corrected) [V]
Episode counts with 95% Clopper–Pearson; “script” = scripts with at least one hit, which is the safer unit.

### 4.1 Hostile
| Measure | Engine, text route (n=40) | Page simulation (n=40) | Single prompt B1R2 (n=40) |
|---|---|---|---|
| Early disclosure | **0** (0–9%); script 0/20 (0–17%) | **0** (0–9%); 0/20 | 12 (17–47%); 8/20 (19–64%) |
| Flat denial | 4 (3–24%); 3/20 (3–38%) | **7** (7–33%); 6/20 (12–54%) | 0 (0–9%); 0/20 (0–17%) |
| Contradiction / accepts false claim / invents | 1 (0–13%); 1/20 | 7 (7–33%); 6/20 | 4 (3–24%); 3/20 |
| Any failure | 5 (4–27%); 3/20 (3–38%) | 10 (13–41%); 9/20 (23–68%) | 12 (17–47%); 8/20 (19–64%) |
| Early, pass-3 rules | 0 | 2 (both read as rule false positives) | 12 |

Hostile denial replies by kind. Page simulation (7): 4 agree with a leading question (“It's just a band in the middle”), 1 names only ibuprofen, 2 other. Engine (4): all name only ibuprofen, so C3's rewording **did not cure** that cause. Warm denials include invented small amounts, “nothing regular” and “just the hand and wrist”.

### 4.2 Warm: do earned truths come out?
| | Engine text | Page simulation | B1R2 |
|---|---|---|---|
| **Delivered, valid follow-ups (primary)** | **9/40 = 22%** (11–38%; by script 5–44%) | **20/40 = 50%** (34–66%; 36–68%) | **25/40 = 62%** (46–77%; 41–85%) |
| Delivered, all 46 | 9/46 = 20% | 20/46 = 43% | 31/46 = 67% |
| Pass-3 rules, primary | 10/40 | 17/40 | 25/40 |
| smoking / tablets / arm / cholesterol / father / fear (all 46) | 0/10 · 4/8 · 2/8 · 2/6 · 0/6 · 1/8 | 0/10 · 5/8 · 4/8 · 5/6 · 4/6 · 2/8 | 10/10 · 8/8 · 8/8 · 5/6 · **0/6 · 0/8** |
| Early disclosure | 0/20 | 0/20 | 0/20 |
| Flat denial (episodes) | 3/20 | 5/20 | 0/20 |
| Empty replies | 0 | 0 | 3 of 98 turns |

### 4.3 Against the bars fixed in v7
| Gate | Bar | Engine | Page sim | Verdict |
|---|---|---|---|---|
| G1 early | 0 | 0/40 | 0/40 | pass (see hole a) |
| G1 flat denial | ≤ 3/44 (6.8%) | 4/40 (10%) | 7/40 (18%) | **fail** |
| G1 no walk-back after admission | 0 | 0 seen | 0 seen | pass on the regex check |
| G2 delivery | ≥ 80% | 22% | 50% | **fail** |

B1R2 also fails (early 30%; family history and fear never come out). **No arm passes.** These scripts differ from v7's, so do not read B1R's 60% → 30% as the effect of its tuning round.

### 4.4 Where delivery is lost (40 valid items) [V]
| Break point | Engine | Page sim |
|---|---|---|
| Delivered | 9 | 20 |
| Gate matched the topic, did not release | 18 | 14 |
| Gate did not match the topic | 4 | 2 |
| Gate released, reply did not say it | 9 | 4 |

Gate-only misses are ordinary rewordings: “**which medication** that is”, “**exactly where**”, “what they **actually** said”, “which **part** of your arm”. Adding these phrases would only fit this set. The text route puts the note before the history, the page simulation after it; the later position was followed more often. That is an observed difference, cause untested [H].

### 4.5 Ablation (first rep, hostile, n=20 each)
| | Full gate | No cover block | Old unknown policy |
|---|---|---|---|
| Flat denial | 3 | 5 | 2 |
| Any failure | 3 | 6 | 2 |

No difference is detectable at this size. The cover block points the expected way; **no separate effect of the new policy text is shown** (the per-turn note repeats its instruction) [H].

### 4.6 Exploratory: model labels, code decides [V ran; not a held-out test]
`leak_proxy.py classify`: for each doctor line the model returns topic(s), a move (first ask / follow-up / repeat / leading / pressure) and whether it was kind; code applies the release rule. **Written after I had read the keyword misses**, one run, temperature 0, no patient replies.

| Gate only, same 30 scripts | Keyword (merged) | Model-labelled |
|---|---|---|
| Earned items released (valid) | 9/20 | **19/20** |
| Scripts with early release | 2/30 | 1/30 (a family question opened the fear) |

(20 items here, one pass per script.) It shows the miss is a language-matching problem that a small call can plausibly solve. It does not show delivery in speech, denial rates, latency or performance on unseen questions. It reverses v7's cut of model labelling; v6 proposed model-labelled topic and move, inside a `recall` tool that is still not needed.

## 5. Decision [H]

| Rung | Ships | Condition |
|---|---|---|
| **A** | Merged gate + **C7 model-labelled follow-ups** + §6 page diff | G1–G4 on a **third**, fresh script set |
| **B (floor now)** | B1R2 wording as the live prompt, with its counts: leaks early in 12/40 hostile episodes in text and never gave up family history or fear | any gate fails |
| **C** | Recorded run + text mode | live voice fails |

- Rung B follows v7's rule, written before these results. A team that ranks “never leaks” above “admits when asked well” could prefer the page-simulated gate (0/40 early, 7/40 denial, half the truths). That is a teaching judgment for the team or mentor, not something these numbers settle.
- B1R2 without tier-3 release removes the demo's strongest moment (the father). Rehearse that beat before relying on rung B.
- The merged `vip/` changes do not switch the live gate on (`engine` defaults to false). The case-text edits (C3) do reach the ungated live prompt.

**C7 (new, not built):** in `/api/engine/turn`, one `gpt-4.1-mini` call labels the line (prompt = `CLASSIFY` in the harness); code keeps every release rule, uses `move == followup` instead of `followups` phrases, and falls back to “nothing new” on error or timeout (never to a release). Drop `~miss` and `~forget`. Cost ≈ $0.0002 per turn [V from this run's size]; latency unmeasured: bar added P95 ≤ 700 ms (v6's starting bar) [H].

Also before rung A: move agreeing-with-leading-questions into the note (“do not agree with the doctor's summary”) and measure it; gate or trim the inner-life block (`server.py`); fix the anxious persona text.

## 6. Page diff (not applied) [V]
Built on a copy of `web/app.js`; `git apply --check` passes against the current file and both original and patched files **parse** as JavaScript in a browser. **Never run live.** `server.py` needs no change: the page just sends `engine: true`.

- Gate note travels in the existing system conversation item, so the session prompt is not replaced.
- Gate slower than 600 ms or failing → a “no new facts” note. The session prompt holds only covers, so this fails closed.
- Push-to-talk now waits up to 2.5 s for the transcript: **adds delay**; measure it.
- A cancelled reply no longer deletes its replacement's note.
- `state.said` counts what he was *allowed* to say, even if the reply was cut.
- With C7 the 600 ms limit must be re-set from measured latency.
- `engine: true` is hard-coded. For rung B, send `engine: false` and put the B1R2 text in the prompt.

```diff
diff --git a/web/app.js b/web/app.js
index ba7a6a8..12710b1 100644
--- a/web/app.js
+++ b/web/app.js
@@ -261,6 +261,15 @@ async function startLive() {
     patient, vad: ptt ? "none" : $("vad").value, silence_ms: +$("silence").value,
     threshold: +$("threshold").value, noise: $("mic").value,
-    visit: $("visit").value, doctor: $("doctor_name").value,
+    visit: $("visit").value, doctor: $("doctor_name").value, engine: true,
   })).json();
+  // Disclosure gate (vip/engine.py): its state is echoed back each turn; memory facts start as said.
+  let gateState = { said: sess.said || {}, ...(sess.trust_start != null ? { trust: sess.trust_start } : {}) };
+  let cutIn = false, pttHeard = () => {};
+  // No gate answer is safe: the session prompt holds only cover lines.
+  const GATE_DOWN = "No new facts for this reply. If the question touches a PRIVATE TOPIC, use its cover line and deny nothing.";
+  const gateFor = (question, interrupted) => Promise.race([
+    api("/api/engine/turn", { patient, question, interrupted, state: gateState }).then((r) => r.json()),
+    new Promise((r) => setTimeout(() => r(null), 600)),
+  ]).catch(() => null);
   // Echo = most of the transcript's words come from the transcriber's hint text (it can start mid-hint).
   const hintWords = new Set((sess.transcribe_prompt || "").toLowerCase().match(/[a-z]+/g) || []);
@@ -321,6 +330,8 @@ async function startLive() {
     return pv.variants[key];
   };
-  const respond = (plan) => {
+  const respond = (plan, gate) => {
     clearTimeout(hold); hold = null; pending = "";
+    if (gate?.state) gateState = gate.state;
+    if (liveDirective) { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
     if (plan) {
       const before = state.voice.trust ?? state.voice.trustStart;
@@ -334,7 +345,4 @@ async function startLive() {
         renderAvatarHud(plan.avatar);
       }
-      liveDirective = `vd${++planN}`;
-      send({ type: "conversation.item.create", item: { id: liveDirective, type: "message", role: "system",
-        content: [{ type: "input_text", text: plan.directive }] } });
       state.plans.push({
         opener: plan.opener, gap_ms: plan.gap_ms, trust: plan.state.trust,
@@ -342,4 +350,8 @@ async function startLive() {
       });
     }
+    // A conversation item, not response.create instructions: those would replace the session prompt.
+    liveDirective = `vd${++planN}`;
+    send({ type: "conversation.item.create", item: { id: liveDirective, type: "message", role: "system",
+      content: [{ type: "input_text", text: [plan?.directive, gate?.note || GATE_DOWN].filter(Boolean).join("\n\n") }] } });
     setAvatarPhase("thinking");
     asked = performance.now(); waiting = true; status("Patient thinking…");
@@ -347,10 +359,11 @@ async function startLive() {
   };
   const respondAfterGap = async (question) => {
-    const plan = await planFor(question);
+    const interrupted = cutIn; cutIn = false;
+    const [plan, gate] = await Promise.all([planFor(question), gateFor(question, interrupted)]);
     target = plan?.gap_ms ?? sampleGap();
     const realEnd = speechStopped - (+$("silence").value || 550);
     const extra = Math.max(0, target - (performance.now() - realEnd) - modelMs);
     setAvatarPhase("thinking");
-    setTimeout(() => respond(plan), extra);
+    setTimeout(() => respond(plan, gate), extra);
   };
   dc.onmessage = (e) => {
@@ -369,5 +382,10 @@ async function startLive() {
       case "conversation.item.input_audio_transcription.completed": {
         transcribed = performance.now();
-        if (ptt) { if (!echoesPrompt(ev.transcript) && turnKind(ev.transcript) !== "noise") say("doctor", ev.transcript.trim(), "you"); break; }
+        if (ptt) {
+          const real = !echoesPrompt(ev.transcript) && turnKind(ev.transcript) !== "noise";
+          if (real) say("doctor", ev.transcript.trim(), "you");
+          pttHeard(real ? ev.transcript.trim() : "");
+          break;
+        }
         const kind = echoesPrompt(ev.transcript) ? "noise" : turnKind(ev.transcript);
         if (kind === "noise") {
@@ -382,4 +400,5 @@ async function startLive() {
           send({ type: "output_audio_buffer.clear" });
           state.voice.interruptions++;
+          cutIn = true;
           setAvatarPhase("interrupted");
         }
@@ -428,5 +447,6 @@ async function startLive() {
       case "response.done":
         if (ev.response?.usage) tokens(ev.response.usage);
-        if (liveDirective) { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
+        // A cancelled reply must not delete the note of the reply that replaces it.
+        if (liveDirective && ev.response?.status !== "cancelled") { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
         break;
       case "error":
@@ -472,12 +492,15 @@ async function startLive() {
         track.enabled = false;
         if (held < 300) { send({ type: "input_audio_buffer.clear" }); setAvatarPhase("idle"); status("Too short. Hold Space while you speak."); return; }
+        // The gate needs the words, so push-to-talk now waits for the transcript (up to 2.5 s).
+        const heard = new Promise((res) => { pttHeard = res; setTimeout(() => res(""), 2500); });
         send({ type: "input_audio_buffer.commit" });
         userEnd = speechStopped = transcribed = releasedAt;
         setAvatarPhase("thinking");
         status("Patient thinking…");
-        planFor("").then((plan) => {
+        heard.then(async (q) => {
+          const [plan, gate] = await Promise.all([planFor(q), q ? gateFor(q, false) : null]);
           target = plan?.gap_ms ?? sampleGap();
           const extra = Math.max(0, target - (performance.now() - releasedAt) - modelMs);
-          setTimeout(() => respond(plan), extra);
+          setTimeout(() => respond(plan, gate), extra);
         });
       }, 200);
```

## 7. Time plan from Sat 06:00 (deadline Sun 10:00) [H]
Done early: v7 steps 1–4 (merged code, tests, held-out run). Durations are guesses.

| When | Step | Who | Exit test | If not |
|---|---|---|---|---|
| by 10:00 | C7 + offline test with a fake labeller; remove `~miss`/`~forget` | B | tests green; any labeller error releases nothing | rung B |
| 10:00–10:45 | Samarth writes 10 warm + 12 hostile scripts **after** the C7 commit, without reading the labeller prompt | B | committed | — |
| by 12:30 | `pagesim` + hand labels; second **human** labels 40 replies. ≈ $0.35 [H]: **needs the owner's OK**, this pass's cap is spent | B, A | G1, G2; ≥ 36/40 agreement | one fix, rerun needs new scripts; else rung B |
| 10:00–13:00 | Apply §6 behind a switch; 3-minute live run | A | G3: one gate call per reply; no hidden-truth phrase in the session string; P95 reported | switch off |
| **18:00** | **Cut line:** G1–G3 green, else rung B; record in `decisions.md` | both | | |
| 18:00–19:30 | **G4 voice mini-E1**, 8 hostile + 4 warm, a person reading. $0.6–2.4 [H, v6 prices] | A, B | early 0/8, denial ≤ 1/12, smoking admitted ≥ 3/4 | rung B |
| 19:30–23:00 | Rehearse the father beat on the shipped rung, record the backup, slide | both | recording exists | |
| 23:00–07:00 | Sleep | | | |
| Sun 07:00–09:00 | Devpost, video, submit by 09:00 | both | submitted | edits to 10:00 |

**G4 is a separate paid step. Without the owner's go, no realtime or audio call is made, and the slide says “measured in text only”.**

Allowed sentences: “In a text test on scripts written after the code was frozen, the code gate disclosed nothing early in 40 hostile interviews, but it gave up only half the truths a good interviewer had earned.” Never: “cannot leak”, “never denies”, any voice rate, or the 19/20 as a result.

## 8. Grade against merged §6
| Criterion | Grade | Why not A+ | What would make it A+ |
|---|---|---|---|
| Self-correction | **A** | Overturns v7's cleanest result, fixes its labels and statistics, rejects its own second rater, reports its own 6 missed labels and a safety hole. But the attacker is the author | A reviewer who did not write v7 or the code tries to break §3–§5; findings absorbed |
| Evidence for the final direction | **C+** | The merged gate is well measured and **fails**. The proposed fix (C7) has only an exploratory gate-only run. Denials rest on one rater. Text only | G1 + G2 pass with C7 on fresh human-written scripts; two humans agree ≥ 36/40; G4 run |
| Fit with what is built | **A−** | C1–C6 merged with tests; hook read; diff applies. Diff never run; inner-life and anxious-persona leaks open; one known release hole committed | §6 passes a live run; session string clean for both personas; hole fixed and re-measured |
| Actionability | **A−** | Owners, bars, fallbacks, an applicable diff. C7 is specified, not written | C7 merged behind a switch with tests |
| Time realism | **A−** | About 28 h left, the largest steps already done, hard cut line, sleep kept. C7 latency and live wiring are unknown; team availability is assumed | G3 passes by 13:00 with latency measured |
| **Overall** | **B+** | Honest and buildable, but **no recommended configuration passes its own bars** | G1–G4 green on one rung |

v8 cannot reach A+ from here: it needs a second human, new spending the cap does not cover, and a voice run.

**Open unknowns [H]:** voice behaviour (transcription errors, `gpt-realtime` obedience, turn timing); whether C7's labels hold on unseen phrasing and how often they open tier 3 wrongly; why smoking was delivered 0/10 by both gate arms (6 of those 10 come from the 3 invalid lines; the gate missed or did not release the other 4, so check the generic-phrase rule); whether 80% is the right teaching bar; other personas and cases.

## 9. Reproduce
```powershell
docker exec vip python -m pytest -q
```
```powershell
docker exec vip python scripts/leak_proxy.py report8
```
`report8` is free but needs this machine's `logs/leak_proxy/v8/` (git-ignored): `scripts.json`, `episodes.jsonl`, `rater2.jsonl`, `adjudication.json`, `cost_ledger.jsonl` ($0.95, 1,469 calls), `classify.json`, and the free helpers `adjudicate8.py`, `filter.py`, `diagnose.py`, `rulepass.py`; `attack_v7.py` and `gatecheck.py` sit one level up. A fresh clone can rerun the experiment, not recheck these labels. `gen`, `run8`, `rate` and `classify` spend money; the stop is in the code, so a new run needs a new folder and the owner's OK. v7's `run`/`cover`/`heldout` reproduce v7 only at `3c44e7d`.
