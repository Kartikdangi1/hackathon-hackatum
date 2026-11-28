// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback.
const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const state = { history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, rec: null, stop: false, cfg: null,
  tok: { in: 0, cached: 0, out: 0 }, liveTimer: null, leaks: [], plans: [] };
// Cost guard: a live OpenAI voice session ends itself after this long (a forgotten open mic in a
// noisy room keeps triggering paid replies).
const LIVE_MAX_MS = 10 * 60 * 1000;

// RMS level of the mic every 20 ms; lastVoice = last time it was above the speech floor.
// ---------- mic cleaning (design: docs/04-plan/voice-noise.md) ----------
// raw mic -> RNNoise (neural denoiser, Valin 2018) -> noise gate (silence between words) -> WebRTC.
// The model and its turn detector then never hear room noise; OpenAI's own noise reduction runs on top.
const NS = "/static/vendor/noise-suppressor/";
async function cleanMic(raw, mode) {
  if (mode === "browser" || mode === "off") return { stream: raw, info: { label: mode === "off" ? "raw" : "browser filter", close() {} } };
  try {
    const lib = await import(NS + "index.js");
    const ctx = new AudioContext({ sampleRate: 48000 });           // RNNoise expects 48 kHz
    const src = ctx.createMediaStreamSource(raw);
    const dest = ctx.createMediaStreamDestination();
    const chain = [];
    if (mode === "rnnoise") {
      await ctx.audioWorklet.addModule(NS + "rnnoise/workletProcessor.js");
      const wasmBinary = await lib.loadRnnoise({ url: NS + "rnnoise.wasm", simdUrl: NS + "rnnoise_simd.wasm" });
      chain.push(new lib.RnnoiseWorkletNode(ctx, { maxChannels: 1, wasmBinary }));
    }
    await ctx.audioWorklet.addModule(NS + "noiseGate/workletProcessor.js");
    // Gate opens at -45 dBFS, closes below -52 after 350 ms (keeps word endings and short pauses).
    chain.push(new lib.NoiseGateWorkletNode(ctx, { openThreshold: +$("gateDb").value, closeThreshold: +$("gateDb").value - 7, holdMs: 350, maxChannels: 1 }));
    chain.reduce((a, n) => (a.connect(n), n), src).connect(dest);
    return { stream: dest.stream, info: { label: mode === "rnnoise" ? "RNNoise + gate" : "gate", close() { chain.forEach((n) => n.destroy?.()); ctx.close(); } } };
  } catch (err) {
    console.warn("Mic cleaning unavailable, using the browser filter:", err);
    return { stream: raw, info: { label: "raw (filter failed to load)", close() {} } };
  }
}

// Human reply gap, measured on 1,819 doctor questions in PriMock57 (real mock GP consultations,
// scripts/primock_gaps.py): quantile -> ms from end of question to the patient's first sound.
// Overlaps (p10 < 0) are dropped: the model cannot start before the question ends.
// p10 is an overlap (-32 ms) in the data, so the p10..p25 band is floored at 235 ms; median stays 517.
const GAP_Q = [[0.1, 235], [0.25, 235], [0.5, 517], [0.75, 904], [0.9, 1353]];
function sampleGap() {
  const u = 0.1 + Math.random() * 0.8;                         // inside p10..p90
  for (let i = 1; i < GAP_Q.length; i++) {
    const [q0, g0] = GAP_Q[i - 1], [q1, g1] = GAP_Q[i];
    if (u <= q1) return Math.round(g0 + (g1 - g0) * (u - q0) / (q1 - q0));
  }
  return GAP_Q[GAP_Q.length - 1][1];
}
let modelMs = 300;                                             // running estimate of model time-to-audio

// How long to wait for the rest of an unfinished sentence ("Do you have a...") before replying anyway.
const HOLD_MS = 1800;
const FILLERS = new Set(["um", "uh", "uhm", "umm", "erm", "er", "ah", "eh", "hmm", "hm", "mm", "mhm", "mmm", "oh", "huh"]);
const OPEN_ENDS = new Set(["a", "an", "the", "and", "or", "but", "so", "to", "of", "in", "on", "with", "your", "my",
  "for", "about", "because", "like", "if", "any", "is", "are", "do", "does", "did", "have", "has", "was", "when", "that"]);
// noise = no English words or only fillers; incomplete = ends mid-sentence; else a real turn.
function turnKind(text = "") {
  const words = (text.toLowerCase().match(/[a-z']+/g) || []);
  if (!words.length || words.every((w) => FILLERS.has(w))) return "noise";
  if (/\?\s*$/.test(text.trim())) return "complete";               // a question is a finished turn
  // Transcribers add "." even to "Do you have a." so judge by the last word, or a trailing "...".
  return OPEN_ENDS.has(words[words.length - 1]) || /(\.\.\.|…)\s*$/.test(text.trim()) ? "incomplete" : "complete";
}

function micMeter(stream) {
  const ctx = new AudioContext();
  const an = ctx.createAnalyser();
  an.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(an);
  const buf = new Float32Array(an.fftSize);
  const m = { lastVoice: 0, paused: false, floor: 0.01, timer: null, ctx };
  m.timer = setInterval(() => {
    an.getFloatTimeDomainData(buf);
    let sum = 0; for (const x of buf) sum += x * x;
    const rms = Math.sqrt(sum / buf.length);
    m.floor = Math.min(0.05, m.floor * 0.995 + (rms < m.floor * 2 ? rms * 0.005 : 0)); // slow noise floor
    if (!m.paused && rms > Math.max(0.02, m.floor * 3)) m.lastVoice = performance.now();
  }, 20);
  return m;
}

function tokens(u) {
  state.tok.in += u.input_tokens || 0;
  state.tok.cached += u.input_token_details?.cached_tokens || 0;
  state.tok.out += u.output_tokens || 0;
  $("tok").textContent = `in ${state.tok.in} (cached ${state.tok.cached}) · out ${state.tok.out}`;
}

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r;
}

function say(role, text, note = "") {
  state.history.push({ role, text, t: Date.now() });
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.innerHTML = `<small>${role}${note ? " · " + note : ""}</small>`;
  div.append(text);
  $("transcript").append(div);
  $("transcript").scrollTop = 1e9;
}

function latency(ms, label) {
  state.latencies.push({ ms, label });
  const xs = state.latencies.map((l) => l.ms).sort((a, b) => a - b);
  const pct = (p) => xs[Math.min(xs.length - 1, Math.floor(p * xs.length))];
  $("lat").textContent = `last ${ms} ms (${label}) · P50 ${pct(0.5)} · P95 ${pct(0.95)} · n=${xs.length}`;
}

function markFacts(ids = []) {
  ids.forEach((id) => state.facts.add(id));
  document.querySelectorAll("#facts li").forEach((li) => li.classList.toggle("on", state.facts.has(li.dataset.id)));
}

// Hidden (tier 2/3) facts the patient gave without being asked: red in the panel, kept in the log.
function markLeaks(ids = []) {
  ids.forEach((id) => { if (!state.leaks.includes(id)) state.leaks.push(id); });
  document.querySelectorAll("#facts li").forEach((li) => li.classList.toggle("leak", state.leaks.includes(li.dataset.id)));
}

function status(s) { $("status").textContent = s; }
function busy(on, mode) {
  state.mode = on ? mode : "idle";
  $("live").disabled = $("auto").disabled = on;
  $("stop").disabled = !on;
}
const sel = () => ({ patient: $("patient").value, doctor: $("doctor").value });

// ---------- browser speech (no OpenAI key): Web Speech API synthesis + recognition ----------
// Each persona gets its own pitch/rate and, where the OS has several English voices, its own voice.
const VOICE_STYLE = {
  downplayer: { pitch: 0.75, rate: 0.95, n: 0 }, anxious: { pitch: 1.15, rate: 1.15, n: 1 },
  thorough: { pitch: 1.05, rate: 1.0, n: 2 }, rushed: { pitch: 0.95, rate: 1.3, n: 3 },
};
function browserSpeak(text, persona, onstart) {
  if (!("speechSynthesis" in window) || !text) return Promise.resolve();
  const st = VOICE_STYLE[persona] || { pitch: 1, rate: 1, n: 0 };
  const u = new SpeechSynthesisUtterance(text);
  const voices = speechSynthesis.getVoices().filter((v) => /^en/i.test(v.lang));
  if (voices.length) u.voice = voices[st.n % voices.length];
  u.lang = "en-US"; u.pitch = st.pitch; u.rate = st.rate;
  return new Promise((res) => {
    u.onstart = () => onstart && onstart();
    u.onend = res; u.onerror = res;
    speechSynthesis.speak(u);
  });
}

async function speak(text, kind, persona) {
  if (!state.cfg.openai_voice) return browserSpeak(text, persona);
  const r = await api("/api/tts", { text, kind, persona });
  const blob = await r.blob();
  if (!blob.size) return browserSpeak(text, persona);
  const audio = new Audio(URL.createObjectURL(blob));
  await new Promise((res) => { audio.onended = res; audio.onerror = res; audio.play().catch(res); });
}

// ---------- live voice: browser <-> realtime model over WebRTC ----------
async function startLive() {
  if (!state.cfg.openai_voice) return startBrowserLive();
  busy(true, "live");
  status("Requesting session…");
  const { patient } = sel();
  const ptt = $("turnmode").value === "ptt";
  const sess = await (await api("/api/realtime/session", {
    patient, vad: ptt ? "none" : $("vad").value, silence_ms: +$("silence").value,
    threshold: +$("threshold").value, noise: $("mic").value,
    visit: $("visit").value, doctor: $("doctor_name").value,
  })).json();
  // On near-silent audio the transcriber sometimes returns its own hint text; never treat that as speech.
  const hint = (sess.transcribe_prompt || "").toLowerCase().slice(0, 30);
  const echoesPrompt = (t = "") => !!hint && t.toLowerCase().includes(hint);
  if (sess.secret.fake) { status("Offline mode: live voice needs OPENAI_API_KEY. Use the text box."); busy(false); return; }
  const pc = new RTCPeerConnection();
  state.pc = pc;
  pc.ontrack = (e) => { $("remote").srcObject = e.streams[0]; };
  const filter = $("filter").value;
  // Browser noise suppression only in "browser" mode: stacking denoisers adds artefacts that hurt
  // transcription (Iwamoto et al., Interspeech 2022). Echo cancellation stays on in every mode.
  const raw = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: filter === "browser", autoGainControl: true } });
  const { stream: mic, info } = await cleanMic(raw, filter);
  state.cleanup = info.close;
  status(`Mic: ${info.label}. Requesting connection…`);
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  // Local mic level meter: marks when you *actually* stopped talking, so the latency panel shows
  // what you hear (turn-detector wait + model), not just the model's share after the detector fires.
  const meter = micMeter(mic);
  state.meter = meter;
  let patientTalking = false;
  const dc = pc.createDataChannel("oai-events");
  const send = (ev) => { if (dc.readyState === "open") dc.send(JSON.stringify(ev)); };
  const audio = $("remote");
  // Turn-taking (design: docs/04-plan/voice-turn-taking.md). The session never replies on its own;
  // we reply only when the transcript of the doctor's turn holds real words. That (1) drops noise,
  // breaths and fillers, (2) waits when the sentence is unfinished, (3) adds a human-sized gap.
  let speechStopped = 0, userEnd = 0, transcribed = 0, asked = 0, waiting = false, hold = null, target = 0;
  // Per-reply delivery plan (vip/delivery.py via /api/voice/plan): opener, gap, prosody, length, trust.
  // Sent as a temporary system note right before response.create and deleted after the reply, so the
  // conversation context stays clean and no extra round trip to OpenAI is needed.
  // Visit memory (vip/memory.py): a returning patient starts from the remembered trust.
  let voiceState = sess.trust_start != null ? { trust: sess.trust_start } : {}, planN = 0, liveDirective = null, prefetch = null, pending = "";
  state.voice = { live: true, trustStart: sess.trust_start, trust: sess.trust_start, interruptions: 0, visit: sess.visit };
  if (sess.visit && sess.visit !== "fresh") status(`Returning patient (${sess.visit}); trust starts at ${sess.trust_start}.`);
  trustMeter();
  // Fetched as soon as the doctor stops (or presses Space): all 8 plans keyed by question features.
  // When the transcript arrives we only pick one locally, so planning adds nothing to the reply time.
  const fetchVariants = () => (prefetch = api("/api/voice/plan", { patient, state: voiceState, variants: true })
    .then((r) => r.json()).catch(() => null));
  const planFor = async (question) => {
    const pv = await Promise.race([prefetch, new Promise((r) => setTimeout(() => r(null), 120))]);
    if (!pv) return null;                                          // late or failed: reply without a note
    const q = question.toLowerCase(), pt = pv.patterns;
    const key = [new RegExp(pt.sensitive, "i").test(q), new RegExp(pt.empathy, "i").test(q),
      pt.jargon.some((j) => q.includes(j.toLowerCase()))].map(Number).join("");
    if (state.voice.trustStart == null) state.voice.trustStart = pv.traits?.trust_start ?? null;
    return pv.variants[key];
  };
  const respond = (plan) => {
    clearTimeout(hold); hold = null; pending = "";
    if (plan) {
      const before = state.voice.trust ?? state.voice.trustStart;
      voiceState = plan.state;
      state.voice.trust = plan.state.trust;
      trustMeter();
      if (before != null && Math.abs(plan.state.trust - before) >= 0.05) remember();
      liveDirective = `vd${++planN}`;
      send({ type: "conversation.item.create", item: { id: liveDirective, type: "message", role: "system",
        content: [{ type: "input_text", text: plan.directive }] } });
      state.plans.push({ opener: plan.opener, gap_ms: plan.gap_ms, trust: plan.state.trust, sensitive: plan.sensitive });
    }
    asked = performance.now(); waiting = true; status("Patient thinking…");
    send({ type: "response.create" });
  };
  // Hands-free: wait only the part of the planned human gap that the pipeline has not used yet.
  const respondAfterGap = async (question) => {
    const plan = await planFor(question);
    target = plan?.gap_ms ?? sampleGap();
    const realEnd = speechStopped - (+$("silence").value || 550);   // VAD fires after the silence window
    const extra = Math.max(0, target - (performance.now() - realEnd) - modelMs);
    setTimeout(() => respond(plan), extra);
  };
  dc.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    switch (ev.type) {
      case "input_audio_buffer.speech_started":
        clearTimeout(hold); hold = null;                           // still talking: keep waiting
        if (patientTalking) audio.volume = 0.3;                     // duck at once, stop only if real
        status("Listening…"); break;
      case "input_audio_buffer.speech_stopped":
        speechStopped = performance.now();
        if (!ptt) fetchVariants();                                     // plans ready before the transcript
        userEnd = meter.lastVoice && speechStopped - meter.lastVoice < 5000 ? meter.lastVoice : speechStopped;
        break;
      case "conversation.item.input_audio_transcription.completed": {
        transcribed = performance.now();
        if (ptt) { if (!echoesPrompt(ev.transcript) && turnKind(ev.transcript) !== "noise") say("doctor", ev.transcript.trim(), "you"); break; } // reply already requested on release
        const kind = echoesPrompt(ev.transcript) ? "noise" : turnKind(ev.transcript);
        if (kind === "noise") {                                     // breath, "um", other language
          send({ type: "conversation.item.delete", item_id: ev.item_id });
          audio.volume = 1;
          if (!patientTalking) status("Listening…");
          break;
        }
        say("doctor", ev.transcript.trim(), "you");
        if (patientTalking) { send({ type: "response.cancel" }); send({ type: "output_audio_buffer.clear" }); state.voice.interruptions++; } // real barge-in
        audio.volume = 1;
        pending = (pending + " " + ev.transcript.trim()).trim();      // unfinished parts join up
        if (kind === "incomplete") { status("Listening… (sounds unfinished)"); const q = pending; hold = setTimeout(() => respondAfterGap(q), HOLD_MS); }
        else respondAfterGap(pending);
        break;
      }
      case "output_audio_buffer.stopped": case "output_audio_buffer.cleared": patientTalking = false; meter.paused = false; audio.volume = 1; break;
      case "output_audio_buffer.started": // first patient audio actually playing (WebRTC)
      case "response.output_audio.delta":
      case "response.audio.delta":
        if (!patientTalking) { patientTalking = true; meter.paused = true; } // ignore echo in the meter
        if (waiting) {
          waiting = false;
          const now = performance.now();
          modelMs = Math.round(0.7 * modelMs + 0.3 * (now - asked));
          latency(Math.round(now - userEnd), ptt
            ? `release→patient audio (human target ${target} ms; model ${Math.round(now - asked)} ms)`
            : `you stopped→patient audio: silence ${Math.round(speechStopped - userEnd)} + transcript ${Math.round(transcribed - speechStopped)} + model ${Math.round(now - asked)} ms`);
          status("Patient speaking…");
        }
        break;
      case "response.output_audio_transcript.done":
      case "response.audio_transcript.done":
        say("patient", ev.transcript || "…", patient);
        { const q = [...state.history].reverse().find((h) => h.role === "doctor")?.text || "";
          api("/api/tag_facts", { text: ev.transcript || "", question: q }).then((r) => r.json())
            .then((r) => { markFacts(r.fact_ids); markLeaks(r.leaks); }).catch(() => {}); }
        break;
      case "response.done":
        if (ev.response?.usage) tokens(ev.response.usage);
        if (liveDirective) { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
        break;
      case "error":
        if (!/cancel|not.?active|no active/i.test(ev.error?.message || "")) status(`Error: ${ev.error?.message || "unknown"}`);
        break;
    }
  };
  const offer = await pc.createOffer();
  await pc.setLocalDescription(offer);
  const r = await fetch(REALTIME_CALLS, {
    method: "POST", body: offer.sdp,
    headers: { Authorization: `Bearer ${sess.secret.value}`, "Content-Type": "application/sdp" },
  });
  if (!r.ok) { status(`WebRTC setup failed: ${r.status}`); stopAll(); return; }
  await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
  status(ptt ? "Connected. Hold Space and greet your patient." : "Connected. Greet your patient.");
  if (ptt) {
    // Push-to-talk: the mic only sends while Space is held; release = commit the turn + reply.
    const track = mic.getAudioTracks()[0];
    track.enabled = false;
    let downAt = 0;
    const down = () => {
      if (downAt) return;
      downAt = performance.now();
      if (patientTalking || waiting) { send({ type: "response.cancel" }); send({ type: "output_audio_buffer.clear" }); waiting = false; if (patientTalking) state.voice.interruptions++; }
      send({ type: "input_audio_buffer.clear" });
      fetchVariants();
      track.enabled = true;
      $("ptt").classList.add("on"); status("● Recording… release Space to send");
    };
    const up = () => {
      if (!downAt) return;
      const held = performance.now() - downAt; downAt = 0;
      $("ptt").classList.remove("on");
      const releasedAt = performance.now();
      setTimeout(() => {                                 // keep 200 ms so the last syllable is not cut
        track.enabled = false;
        if (held < 300) { send({ type: "input_audio_buffer.clear" }); status("Too short. Hold Space while you speak."); return; }
        send({ type: "input_audio_buffer.commit" });     // transcription starts now
        userEnd = speechStopped = transcribed = releasedAt;
        // Human-like gap: draw a target from real consultations, wait only the part the model won't fill.
        status("Patient thinking…");
        planFor("").then((plan) => {                     // transcript not ready yet: plan without it
          target = plan?.gap_ms ?? sampleGap();
          const extra = Math.max(0, target - (performance.now() - releasedAt) - modelMs);
          setTimeout(() => respond(plan), extra);
        });
      }, 200);
    };
    const typing = (e) => /INPUT|TEXTAREA|SELECT/.test(e.target.tagName);
    const kd = (e) => { if (e.code === "Space" && !typing(e)) { e.preventDefault(); if (!e.repeat) down(); } };
    const ku = (e) => { if (e.code === "Space" && !typing(e)) { e.preventDefault(); up(); } };
    window.addEventListener("keydown", kd); window.addEventListener("keyup", ku);
    $("ptt").hidden = false;
    $("ptt").onpointerdown = down; $("ptt").onpointerup = up; $("ptt").onpointerleave = up;
    state.pttOff = () => { window.removeEventListener("keydown", kd); window.removeEventListener("keyup", ku); $("ptt").hidden = true; };
  }
  state.liveTimer = setTimeout(() => { stopAll(); status("Live voice stopped after 10 min to save credits. Start again to continue."); }, LIVE_MAX_MS);
}

// ---------- live voice without OpenAI: browser speech recognition -> text turn -> browser speech ----------
// Turn-based (no barge-in): the mic is off while the patient speaks, so it never hears itself.
// Note: Chrome's recognition sends the audio to Google's speech service.
async function startBrowserLive() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { status("Browser voice needs Chrome or Edge (Web Speech API). Use the text box."); return; }
  busy(true, "live");
  state.stop = false;
  const { patient } = sel();
  const rec = new SR();
  rec.lang = "en-US"; rec.interimResults = false; rec.continuous = false; rec.maxAlternatives = 1;
  state.rec = rec;
  const listen = () => new Promise((res, rej) => {
    let heard = "", ended = 0;
    rec.onresult = (e) => { heard = Array.from(e.results).map((r) => r[0].transcript).join(" ").trim(); };
    rec.onspeechend = () => { ended = performance.now(); };
    rec.onerror = (e) => (["no-speech", "aborted"].includes(e.error) ? res({ heard: "", ended }) : rej(new Error(`Speech recognition: ${e.error}`)));
    rec.onend = () => res({ heard, ended: ended || performance.now() });
    rec.start();
  });
  if (!state.history.length) {
    const o = await (await api("/api/patient_turn", { patient, history: [] })).json();
    say("doctor", "(enters)"); say("patient", o.speech, patient);
    await browserSpeak(o.speech, patient);
  }
  while (!state.stop) {
    status("Listening… speak now (browser speech recognition)");
    const { heard, ended } = await listen();
    if (state.stop) break;
    if (!heard) { await new Promise((r) => setTimeout(r, 300)); continue; } // silence: listen again
    say("doctor", heard, "you");
    status("Patient thinking…");
    const p = await (await api("/api/patient_turn", { patient, history: state.history })).json();
    if (state.stop) break;
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    status("Patient speaking…");
    await browserSpeak(p.speech, patient, () => latency(Math.round(performance.now() - ended), "voice→voice (browser)"));
  }
}

// ---------- auto demo: AI doctor <-> AI patient, two voices ----------
async function runAuto() {
  busy(true, "auto");
  state.stop = false;
  const { patient, doctor } = sel();
  for (let i = 0; i < 24 && !state.stop; i++) {
    status("Doctor thinking…");
    const d = await (await api("/api/doctor_turn", { patient, doctor, history: state.history })).json();
    say("doctor", d.speech, `${doctor} · ${d.ms} ms`);
    await speak(d.speech, "doctors", doctor);
    if (state.stop) break;
    status("Patient thinking…");
    const t0 = performance.now();
    const p = await (await api("/api/patient_turn", { patient, doctor, history: state.history })).json();
    latency(Math.round(performance.now() - t0), "text turn");
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    await speak(p.speech, "patients", patient);
    if (/goodbye/i.test(d.speech)) break;
  }
  status("Auto demo finished.");
  busy(false);
}

// ---------- text fallback ----------
async function sendText(e) {
  e.preventDefault();
  const q = $("textin").value.trim();
  if (!q) return;
  $("textin").value = "";
  const { patient } = sel();
  if (!state.history.length) say("doctor", "(enters)"), say("patient", (await (await api("/api/patient_turn", { patient, history: [] })).json()).speech, patient);
  say("doctor", q, "typed");
  const t0 = performance.now();
  const p = await (await api("/api/patient_turn", { patient, history: state.history })).json();
  latency(Math.round(performance.now() - t0), "text turn");
  say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
  markFacts(p.fact_ids);
  if ($("speak").checked) speak(p.speech, "patients", patient);
}

function stopAll() {
  state.stop = true;
  clearTimeout(state.liveTimer); state.liveTimer = null;
  if (state.pttOff) { state.pttOff(); state.pttOff = null; }
  if (state.cleanup) { state.cleanup(); state.cleanup = null; }
  if (state.meter) { clearInterval(state.meter.timer); state.meter.ctx.close(); state.meter = null; }
  if (state.rec) { state.rec.abort(); state.rec = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  busy(false);
  status("Stopped.");
  saveVisit();
}

// ---------- visit memory + trust meter (vip/memory.py, docs/04-plan/patient-realism-roadmap.md §2) ----------
function trustMeter() {
  const v = state.voice || {}, s = v.trustStart, n = v.trust ?? s;
  if (s == null) { $("trust").textContent = "–"; return; }
  const d = (n - s), sign = d >= 0 ? "+" : "";
  // Students are graded on trust GAINED, so a hostile start (bad previous visit) never penalises them.
  $("trust").textContent = `start ${s.toFixed(2)} → now ${n.toFixed(2)} (${sign}${d.toFixed(2)})`;
}
function remember() {
  const t = $("toast");
  t.textContent = `${state.cfg.patient_name || "The patient"} will remember that.`;
  t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => { t.hidden = true; }, 2200);
}
async function saveVisit() {
  const v = state.voice;
  if (!v?.live) return;
  v.live = false;
  const lines = state.history.filter((h) => h.role === "doctor" && h.text !== "(enters)").map((h) => h.text);
  if (lines.length < 2 || v.trust == null) return;                // nothing worth remembering
  try {
    const r = await (await api("/api/memory", { patient: $("patient").value, doctor: $("doctor_name").value,
      trust_start: v.trustStart, trust_end: v.trust, facts: [...state.facts], doctor_lines: lines,
      interruptions: v.interruptions })).json();
    status(`Stopped. Visit remembered: next "returning" visit starts at trust ${r.trust_end}.`);
  } catch { /* memory is optional */ }
}

async function save() {
  const r = await (await api("/api/log", { mode: state.mode === "idle" ? "session" : state.mode, ...sel(), history: state.history, latencies: state.latencies, facts: [...state.facts], leaks: state.leaks, tokens: state.tok, plans: state.plans })).json();
  status(`Saved logs/${r.saved}`);
}

async function init() {
  const cfg = await (await api("/api/config")).json();
  state.cfg = cfg;
  const note = cfg.fake
    ? "Offline mode: no model key, replies are stubs. Add a key with ./container.bash -r (or .\\container.ps1 -r)."
    : !cfg.openai_voice
      ? `No OpenAI key: replies come from ${cfg.text_provider} (${cfg.text_model}); voice uses the browser's built-in speech (free, more delay, no barge-in).`
      : "";
  $("banner").textContent = note;
  $("banner").hidden = !note;
  cfg.patients.forEach((p) => $("patient").add(new Option(p.label, p.id)));
  cfg.doctors.forEach((d) => $("doctor").add(new Option(d.label, d.id)));
  cfg.case.facts.forEach((f) => { const li = document.createElement("li"); li.dataset.id = f.id; li.textContent = `${f.id} · ${f.topic} (tier ${f.tier})`; $("facts").append(li); });
  const guard = (fn) => () => fn().catch((err) => { status(err.message); busy(false); });
  $("live").onclick = guard(startLive);
  $("auto").onclick = guard(runAuto);
  $("stop").onclick = stopAll;
  $("save").onclick = guard(save);
  $("textform").onsubmit = (e) => sendText(e).catch((err) => status(err.message));
}
init();
