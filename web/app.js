// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback,
// visit memory + trust gain meter, and real-time WebGL2 Human Patient Avatar driven by persona & adaptive trust vectors.
import { createPatientAvatar } from "/static/avatar-sdk.js";
import { preloadModels3D, pickModel3D } from "/static/avatar-3d.js";
import { createAnimatedStage } from "/static/animated.js";

const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const state = {
  history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, rec: null, stop: false, cfg: null,
  tok: { in: 0, cached: 0, out: 0 }, liveTimer: null, leaks: [], plans: [],
  avatar: null, trustState: {}, voice: null,
};
// Cost guard: a live OpenAI voice session ends itself after this long (a forgotten open mic in a
// noisy room keeps triggering paid replies).
const LIVE_MAX_MS = 10 * 60 * 1000;

const EMOTION_LABELS = {
  guarded: "guarded",
  wry_deflecting: "dry deflection",
  anxious: "anxious / worried",
  puzzled: "puzzled by jargon",
  ashamed: "hesitant / guarded",
  vulnerable: "vulnerable",
  relieved: "opening up",
  attentive: "engaged",
};

function renderAvatarHud(avState, identity) {
  if (!avState) return;
  if (identity) {
    $("avatar-name").textContent = `${identity.name || "Patient"}, ${identity.age ?? 58}`;
    const jobShort = (identity.job || "").split(",")[0] || identity.gender || "";
    $("avatar-sub").innerHTML = `${jobShort} · <span id="avatar-phase">${avState.nonverbal?.phase || "idle"}</span>`;
  } else if ($("avatar-phase")) {
    $("avatar-phase").textContent = avState.nonverbal?.phase || "idle";
  }

  const pill = $("avatar-emotion");
  const em = avState.emotion || "attentive";
  pill.textContent = EMOTION_LABELS[em] || em;
  pill.className = "emotion-pill" + (
    em === "anxious" || em === "vulnerable" ? " alert" :
    em === "puzzled" || em === "wry_deflecting" || em === "ashamed" ? " warn" : ""
  );

  const trust = avState.trust ?? 0.35;
  $("trust-num").textContent = trust.toFixed(2);
  $("trust-fill").style.width = `${Math.round(trust * 100)}%`;

  const theta = avState.unlocks?.theta_by_tier || {};
  if (theta["2"] != null) $("theta2-tick").style.left = `${Math.round(theta["2"] * 100)}%`;
  if (theta["3"] != null) $("theta3-tick").style.left = `${Math.round(theta["3"] * 100)}%`;

  const tv = avState.trust_vector || {};
  if (tv.rapport != null) $("tv-rap").textContent = tv.rapport.toFixed(2);
  if (tv.emotional_safety != null) $("tv-saf").textContent = tv.emotional_safety.toFixed(2);
  if (tv.clinical_confidence != null) $("tv-cli").textContent = tv.clinical_confidence.toFixed(2);

  const phase = avState.nonverbal?.phase || "idle";
  const card = $("avatar-card");
  card.classList.toggle("speaking", phase === "speaking");
  card.classList.toggle("listening", phase === "listening");
}

function setAvatarPhase(phase) {
  state.avatar?.setPhase(phase);
  if ($("avatar-phase")) $("avatar-phase").textContent = phase;
  const card = $("avatar-card");
  card.classList.toggle("speaking", phase === "speaking");
  card.classList.toggle("listening", phase === "listening");
}

async function syncPersonaAndVisitPreview() {
  const patientId = $("patient").value;
  const visit = $("visit")?.value || "fresh";
  const entry = state.cfg?.patients?.find((p) => p.id === patientId);
  const spec = entry?.avatar;
  if (!spec) return;

  let startTrust = spec.persona.trust_start;
  if (visit === "good") startTrust = 0.75;
  else if (visit === "bad") startTrust = 0.15;
  else if (visit === "remembered") {
    try {
      const m = await (await api(`/api/memory?case=${caseOf(patientId)}&patient=${encodeURIComponent(patientId)}&doctor=${encodeURIComponent($("doctor_name")?.value || "student")}`)).json();
      if (m.memory?.trust_end != null) startTrust = m.memory.trust_end;
    } catch {}
  }

  state.avatar?.applyServerSpec(spec);
  state.avatar?.update({ trust: startTrust, empathy: visit === "good", judgemental: visit === "bad" });
  const snap = state.avatar?.getSnapshot()?.state || spec.state;
  state.trustState = { trust: snap.trust, trust_vector: snap.trust_vector };
  state.voice = { live: false, trustStart: snap.trust, trust: snap.trust, interruptions: 0, visit };
  trustMeter();
  renderAvatarHud(snap, spec.identity);
}

// ---------- mic cleaning (design: docs/04-plan/voice-noise.md) ----------
const NS = "/static/vendor/noise-suppressor/";
let _nsLibPromise = null;
let _rnnoiseWasmPromise = null;
async function cleanMic(raw, mode) {
  if (mode === "browser" || mode === "off") return { stream: raw, info: { label: mode === "off" ? "raw" : "browser filter", close() {} } };
  try {
    _nsLibPromise = _nsLibPromise || import(NS + "index.js");
    const lib = await _nsLibPromise;
    const ctx = new AudioContext({ sampleRate: 48000 });           // RNNoise expects 48 kHz
    const src = ctx.createMediaStreamSource(raw);
    const dest = ctx.createMediaStreamDestination();
    const chain = [];
    if (mode === "rnnoise") {
      _rnnoiseWasmPromise = _rnnoiseWasmPromise || lib.loadRnnoise({ url: NS + "rnnoise.wasm", simdUrl: NS + "rnnoise_simd.wasm" });
      const [, , wasmBinary] = await Promise.all([
        ctx.audioWorklet.addModule(NS + "rnnoise/workletProcessor.js"),
        ctx.audioWorklet.addModule(NS + "noiseGate/workletProcessor.js"),
        _rnnoiseWasmPromise,
      ]);
      chain.push(new lib.RnnoiseWorkletNode(ctx, { maxChannels: 1, wasmBinary }));
    } else {
      await ctx.audioWorklet.addModule(NS + "noiseGate/workletProcessor.js");
    }
    chain.push(new lib.NoiseGateWorkletNode(ctx, { openThreshold: +$("gateDb").value, closeThreshold: +$("gateDb").value - 7, holdMs: 350, maxChannels: 1 }));
    chain.reduce((a, n) => (a.connect(n), n), src).connect(dest);
    return { stream: dest.stream, info: { label: mode === "rnnoise" ? "RNNoise + gate" : "gate", close() { chain.forEach((n) => n.destroy?.()); ctx.close(); } } };
  } catch (err) {
    console.warn("Mic cleaning unavailable, using the browser filter:", err);
    return { stream: raw, info: { label: "raw (filter failed to load)", close() {} } };
  }
}

const GAP_Q = [[0.1, 235], [0.25, 235], [0.5, 517], [0.75, 904], [0.9, 1353]];
function sampleGap() {
  const u = 0.1 + Math.random() * 0.8;
  for (let i = 1; i < GAP_Q.length; i++) {
    const [q0, g0] = GAP_Q[i - 1], [q1, g1] = GAP_Q[i];
    if (u <= q1) return Math.round(g0 + (g1 - g0) * (u - q0) / (q1 - q0));
  }
  return GAP_Q[GAP_Q.length - 1][1];
}
let modelMs = 550;

const HOLD_MS = 2200;
const FILLERS = new Set(["um", "uh", "uhm", "umm", "erm", "er", "ah", "eh", "hmm", "hm", "mm", "mhm", "mmm", "oh", "huh"]);
const OPEN_ENDS = new Set(["a", "an", "the", "and", "or", "but", "so", "to", "of", "in", "on", "with", "your", "my",
  "for", "about", "because", "like", "if", "any", "is", "are", "do", "does", "did", "have", "has", "was", "when", "that",
  "it's", "that's", "there's", "don't", "doesn't", "didn't", "can't", "won't", "just", "other", "else"]);
const CONTINUATION_START = /^(and|or|but|also|else|so|because|except|other than|plus)\b/i;
function turnKind(text = "") {
  const trimmed = text.trim();
  const words = (trimmed.toLowerCase().match(/[a-z']+/g) || []);
  if (!words.length || words.every((w) => FILLERS.has(w))) return "noise";
  if (/\?\s*$/.test(trimmed)) return "complete";
  if (/(\.\.\.|…)\s*$/.test(trimmed)) return "incomplete";
  return OPEN_ENDS.has(words[words.length - 1]) ? "incomplete" : "complete";
}

function micMeter(stream) {
  const ctx = new AudioContext();
  const an = ctx.createAnalyser();
  an.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(an);
  const buf = new Float32Array(an.fftSize);
  const m = { lastVoice: 0, paused: false, floor: 0.01, timer: null, ctx };
  m.timer = setInterval(() => {
    if (m.paused) return;
    an.getFloatTimeDomainData(buf);
    let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    const rms = Math.sqrt(sum / buf.length);
    m.floor = Math.min(0.05, m.floor * 0.995 + (rms < m.floor * 2 ? rms * 0.005 : 0));
    if (rms > Math.max(0.02, m.floor * 3)) m.lastVoice = performance.now();
  }, 20);
  return m;
}

function tokens(u) {
  state.tok.in += u.input_tokens || 0;
  state.tok.cached += u.input_token_details?.cached_tokens || 0;
  state.tok.out += u.output_tokens || 0;
  $("tok").textContent = `in ${state.tok.in} (cached ${state.tok.cached}) · out ${state.tok.out}`;
}

function caseOf(patientId) {  // each patient persona belongs to one case (config.patients[].case)
  return state.cfg?.patients?.find((p) => p.id === patientId)?.case || "chest_pain";
}

// The case as the selected persona lives it (server: config.patient_cases, vip/casting.py).
function caseView(patientId) {
  return state.cfg?.patient_cases?.[patientId] || state.cfg?.cases?.[caseOf(patientId)] || state.cfg?.case;
}

// A new consultation: switching patient (or visit) or starting a call / auto demo must not carry the
// previous patient's transcript, facts, leaks or engine state over.
function resetSession() {
  Object.assign(state, { history: [], latencies: [], leaks: [], plans: [], gateText: undefined,
                         tok: { in: 0, cached: 0, out: 0 } });
  state.facts.clear();
  factNodes.forEach((li) => li.classList.remove("on", "leak"));
  $("transcript")?.replaceChildren();
  for (const id of ["lat", "nat", "trust", "tok"]) if ($(id)) $(id).textContent = "–";
  state.left = false;
  $("mood").textContent = "calm";
  $("remote").muted = false;
  $("textin").disabled = false;
  $("banner").textContent = state.bannerNote || ""; $("banner").hidden = !state.bannerNote;
}

// Walk-out (server-decided, vip/mood.py): the exit line is a PRE-RECORDED clip (web/exit/), never model-generated.
function playExitClip(mood, patient) {
  return new Promise((res) => {
    const fallback = () => browserSpeak(mood.exit_line, patient).then(res, res);
    if (!mood.exit_audio) return fallback();
    const a = new Audio("/static/" + mood.exit_audio);
    a.onended = () => res(); a.onerror = fallback;
    a.play().catch(fallback);
  });
}
function leftBanner(mood) {
  const note = `Patient left the consultation. ${mood.reason || ""} Press Restart consultation for a new one.`;
  $("banner").textContent = note; $("banner").hidden = false;
  status(note);
  $("restart").focus();
}
function setMood(m) { if (m?.name) $("mood").textContent = m.name; }

async function api(path, body) {
  if (body && body.patient && !body.case) body = { ...body, case: caseOf(body.patient) };
  const r = await fetch((window.VIP_API || "") + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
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
  if (role === "patient") updateNaturalness();
}

function updateNaturalness() {
  const el = $("nat");
  if (!el) return;
  const turns = state.history.filter((h) => h.role === "patient").map((h) => h.text).slice(1);
  if (!turns.length) return;
  const latencies_ms = state.latencies.map((l) => l.ms);
  api("/api/naturalness", { turns, latencies_ms }).then((r) => r.json()).then((d) => {
    if (d.score == null) return;
    const m = d.metrics || {};
    const parts = [`${d.score}/100`];
    if (m.words_per_turn) parts.push(`${m.words_per_turn.ours}w/turn`);
    if (m.short_turns) parts.push(`${Math.round(m.short_turns.ours * 100)}% short`);
    if (m.filler_rate) parts.push(`${m.filler_rate.ours} fillers/100w`);
    el.textContent = parts.join(" · ");
  }).catch(() => {});
}

function latency(ms, label) {
  state.latencies.push({ ms, label });
  const xs = state.latencies.map((l) => l.ms).sort((a, b) => a - b);
  const pct = (p) => xs[Math.min(xs.length - 1, Math.floor(p * xs.length))];
  $("lat").textContent = `last ${ms} ms (${label}) · P50 ${pct(0.5)} · P95 ${pct(0.95)} · n=${xs.length}`;
}

const factNodes = new Map();
function markFacts(ids = []) {
  for (const id of ids) {
    state.facts.add(id);
    factNodes.get(id)?.classList.add("on");
  }
}

function markLeaks(ids = []) {
  for (const id of ids) {
    if (!state.leaks.includes(id)) state.leaks.push(id);
    factNodes.get(id)?.classList.add("leak");
  }
}

function status(s) { $("status").textContent = s; }
function busy(on, mode) {
  state.mode = on ? mode : "idle";
  $("live").disabled = $("auto").disabled = $("anim").disabled = on;
  $("stop").disabled = !on;
}
const sel = () => ({ patient: $("patient").value, doctor: $("doctor").value });

// ---------- browser speech (no OpenAI key): Web Speech API synthesis + recognition ----------
// Per-persona pitch/rate and a preferred voice kind; each persona gets a different installed voice.
const VOICE_STYLE = {
  downplayer: { pitch: 0.7, rate: 0.93, g: "male", n: 0 }, anxious: { pitch: 1.1, rate: 1.18, g: "male", n: 1 },
  thorough: { pitch: 1.1, rate: 1.0, g: "female", n: 0 }, rushed: { pitch: 0.9, rate: 1.3, g: "male", n: 2 },
};
const FEMALE_VOICE = /zira|hazel|susan|samantha|victoria|karen|moira|tessa|female|libby|sonia|jenny|aria|google uk english female/i;
function pickBrowserVoice(st, taken) {
  const all = speechSynthesis.getVoices().filter((v) => /^en/i.test(v.lang));
  const want = all.filter((v) => (FEMALE_VOICE.test(v.name) ? "female" : "male") === st.g);
  const pool = want.length ? want : all;
  return pool.length ? pool[st.n % pool.length] : null;
}
function browserSpeak(text, persona, onstart, kind = "patients") {
  if (!("speechSynthesis" in window) || !text) return Promise.resolve();
  const st = VOICE_STYLE[persona] || { pitch: 1, rate: 1, n: 0 };
  const u = new SpeechSynthesisUtterance(text);
  const bv = pickBrowserVoice(st);
  if (bv) u.voice = bv;
  u.lang = "en-US"; u.pitch = st.pitch; u.rate = st.rate;
  if (kind === "patients") state.avatar?.notifySpeechSynthesis(u, text);
  else setAvatarPhase("listening");
  return new Promise((res) => {
    u.onstart = () => {
      if (kind === "patients") setAvatarPhase("speaking");
      onstart && onstart();
    };
    const done = () => { if (kind === "patients") setAvatarPhase("idle"); res(); };
    u.onend = done; u.onerror = done;
    speechSynthesis.speak(u);
  });
}

async function speak(text, kind, persona) {
  if (!state.cfg.openai_voice) return browserSpeak(text, persona, null, kind);
  if (kind === "doctors") setAvatarPhase("listening");
  const r = await api("/api/tts", { text, kind, persona });
  const blob = await r.blob();
  if (!blob.size) return browserSpeak(text, persona, null, kind);
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  if (kind === "patients") {
    state.avatar?.connectAudioElement(audio);
    setAvatarPhase("speaking");
  }
  await new Promise((res) => {
    const done = () => { URL.revokeObjectURL(url); if (kind === "patients") setAvatarPhase("idle"); res(); };
    audio.onended = done; audio.onerror = done; audio.play().catch(done);
  });
}

// ---------- live voice: browser <-> realtime model over WebRTC ----------
async function startLive() {
  resetSession();
  if (!state.cfg.openai_voice) return startBrowserLive();
  busy(true, "live");
  status("Requesting session & mic…");
  const { patient } = sel();
  const ptt = $("turnmode").value === "ptt";
  const filter = $("filter").value;
  // Parallelize session minting, persona preview, and mic setup to cut connection latency.
  const micSetup = navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: filter === "browser", autoGainControl: true },
  }).then((raw) => cleanMic(raw, filter).then((cleaned) => ({ raw, ...cleaned })));
  const [, sess, micRes] = await Promise.all([
    syncPersonaAndVisitPreview(),
    api("/api/realtime/session", {
      patient, vad: ptt ? "none" : $("vad").value, silence_ms: +$("silence").value,
      threshold: +$("threshold").value, noise: $("mic").value,
      visit: $("visit").value, doctor: $("doctor_name").value, engine: true, profile: $("profile").value,
    }).then((r) => r.json()),
    micSetup,
  ]);
  const { stream: mic, info, raw } = micRes;
  if (sess.secret.fake) {
    info.close();
    raw.getTracks().forEach((t) => t.stop());
    status("Offline mode: live voice needs OPENAI_API_KEY. Use the text box.");
    busy(false);
    return;
  }
  // Disclosure gate (vip/engine.py): its state is echoed back each turn; memory facts start as said.
  let gateState = { said: sess.said || {}, ...(sess.trust_start != null ? { trust: sess.trust_start } : {}) };
  let cutIn = false, pttHeard = () => {};
  // No gate answer is safe: the session prompt holds only cover lines.
  const GATE_DOWN = "No new medical facts for this reply: a private topic gets its cover line, deny nothing. Everyday questions, your own guesses and feelings: just answer as yourself, concretely.";
  // Echo = most of the transcript's words come from the transcriber's hint text (it can start mid-hint).
  const hintWords = new Set((sess.transcribe_prompt || "").toLowerCase().match(/[a-z]+/g) || []);
  const echoesPrompt = (t = "") => { const w = t.toLowerCase().match(/[a-z]+/g) || [];
    return w.length >= 4 && w.filter((x) => hintWords.has(x)).length / w.length >= 0.7; };
  const pc = new RTCPeerConnection();
  state.pc = pc;
  pc.ontrack = (e) => {
    $("remote").srcObject = e.streams[0];
    state.avatar?.connectAudioStream(e.streams[0]);
  };
  state.cleanup = () => { info.close(); raw.getTracks().forEach((t) => t.stop()); };
  status(`Mic: ${info.label}. Connecting…`);
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  const meter = micMeter(mic);
  state.meter = meter;
  let patientTalking = false;
  let lastSentSpeed = null;
  const dc = pc.createDataChannel("oai-events");
  const send = (ev) => { if (dc.readyState === "open") dc.send(JSON.stringify(ev)); };
  const audio = $("remote");
  let leave = null;
  // Server-decided walk-out: cut the model off FIRST (cancel pending/streaming response, clear its audio, mic off),
  // play the pre-recorded exit clip, then hard stop (web/exit.js). The model never generates the exit.
  const exit = makeExitController({
    cancelModel: () => {
      clearTimeout(hold); hold = null; clearTimeout(gapTimer); gapTimer = null; turnSeq++; waiting = false;
      send({ type: "response.cancel" }); send({ type: "output_audio_buffer.clear" });
      pc.getSenders().forEach((snd) => snd.track && snd.track.stop());
    },
    muteRemote: () => { audio.muted = true; },
    showExitLine: () => say("patient", leave.exit_line, patient),
    playClip: () => playExitClip(leave, patient),
    hardStop: () => { stopAll(); leftBanner(leave); },
  });
  const walkOut = (mood) => { if (exit.started) return; leave = mood; setMood(mood); exit.trigger(); };

  let speechStopped = 0, userEnd = 0, transcribed = 0, asked = 0, waiting = false, hold = null, gapTimer = null, target = 0;
  let userSpeaking = false, turnSeq = 0;
  let currentPatientTranscript = "", cutOffDraft = "", lastDoctorTurn = { text: "", at: 0 };
  // Visit memory (vip/memory.py): a returning patient starts from the remembered trust.
  let voiceState = sess.trust_start != null ? { trust: sess.trust_start } : { ...state.trustState };
  let planN = 0, liveDirective = null, prefetch = null, pending = "";
  let freshText = "";          // the doctor's words not yet applied to the engine state (mood counts these once)
  const gateFor = (question, interrupted) => Promise.race([
    api("/api/engine/turn", { patient, question, interrupted, fresh: freshText || question, state: gateState, voice: voiceState }).then((r) => r.json()),
    new Promise((r) => setTimeout(() => r(null), 600)),
  ]).catch(() => null);
  const fallbackStart = state.trustState?.trust ?? null;
  state.voice = {
    live: true,
    trustStart: sess.trust_start ?? fallbackStart,
    trust: sess.trust_start ?? fallbackStart,
    interruptions: 0,
    visit: sess.visit,
  };
  if (sess.trust_start != null) {
    state.avatar?.update({ trust: sess.trust_start });
    const snap = state.avatar?.getSnapshot()?.state;
    if (snap) {
      state.trustState = { trust: snap.trust, trust_vector: snap.trust_vector };
      renderAvatarHud(snap);
    }
  }
  if (sess.visit && sess.visit !== "fresh") status(`Returning patient (${sess.visit}); trust starts at ${sess.trust_start}.`);
  trustMeter();

  const fetchVariants = () => (prefetch = api("/api/voice/plan", { patient, state: voiceState, variants: true })
    .then((r) => r.json()).catch(() => null));
  const planFor = async (question) => {
    const pv = await Promise.race([prefetch, new Promise((r) => setTimeout(() => r(null), 120))]);
    if (!pv) return null;
    const q = question.toLowerCase(), pt = pv.patterns;
    const key = [new RegExp(pt.sensitive, "i").test(q), new RegExp(pt.empathy, "i").test(q),
      pt.jargon.some((j) => q.includes(j.toLowerCase()))].map(Number).join("");
    if (state.voice.trustStart == null) state.voice.trustStart = pv.traits?.trust_start ?? null;
    return pv.variants[key];
  };
  const respond = (plan, gate, resumedFrom = "") => {
    clearTimeout(hold); hold = null;
    clearTimeout(gapTimer); gapTimer = null;
    pending = "";
    if (gate?.state) { gateState = gate.state; freshText = ""; }
    setMood(gate?.mood);
    if (liveDirective) { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
    const av = gate?.avatar || plan?.avatar;
    if (plan) {
      const before = state.voice.trust ?? state.voice.trustStart;
      voiceState = { ...plan.state, trust_vector: av?.trust_vector };
      if (state.voice.trustStart == null) state.voice.trustStart = plan.state.trust;
      state.voice.trust = plan.state.trust;
      state.trustState = { trust: plan.state.trust, trust_vector: av?.trust_vector };
      trustMeter();
      if (before != null && Math.abs(plan.state.trust - before) >= 0.05) remember();
      if (av) {
        state.avatar?.applyServerSpec(av);
        renderAvatarHud(av);
      }
      if (plan.speed && plan.speed !== lastSentSpeed && !patientTalking) {
        lastSentSpeed = plan.speed;
        send({ type: "session.update", session: { type: "realtime", audio: { output: { speed: plan.speed } } } });
      }
      state.plans.push({
        speed: plan.speed, voice_emotion: plan.emotion, opener: plan.opener, gap_ms: plan.gap_ms, trust: plan.state.trust,
        sensitive: plan.sensitive, emotion: av?.emotion,
      });
    }
    const continuityNote = resumedFrom
      ? `The doctor spoke while you were mid-sentence (you had started saying: "${resumedFrom}"). Pause-and-flow naturally: address what the doctor just added AND smoothly finish your interrupted thought without awkwardly repeating words you already said.`
      : "";
    // A conversation item, not response.create instructions: those would replace the session prompt.
    liveDirective = `vd${++planN}`;
    send({ type: "conversation.item.create", item: { id: liveDirective, type: "message", role: "system",
      content: [{ type: "input_text", text: [gate?.note || GATE_DOWN, continuityNote, recentLines(), plan?.directive].filter(Boolean).join("\n\n") }] } }); // delivery last = most salient
    currentPatientTranscript = "";
    setAvatarPhase("thinking");
    asked = performance.now(); waiting = true; status("Patient thinking…");
    send({ type: "response.create" });
  };
  const respondAfterGap = async (question) => {
    if (exit.started) return;
    const seq = ++turnSeq;
    const interrupted = cutIn; cutIn = false;
    const resumedFrom = cutOffDraft; cutOffDraft = "";
    // /api/engine/turn already returns the synchronized delivery plan + avatar state; fall back to
    // prefetched variants only if the gate timed out.
    const gate = await gateFor(question, interrupted);
    if (seq !== turnSeq || userSpeaking) {
      // Doctor started speaking again while gate was in-flight: preserve continuity & wait for them.
      if (resumedFrom && !cutOffDraft) cutOffDraft = resumedFrom;
      if (interrupted) cutIn = true;
      return;
    }
    if (gate?.left) { walkOut(gate.mood); return; }   // the server decided: no model reply, exit clip, hard stop
    const plan = gate?.plan || (await planFor(question));
    if (seq !== turnSeq || userSpeaking) {
      if (resumedFrom && !cutOffDraft) cutOffDraft = resumedFrom;
      if (interrupted) cutIn = true;
      return;
    }
    target = plan?.gap_ms ?? sampleGap();
    const realEnd = speechStopped - (+$("silence").value || 550);
    const extra = Math.max(0, target - (performance.now() - realEnd) - modelMs);
    if (extra > 0) {
      setAvatarPhase("thinking");
      clearTimeout(gapTimer);
      gapTimer = setTimeout(() => {
        gapTimer = null;
        if (seq === turnSeq && !userSpeaking) respond(plan, gate, resumedFrom);
      }, extra);
    } else {
      respond(plan, gate, resumedFrom);
    }
  };
  dc.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    if (exit.started) return;          // once the exit starts, nothing the model still does is processed or heard
    switch (ev.type) {
      case "input_audio_buffer.speech_started":
        userSpeaking = true;
        turnSeq++;
        clearTimeout(hold); hold = null;
        clearTimeout(gapTimer); gapTimer = null;
        if (waiting && !patientTalking) {
          // Model hasn't started speaking yet: cancel silently so it never talks over the doctor.
          send({ type: "response.cancel" });
          waiting = false;
        }
        if (patientTalking) audio.volume = 0.08; // nearly silent pause while doctor speaks
        setAvatarPhase("listening");
        status("Listening…"); break;
      case "input_audio_buffer.speech_stopped":
        userSpeaking = false;
        speechStopped = performance.now();
        userEnd = meter.lastVoice && speechStopped - meter.lastVoice < 5000 ? meter.lastVoice : speechStopped;
        break;
      case "conversation.item.input_audio_transcription.completed": {
        transcribed = performance.now();
        if (ptt) {
          const real = !echoesPrompt(ev.transcript) && turnKind(ev.transcript) !== "noise";
          if (real) say("doctor", ev.transcript.trim(), "you");
          pttHeard(real ? ev.transcript.trim() : "");
          break;
        }
        const rawText = (ev.transcript || "").trim();
        const kind = echoesPrompt(rawText) ? "noise" : turnKind(rawText);
        if (kind === "noise") {
          send({ type: "conversation.item.delete", item_id: ev.item_id });
          audio.volume = 1;
          if (!patientTalking) {
            if (pending && !userSpeaking) {
              const q = pending;
              hold = setTimeout(() => respondAfterGap(q), 400);
            } else {
              status("Listening…"); setAvatarPhase("idle");
            }
          }
          break;
        }
        say("doctor", rawText, "you");
        freshText = `${freshText} ${rawText}`.trim();
        if (patientTalking || waiting) {
          if (patientTalking && currentPatientTranscript.trim()) {
            cutOffDraft = currentPatientTranscript.trim();
          }
          send({ type: "response.cancel" });
          send({ type: "output_audio_buffer.clear" });
          waiting = false;
          if (patientTalking) {
            state.voice.interruptions++;
            cutIn = true;
            setAvatarPhase("interrupted");
          }
        }
        audio.volume = 1;
        // If this fragment continues the doctor's previous turn ("or any pain other than that", "else"),
        // combine it with the previous turn so the engine & model see the full question.
        const isContinuation = !pending && lastDoctorTurn.text
          && (transcribed - lastDoctorTurn.at < 6000)
          && (CONTINUATION_START.test(rawText) || rawText.split(/\s+/).length <= 2);
        const combined = isContinuation ? `${lastDoctorTurn.text} ${rawText}` : rawText;
        lastDoctorTurn = { text: combined, at: transcribed };
        pending = (pending ? `${pending} ${rawText}` : combined).trim();
        if (userSpeaking) {
          status("Listening…");
        } else if (kind === "incomplete") {
          status("Listening… (sounds unfinished)");
          const q = pending;
          hold = setTimeout(() => respondAfterGap(q), HOLD_MS);
        } else {
          respondAfterGap(pending);
        }
        break;
      }
      case "output_audio_buffer.stopped": case "output_audio_buffer.cleared":
        patientTalking = false; meter.paused = false; audio.volume = 1;
        setAvatarPhase("idle");
        break;
      case "output_audio_buffer.started":
      case "response.output_audio.delta":
      case "response.audio.delta":
        if (!patientTalking) { patientTalking = true; meter.paused = true; setAvatarPhase("speaking"); }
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
      case "response.output_audio_transcript.delta":
      case "response.audio_transcript.delta":
        currentPatientTranscript += ev.delta || "";
        break;
      case "response.output_audio_transcript.done":
      case "response.audio_transcript.done":
        currentPatientTranscript = ev.transcript || currentPatientTranscript;
        say("patient", ev.transcript || "…", patient);
        { const q = [...state.history].reverse().find((h) => h.role === "doctor")?.text || "";
          api("/api/tag_facts", { patient, text: ev.transcript || "", question: q }).then((r) => r.json())
            .then((r) => {
              const earned = new Set(state.facts);           // a fact said again after it was earned is no leak
              markFacts(r.fact_ids); markLeaks((r.leaks || []).filter((id) => !earned.has(id)));
              if (r.assistant) { state.critical = (state.critical || []).concat([{ phrase: r.assistant, text: ev.transcript || "" }]); status(`Assistant-style phrase from the patient: "${r.assistant}" (logged).`); }
              if (r.fact_ids?.length) {
                state.avatar?.update({
                  trust: state.trustState.trust,
                  trust_vector: state.trustState.trust_vector,
                  fact_ids: r.fact_ids,
                  phase: patientTalking ? "speaking" : "idle",
                });
                renderAvatarHud(state.avatar?.getSnapshot()?.state);
              }
            }).catch(() => {}); }
        break;
      case "response.done":
        if (ev.response?.usage) tokens(ev.response.usage);
        // A cancelled reply must not delete the note of the reply that replaces it.
        if (liveDirective && ev.response?.status !== "cancelled") { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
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
    const track = mic.getAudioTracks()[0];
    track.enabled = false;
    let downAt = 0;
    const down = () => {
      if (downAt) return;
      downAt = performance.now();
      if (patientTalking || waiting) {
        send({ type: "response.cancel" });
        send({ type: "output_audio_buffer.clear" });
        waiting = false;
        if (patientTalking) state.voice.interruptions++;
        setAvatarPhase("interrupted");
      }
      send({ type: "input_audio_buffer.clear" });
      fetchVariants();
      track.enabled = true;
      setAvatarPhase("listening");
      $("ptt").classList.add("on"); status("● Recording… release Space to send");
    };
    const up = () => {
      if (!downAt) return;
      const held = performance.now() - downAt; downAt = 0;
      $("ptt").classList.remove("on");
      const releasedAt = performance.now();
      setTimeout(() => {
        track.enabled = false;
        if (held < 300) { send({ type: "input_audio_buffer.clear" }); setAvatarPhase("idle"); status("Too short. Hold Space while you speak."); return; }
        // The gate needs the words, so push-to-talk now waits for the transcript (up to 2.5 s).
        const heard = new Promise((res) => { pttHeard = res; setTimeout(() => res(""), 2500); });
        send({ type: "input_audio_buffer.commit" });
        userEnd = speechStopped = transcribed = releasedAt;
        setAvatarPhase("thinking");
        status("Patient thinking…");
        heard.then(async (q) => {
          if (q) freshText = `${freshText} ${q}`.trim();
          const gate = q ? await gateFor(q, false) : null;
          if (gate?.left) { walkOut(gate.mood); return; }
          const plan = gate?.plan || (await planFor(q));
          target = plan?.gap_ms ?? sampleGap();
          const extra = Math.max(0, target - (performance.now() - releasedAt) - modelMs);
          if (extra > 0) setTimeout(() => respond(plan, gate), extra);
          else respond(plan, gate);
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
async function startBrowserLive() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { status("Browser voice needs Chrome or Edge (Web Speech API). Use the text box."); return; }
  busy(true, "live");
  state.stop = false;
  const { patient } = sel();
  await syncPersonaAndVisitPreview();
  state.voice.live = true;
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
    const o = await patientTurn({ patient, history: [], state: state.trustState });
    if (o.avatar) { state.avatar?.applyServerSpec(o.avatar); renderAvatarHud(o.avatar); }
    say("doctor", "(enters)"); say("patient", o.speech, patient);
    await browserSpeak(o.speech, patient, null, "patients");
  }
  while (!state.stop) {
    setAvatarPhase("listening");
    status("Listening… speak now (browser speech recognition)");
    const { heard, ended } = await listen();
    if (state.stop) break;
    if (!heard) { await new Promise((r) => setTimeout(r, 300)); continue; }
    say("doctor", heard, "you");
    setAvatarPhase("thinking");
    status("Patient thinking…");
    const p = await patientTurn({ patient, history: state.history, state: state.trustState });
    if (state.stop) break;
    applyTextAvatarTurn(p);
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    status("Patient speaking…");
    await browserSpeak(p.speech, patient, () => latency(Math.round(performance.now() - ended), "voice→voice (browser)"), "patients");
  }
}

function applyTextAvatarTurn(p) {
  if (!p?.avatar) return;
  const before = state.voice?.trust ?? state.voice?.trustStart ?? state.trustState.trust;
  state.trustState = { trust: p.avatar.trust, trust_vector: p.avatar.trust_vector };
  if (state.voice) {
    if (state.voice.trustStart == null) state.voice.trustStart = before ?? p.avatar.trust;
    state.voice.trust = p.avatar.trust;
    trustMeter();
    if (before != null && Math.abs(p.avatar.trust - before) >= 0.05) remember();
  }
  state.avatar?.applyServerSpec(p.avatar);
  renderAvatarHud(p.avatar);
}

// ---------- auto demo: AI doctor <-> AI patient, two voices ----------
async function runAuto() {
  resetSession();
  busy(true, "auto");
  state.stop = false;
  const { patient, doctor } = sel();
  await syncPersonaAndVisitPreview();
  for (let i = 0; i < 24 && !state.stop; i++) {
    setAvatarPhase("listening");
    status("Doctor thinking…");
    const d = await (await api("/api/doctor_turn", { patient, doctor, history: state.history })).json();
    say("doctor", d.speech, `${doctor} · ${d.ms} ms`);
    await speak(d.speech, "doctors", doctor);
    if (state.stop) break;
    setAvatarPhase("thinking");
    status("Patient thinking…");
    const t0 = performance.now();
    const p = await patientTurn({ patient, doctor, history: state.history, state: state.trustState });
    latency(Math.round(performance.now() - t0), "text turn");
    applyTextAvatarTurn(p);
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    setMood(p.mood);
    if (p.left) { await walkOutText(p.mood, patient); break; }
    await speak(p.speech, "patients", patient);
    if (/goodbye/i.test(d.speech)) break;
  }
  setAvatarPhase("idle");
  status(state.stop ? "Stopped." : "Auto demo finished.");
  busy(false);
}


// ---------- animated photoreal patient (web/animated.js, vip/animated_api.py) ----------
// Same persona engine as text mode: the socket carries the engine's reply, its state, facts, trust and mood; the server adds speech +
// lip-synced frames. Here we only wire those events into the page's existing transcript, facts, HUD and latency panels.
let anim = null;

function animSubmit(text, how) {
  text = (text || "").trim();
  if (!text || state.left || !anim?.isActive()) return;
  say("doctor", text, how);
  anim.say(state.history, state.gateText || {});
}

async function startAnimated() {
  resetSession();
  let st;
  try { st = await (await api("/api/animated/status")).json(); } catch { status("Animated patient backend not reachable."); return; }
  const ids = Object.keys(st.patients || {});
  if (!st.available || !ids.length) {
    status("Animated patient is not installed here. Run it with the isolated environment: see docs/06-prototype/animated-patient.md.");
    return;
  }
  if (!ids.includes($("patient").value)) {            // only patients with a portrait can be animated
    $("patient").value = ids[0];
    $("patient").onchange();
    status(`Animated video is available for: ${ids.map((i) => st.patients[i].label).join(", ")}. Switched.`);
  }
  busy(true, "anim");
  state.stop = false;
  const { patient } = sel();
  await syncPersonaAndVisitPreview();
  state.voice.live = true;
  const opening = { value: true };
  anim = createAnimatedStage({ api, hooks: {
    caseOf, status,
    phase: (p) => setAvatarPhase(p === "speaking" ? "speaking" : p === "listening" ? "listening" : p === "thinking" ? "thinking" : "idle"),
    onHeard: (t) => animSubmit(t, "you"),
    onTurn: (ev) => {
      if (ev.state) state.gateText = ev.state;
      if (ev.avatar?.trust != null) applyTextAvatarTurn({ avatar: ev.avatar });
      setMood(ev.mood);
      markFacts(ev.fact_ids);
      $("avatar-emotion").textContent = `${ev.plan?.dominant || "attentive"} → face: ${ev.plan?.emotion}${ev.plan?.intensity ? ` ${Math.round(ev.plan.intensity * 100)}%` : ""}`;
    },
    onSpeechStart: (t) => {                                  // show the words when the student can hear them, not before
      if (opening.value && !state.history.length) say("doctor", "(enters)");
      opening.value = false;
      const ev = t.ev;
      say("patient", ev.speech, `${patient} · ${(ev.fact_ids || []).join(", ") || "no facts"}`);
      latency(Math.round(t.tAudible - t.speechEnd), "student stops → patient audible");
    },
    onTurnEnd: (t) => {
      const m = t.metrics || {};
      const first = t.tFrame ? Math.round(t.tFrame - t.speechEnd) : null;
      $("anim-stats").textContent = `engine ${m.engine_ms ?? "–"} ms · first speech sent ${m.audio_sent_ms ?? "–"} ms · first frame ${m.first_frame_ms ?? "–"} ms (server) · face moving ${first ?? "–"} ms after you stopped · held frames ${t.held || 0} · phrase gaps ${t.stalls || 0} · render ≈ ${Math.round(anim.renderRate)} fps`;
      if (first != null) latency(first, "student stops → face moving");
      if (t.ev?.left) return;
    },
    onInterrupted: () => { state.history.length && status("Interrupted. Patient stopped talking."); },
    onLeft: (mood) => { state.left = true; $("textin").disabled = true; stopAll(); leftBanner(mood); },
  } });
  await anim.start(patient, { mic: true, headphones: $("anim-headphones").checked });
  status("Animated patient ready: just talk (Chrome), or type below. Esc interrupts.");
  anim.reset();
  anim.say([], state.gateText || {});                        // the patient's opening line
}

// ---------- text fallback ----------
// Text mode + auto demo go through the patient engine loop (gate -> LLM -> validator -> said ledger,
// vip/engine_api.py); the engine's state is kept here and echoed back each turn.
async function patientTurn(body) {
  const j = await (await api("/api/engine/patient_turn", { ...body, state: state.gateText || {} })).json();
  if (j.state) state.gateText = j.state;
  return j;
}

async function sendText(e) {
  e.preventDefault();
  if (state.mode === "auto") { status("Auto demo is running: stop it before typing."); return; }
  const q = $("textin").value.trim();
  if (!q || state.left) return;
  $("textin").value = "";
  if (anim?.isActive()) { animSubmit(q, "typed"); return; }
  const { patient } = sel();
  if (!state.history.length) {
    const o = await patientTurn({ patient, history: [], state: state.trustState });
    if (o.avatar) { state.avatar?.applyServerSpec(o.avatar); renderAvatarHud(o.avatar); }
    say("doctor", "(enters)"); say("patient", o.speech, patient);
  }
  say("doctor", q, "typed");
  setAvatarPhase("thinking");
  const t0 = performance.now();
  const p = await patientTurn({ patient, history: state.history, state: state.trustState });
  latency(Math.round(performance.now() - t0), "text turn");
  applyTextAvatarTurn(p);
  say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
  markFacts(p.fact_ids);
  setMood(p.mood);
  if (p.left) { await walkOutText(p.mood, patient); return; }
  if ($("speak").checked) await speak(p.speech, "patients", patient);
  else setAvatarPhase("idle");
}

// Text mode / auto demo walk-out: the scripted exit line is already in the transcript; play the clip, then lock.
async function walkOutText(mood, patient) {
  if ($("speak").checked || state.mode === "auto") await playExitClip(mood, patient);
  state.left = true;
  $("textin").disabled = true;
  stopAll();
  leftBanner(mood);
}

function stopAll() {
  state.stop = true;
  if (anim?.isActive()) anim.stop();
  clearTimeout(state.liveTimer); state.liveTimer = null;
  if (state.pttOff) { state.pttOff(); state.pttOff = null; }
  if (state.cleanup) { state.cleanup(); state.cleanup = null; }
  if (state.meter) { clearInterval(state.meter.timer); state.meter.ctx.close(); state.meter = null; }
  if (state.rec) { state.rec.abort(); state.rec = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  setAvatarPhase("idle");
  busy(false);
  status("Stopped.");
  saveVisit();
}

// ---------- visit memory + trust meter (vip/memory.py, docs/04-plan/patient-realism-roadmap.md §2) ----------
// Stress test: the realtime model reused its downplayed line word for word; show it what it already said.
function recentLines() {
  const said = state.history.filter((h) => h.role === "patient").slice(-3).map((h) => `"${h.text}"`);
  return said.length ? `You already said (never reuse these word for word): ${said.join(" / ")}` : "";
}

function trustMeter() {
  const v = state.voice || {}, s = v.trustStart, n = v.trust ?? s;
  if (s == null) { $("trust").textContent = "–"; return; }
  const d = (n - s), sign = d >= 0 ? "+" : "";
  // Students are graded on trust GAINED, so a hostile start (bad previous visit) never penalises them.
  $("trust").textContent = `start ${s.toFixed(2)} → now ${n.toFixed(2)} (${sign}${d.toFixed(2)})`;
}
function remember() {
  const t = $("toast");
  t.textContent = `${(caseView($("patient").value)?.identity?.name?.split(" ")[0]) || state.cfg.patient_name || "The patient"} will remember that.`;
  t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => { t.hidden = true; }, 2200);
}
async function saveVisit() {
  const v = state.voice;
  if (!v?.live) return;
  v.live = false;
  const lines = state.history.filter((h) => h.role === "doctor" && h.text !== "(enters)").map((h) => h.text);
  if (lines.length < 2 || v.trust == null) return;
  try {
    const r = await (await api("/api/memory", {
      patient: $("patient").value, doctor: $("doctor_name").value,
      trust_start: v.trustStart, trust_end: v.trust, facts: [...state.facts], doctor_lines: lines,
      interruptions: v.interruptions,
    })).json();
    status(`Stopped. Visit remembered: next "returning" visit starts at trust ${r.trust_end}.`);
  } catch { /* memory is optional */ }
}

async function save() {
  const r = await (await api("/api/log", {
    mode: state.mode === "idle" ? "session" : state.mode, ...sel(),
    history: state.history, latencies: state.latencies, facts: [...state.facts],
    leaks: state.leaks, tokens: state.tok, plans: state.plans,
    avatar_final: state.avatar?.getSnapshot()?.state || null,
  })).json();
  status(`Saved logs/${r.saved}`);
}

// Hosted on GitHub Pages the page has no server of its own: ask for the backend URL once.
function backendPrompt(err) {
  const b = $("banner");
  b.hidden = false;
  b.innerHTML = "";
  b.append(`Backend not reachable (${window.VIP_API || "same origin"}: ${err.message}). Backend URL: `);
  const inp = Object.assign(document.createElement("input"), { size: 36, placeholder: "https://your-vip-backend.example.com", value: window.VIP_API || "" });
  const go = Object.assign(document.createElement("button"), { textContent: "Connect" });
  go.onclick = () => { try { localStorage.setItem("vip_api", inp.value.trim().replace(/\/$/, "")); } catch {} location.reload(); };
  b.append(inp, go);
}

async function init() {
  let cfg;
  try { cfg = await (await api("/api/config")).json(); }
  catch (err) { backendPrompt(err); return; }
  state.cfg = cfg;
  const note = cfg.fake
    ? "Offline mode: no model key, replies are stubs. Add a key with ./container.bash -r (or .\\container.ps1 -r)."
    : !cfg.openai_voice
      ? `No OpenAI key: replies come from ${cfg.text_provider} (${cfg.text_model}); voice uses the browser's built-in speech (free, more delay, no barge-in).`
      : "";
  state.bannerNote = note;
  $("banner").textContent = note;
  $("banner").hidden = !note;
  cfg.patients.forEach((p) => $("patient").add(new Option(p.label, p.id)));
  // Random pick: a different patient (any case) each time it is chosen.
  $("patient").add(new Option("🎲 Surprise me: random patient", "__random__"));
  cfg.doctors.forEach((d) => $("doctor").add(new Option(d.label, d.id)));
  const renderFacts = () => {
    factNodes.clear(); $("facts").replaceChildren();
    caseView($("patient").value).facts.forEach((f) => { const li = document.createElement("li"); li.dataset.id = f.id; li.textContent = `${f.id} · ${f.topic} (tier ${f.tier})`; factNodes.set(f.id, li); $("facts").append(li); });
  };
  renderFacts();

  const firstSpec = cfg.patients[0]?.avatar;
  // Warm every roster patient's 3D rig + face in the background, so switching patient is near-instant
  // (a cold switch spent seconds downloading a 14 MB GLB). Current patient first, then the rest.
  const warm = async () => {
    const ids = [];
    for (const p of cfg.patients) {
      const ident = p?.avatar?.identity;
      if (!ident) continue;
      ids.push(ident.avatar_model || await pickModel3D(ident).catch(() => null));
    }
    await preloadModels3D(ids.filter(Boolean));
  };
  warm().catch(() => {});   // in parallel with the first avatar (shared cache); waiting for it cost ~8 s
  state.avatar = await createPatientAvatar($("avatar-mount"), {
    identity: firstSpec?.identity || cfg.case.identity,
    persona: firstSpec?.persona || cfg.patients[0]?.id,
    initialState: firstSpec?.state,
  });
  await syncPersonaAndVisitPreview();


  // Live persona & visit-difficulty preview without page reload
  let lastPatient = $("patient").value;
  $("patient").onchange = () => {
    if ($("patient").value === "__random__") {
      const pool = cfg.patients.map((p) => p.id).filter((id) => id !== lastPatient);
      $("patient").value = pool[Math.floor(Math.random() * pool.length)] || lastPatient;
    }
    lastPatient = $("patient").value;
    if (state.mode === "idle") resetSession();
    renderFacts();
    syncPersonaAndVisitPreview();
    if (state.mode === "idle") status(`Switched persona to ${$("patient").selectedOptions[0]?.text}.`);
  };
  $("visit").onchange = () => { if (state.mode === "idle") resetSession(); syncPersonaAndVisitPreview(); };

  const guard = (fn) => () => fn().catch((err) => { status(err.message); busy(false); });
  $("live").onclick = guard(startLive);
  $("auto").onclick = guard(runAuto);
  $("anim").onclick = guard(startAnimated);
  $("anim-interrupt").onclick = () => anim?.interrupt();
  $("anim-headphones").onchange = (e) => anim?.setMicMode(e.target.checked);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") anim?.interrupt(); });
  $("stop").onclick = stopAll;
  $("restart").onclick = () => { stopAll(); resetSession(); anim = null; status("New consultation. Press Start live voice, Run auto demo, or type."); };
  $("save").onclick = guard(save);
  $("textform").onsubmit = (e) => sendText(e).catch((err) => status(err.message));
}
init();
