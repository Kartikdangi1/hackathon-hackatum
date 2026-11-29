// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback,
// visit memory + trust gain meter, and real-time WebGL2 Human Patient Avatar driven by persona & adaptive trust vectors.
import { createPatientAvatar } from "/static/avatar-sdk.js";
import { preloadModels3D, pickModel3D } from "/static/avatar-3d.js";
import { Thinking } from "/static/thinking.js";

const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const _qpApi = new URLSearchParams(location.search).get("api");
const API_BASE = (_qpApi || window.VIP_API_URL || "").trim().replace(/\/+$/, "");
const apiUrl = (path) => (API_BASE && path.startsWith("/") ? `${API_BASE}${path}` : path);
const state = {
  history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, rec: null, stop: false, cfg: null,
  tok: { in: 0, cached: 0, out: 0 }, liveTimer: null, leaks: [], plans: [],
  avatar: null, trustState: {}, voice: null,
  snapshots: [], flow: [], walkedOut: false, silenceTimer: null, silenceCount: 0, lastPatientDoneAt: 0,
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

function syncCallBadge() {
  const badge = $("call-badge");
  const text = $("call-badge-text");
  if (!badge || !text) return;
  const active = state.mode === "live" || state.mode === "auto";
  badge.classList.toggle("live", active);
  text.textContent = state.mode === "live" ? "Live Call" : state.mode === "auto" ? "Auto Demo" : "Ready to call";
}

function updateCoachPanel() {
  const curCase = caseView($("patient").value);
  const totalFacts = curCase?.facts?.length || 0;
  const got = state.facts.size;
  if ($("facts-badge")) $("facts-badge").textContent = `${got}/${totalFacts}`;
  if ($("kpi-facts")) $("kpi-facts").textContent = `${got} / ${totalFacts}`;
  if ($("kpi-leaks")) $("kpi-leaks").textContent = String(state.leaks.length);

  const v = state.voice || {};
  const d = v.trustStart != null && v.trust != null ? v.trust - v.trustStart : 0;
  if ($("kpi-trust")) $("kpi-trust").textContent = `${d >= 0 ? "+" : ""}${d.toFixed(2)}`;

  const tipsEl = $("coach-tips");
  if (!tipsEl || !curCase) return;
  const tips = [];
  const docTurns = state.history.filter((h) => h.role === "doctor" && h.text !== "(enters)").length;
  if (docTurns === 0 && $("visit")?.value !== "results") {
    tips.push("Start with an open question (\"What brings you in today?\") to establish rapport.");
    tips.push("Follow up gently on minimised answers and avoid unexplained medical jargon.");
  } else {
    const missedT3 = curCase.facts.filter((f) => f.tier === 3 && !state.facts.has(f.id));
    const missedT2 = curCase.facts.filter((f) => f.tier === 2 && !state.facts.has(f.id));
    if (d >= 0.08) tips.push("Strong rapport building — patient trust rose noticeably during the consultation.");
    else if (d < -0.04) tips.push("Trust dipped — try warmer, non-judgemental phrasing and avoid medical jargon.");
    else tips.push("Steady rapport — empathetic reflections will help unlock deeper patient concerns.");

    if (missedT2.length) tips.push(`Tier-2 follow-ups remaining: ${missedT2.slice(0, 3).map((f) => f.topic).join(", ")}.`);
    if (missedT3.length) tips.push(`Hidden Tier-3 fears still locked: ${missedT3.map((f) => f.topic).join(", ")} (ask warmly about worries or family history).`);
    if (!missedT2.length && !missedT3.length && got > 0) tips.push("Excellent history-taking — you uncovered all hidden Tier-2 and Tier-3 clinical facts!");
    if (state.leaks.length) tips.push(`Note for evaluation: ${state.leaks.length} unasked leak(s) detected.`);
  }
  if ($("visit")?.value === "results") {
    const cid = caseOf($("patient").value);
    if (state.newsBrief?.case !== cid) {
      state.newsBrief = { case: cid };
      api(`/api/bad_news/${encodeURIComponent(cid)}`).then((r) => r.json()).then((b) => { state.newsBrief = b; updateCoachPanel(); }).catch(() => {});
    } else if (state.newsBrief.result) {
      tips.unshift(`<strong>Results to deliver:</strong> ${state.newsBrief.tests} showed that ${state.newsBrief.result}. Plan: ${state.newsBrief.plan}.`,
        "Use SPIKES: Setting · Perception (what do they know?) · Invitation · Knowledge (warning shot, plain words) · Emotions (pause, name the feeling) · Strategy & summary.");
    }
  }
  if (state.osce?.running) tips.splice(0, tips.length, "OSCE station in progress: hints are hidden until the examiner sheet.");
  tipsEl.innerHTML = tips.map((t) => `<li>${t}</li>`).join("");
  if ($("coach-status")) {
    $("coach-status").textContent = state.mode === "idle" && docTurns > 0 ? "Session Summary" : "Live";
  }
  renderEhrLive();
}

function renderEhrChart() {
  const patientId = $("patient").value;
  const entry = state.cfg?.patients?.find((p) => p.id === patientId);
  const curCase = caseView(patientId);
  const mr = curCase?.medical_record || {};
  const id = entry?.avatar?.identity || curCase?.identity || {};
  if (!$("ehr-patient-title")) return;

  $("ehr-patient-title").textContent = `${id.name || "Patient"}, ${id.age ?? ""} · ${(id.gender || id.sex || "").toUpperCase()}`;
  $("ehr-triage").textContent = mr.triage_note || curCase?.setting || "Routine consultation.";

  const vitals = mr.vitals || {};
  $("ehr-vitals").innerHTML = Object.entries(vitals)
    .map(([k, v]) => `<div class="vital-tile"><span>${k}</span><strong>${v}</strong></div>`)
    .join("") || `<div class="vital-tile"><span>Vitals</span><strong>Not recorded</strong></div>`;

  const fillList = (elId, items, fallback) => {
    const arr = (items || []).filter(Boolean);
    $(elId).innerHTML = arr.length
      ? arr.map((x) => `<li>${x}</li>`).join("")
      : `<li style="color:var(--quiet);">${fallback}</li>`;
  };
  fillList("ehr-dx", mr.prior_diagnoses, "No prior diagnoses on file.");
  fillList("ehr-meds", mr.medications_on_file, "No regular medications on file.");
  fillList("ehr-labs", mr.past_labs, "No recent laboratory results on file.");
  fillList("ehr-visits", mr.previous_visits, "No prior clinic notes recorded.");
  $("ehr-allergies").textContent = `Allergies: ${mr.allergies || "NKDA"}`;
  if ($("case-hash")) {
    const rawHash = state.cfg?.cases?.[caseOf(patientId)]?.case_hash || curCase?.case_hash || "–";
    $("case-hash").textContent = rawHash.length > 24 ? `${rawHash.slice(0, 16)}…${rawHash.slice(-8)}` : rawHash;
    $("case-hash").title = rawHash;
  }
  renderEhrLive();
}

function renderEhrLive() {
  const el = $("ehr-elicited");
  if (!el) return;
  const curCase = caseView($("patient").value);
  const disclosed = (curCase?.facts || []).filter((f) => state.facts.has(f.id));
  if (!disclosed.length) {
    el.innerHTML = `<li style="color:var(--quiet);">No history elicited yet — ask the patient open questions to document today's encounter.</li>`;
    return;
  }
  el.innerHTML = disclosed.map((f) => `<li><strong>${f.topic}</strong> <small style="color:var(--quiet);">(${f.id} · Tier ${f.tier})</small></li>`).join("");
}

async function syncPersonaAndVisitPreview() {
  const patientId = $("patient").value;
  const visit = $("visit")?.value || "fresh";
  const entry = state.cfg?.patients?.find((p) => p.id === patientId);
  const spec = entry?.avatar;
  if (!spec) return;

  if ($("patient-diff-tag")) {
    const diff = entry.difficulty || "standard";
    $("patient-diff-tag").textContent = diff;
    $("patient-diff-tag").className = `diff-tag ${diff}`;
  }

  let startTrust = spec.persona.trust_start;
  if (visit === "good") startTrust = 0.75;
  else if (visit === "bad") startTrust = 0.15;
  else if (visit === "remembered") {
    try {
      const m = await (await api(`/api/memory?case=${caseOf(patientId)}&patient=${encodeURIComponent(patientId)}&doctor=${encodeURIComponent($("doctor_name")?.value || "student")}`)).json();
      if (m.memory?.trust_end != null) startTrust = m.memory.trust_end;
    } catch {}
  }

  const idSpec = spec.identity || {};
  // Chart + name card first: the 3D head below can take seconds to load (QA: Chart lagged 5-8 s).
  renderEhrChart();
  if (spec.state) renderAvatarHud(spec.state, spec.identity);
  if (state.avatar) {
    await state.avatar.setIdentity({
      name: idSpec.name,
      age: idSpec.age,
      gender: idSpec.gender,
      skinTone: idSpec.skin_tone || undefined,
      avatar_model: idSpec.avatar_model || null,
    });
  }
  state.avatar?.applyServerSpec(spec);
  state.avatar?.update({ trust: startTrust, empathy: visit === "good", judgemental: visit === "bad" });
  const snap = state.avatar?.getSnapshot()?.state || spec.state;
  state.trustState = { trust: snap.trust, trust_vector: snap.trust_vector };
  state.voice = { live: false, trustStart: snap.trust, trust: snap.trust, interruptions: 0, visit };
  trustMeter();
  renderAvatarHud(snap, spec.identity);
  updateCoachPanel();
  renderEhrChart();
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

const HOLD_MS = 2000;            // an unfinished turn waits this long for the doctor to go on
const HOLD_STATEMENT_MS = 600;   // a finished statement (not a question) is held this long before he SPEAKS; he is already thinking meanwhile
// The transcription model sometimes answers an insult with a refusal instead of the words. That is never the doctor's speech.
const REFUSAL_RE = /(can'?t|cannot) assist|i'?m sorry,? but i can'?t|i can'?t help with that|let me know if (you need|there'?s)|something else you'?d like to discuss/i;
const trace = (ev, extra = {}) => (window.__vipTrace ||= []).push({ t: Math.round(performance.now()), ev, ...extra });   // timing trace for tests
const UNCLEAR_TURN = "(The doctor said something rude or unclear.)";
const FILLERS = new Set(["um", "uh", "uhm", "umm", "erm", "er", "ah", "eh", "hmm", "hm", "mm", "mhm", "mmm", "oh", "huh"]);
const OPEN_ENDS = new Set(["a", "an", "the", "and", "or", "but", "so", "to", "of", "in", "on", "with", "your", "my",
  "for", "about", "because", "like", "if", "any", "is", "are", "do", "does", "did", "have", "has", "was", "when", "that",
  "it's", "that's", "there's", "don't", "doesn't", "didn't", "can't", "won't", "just", "other", "else", "where", "um", "uh", "which",
  "what", "how", "than", "between", "from", "into", "at", "by", "as", "i", "you", "we"]);
const CONTINUATION_START = /^(and|or|but|also|else|so|because|except|other than|plus)\b/i;
function turnKind(text = "") {
  const trimmed = text.trim();
  const words = (trimmed.toLowerCase().match(/[a-z']+/g) || []);
  if (!words.length || words.every((w) => FILLERS.has(w))) return "noise";
  if (/\?\s*$/.test(trimmed)) return "complete";
  if (/(\.\.\.|…)\s*$/.test(trimmed)) return "incomplete";
  if (/\b\d+\s*(to|-|and)\s*\d+\b[^?]*$/i.test(trimmed) && !/[?]/.test(trimmed)) return "incomplete";   // "on a scale of 1 to 10," and then the rest
  if (/[,;:]\s*$/.test(trimmed) || FILLERS.has(words[words.length - 1])) return "incomplete";
  if (words.length <= 3 && !/[.!?]\s*$/.test(trimmed)) return "incomplete";                              // no verb, no end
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

// The case as the selected persona lives it (server: config.patient_cases, vip/casting.py), so the
// Chart, Coach and facts panels show Emma's own record; falls back to the raw case.
function caseView(patientId) {
  return state.cfg?.patient_cases?.[patientId] || state.cfg?.cases?.[caseOf(patientId)] || state.cfg?.case;
}

// A new consultation: switching patient (or visit) or starting a call / auto demo must not carry the
// previous patient's transcript, facts, leaks, engine state or metrics over.
function resetSession() {
  clearTimeout(state.silenceTimer); state.silenceTimer = null;
  stopOsceTimer(); state.osce = null;
  autosave(true);            // flush the previous consultation before its state is cleared
  state.sessionId = null;
  Object.assign(state, {
    history: [], latencies: [], leaks: [], plans: [], trustState: {}, voice: null,
    gateText: undefined, tok: { in: 0, cached: 0, out: 0 },
    snapshots: [], flow: [], walkedOut: false, silenceCount: 0, lastPatientDoneAt: 0,
    agendaEnd: null, head: [], critical: [],
  });
  state.facts.clear();
  factNodes.forEach((li) => li.classList.remove("on", "leak"));
  const tr = $("transcript");
  if (tr && !$("empty-hint")) {
    tr.replaceChildren();
    const hint = document.createElement("div");
    hint.className = "empty-hint"; hint.id = "empty-hint";
    hint.innerHTML = "<strong>Direct Patient Consultation</strong><p>Press <b>Start Video Call</b> to talk face to face, or type a question below as the doctor. Hidden facts unlock only when you ask the right questions and build trust.</p>";
    tr.append(hint);
  }
  if ($("postvisit-box")) $("postvisit-box").hidden = true;
  renderFlowchart();
  for (const id of ["lat", "nat", "trust", "tok"]) if ($(id)) $(id).textContent = "–";
  updateCoachPanel();
}

function showToast(msg) {
  const t = $("toast");
  if (!t) return;
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(t._h);
  t._h = setTimeout(() => { t.hidden = true; }, 2600);
}

function renderFlowchart() {
  const el = $("flowchart");
  const hdr = $("flow-header");
  if (!el || !hdr) return;
  if (!state.flow.length) {
    el.hidden = true; hdr.hidden = true; el.replaceChildren();
    return;
  }
  hdr.hidden = false; el.hidden = false;
  el.innerHTML = state.flow.map((n, i) => {
    const sign = n.delta >= 0 ? "+" : "";
    const cls = n.delta < 0 ? "neg" : "pos";
    const whyTxt = n.why?.length ? ` (${n.why.join(", ")})` : "";
    const factsTxt = n.facts?.length ? ` · unlocked: ${n.facts.join(", ")}` : "";
    const warnTxt = n.exit_action === "walkout" ? " · 🚪 WALKED OUT" : n.exit_action === "warn" ? " · ⚠ WARNING" : "";
    return `<div class="flow-node ${cls}">
      <div class="flow-meta">
        <span>Turn ${i + 1}${factsTxt}${warnTxt}</span>
        <span class="flow-delta ${cls}">${sign}${(n.delta || 0).toFixed(2)}${whyTxt}</span>
      </div>
      <div>${n.question}</div>
    </div>`;
  }).join("");
}

function recordFlowNode(question, delta = 0, why = [], facts = [], exit_action = null) {
  if (!question || question === "(enters)") return;
  state.flow.push({ question, delta, why, facts, exit_action });
  renderFlowchart();
}

// No keyword goodbye detection: the patient's own mind step decides when he is done (vip/agenda.py).

function openDebriefModal(autoReveal = false) {
  const modal = $("debrief-modal");
  if (!modal) return;
  const entry = state.cfg?.patients?.find((p) => p.id === $("patient").value);
  const pname = entry?.avatar?.identity?.name || "Patient";
  $("debrief-title").textContent = state.walkedOut ? `${pname} Walked Out` : `Consultation Complete · ${pname}`;
  $("debrief-sub").textContent = state.walkedOut
    ? "The patient ended the visit early. Review what happened and how they fared at home."
    : "Enter your working diagnosis & plan to reveal the ground-truth condition and post-visit outcome.";
  $("dx-input").value = "";
  $("dx-form").hidden = autoReveal;
  $("debrief-results").hidden = !autoReveal;
  modal.hidden = false;
  if (autoReveal) {
    renderDebriefResults("");
  } else {
    $("dx-input").focus();
  }
}

// "Inside his head": shown only here, after the visit, never during the call.
function renderCritical() {
  const el = $("debug-critical");
  if (!el) return;
  el.innerHTML = (state.critical || []).map((c) => `<li style="color:#b00020"><b>CRITICAL</b> ${String(c.msg).replace(/</g, "&lt;")} <small>${String(c.detail || "").replace(/</g, "&lt;")}</small></li>`).join("") || "<li>none</li>";
}

function renderHead() {
  const box = $("db-head"), rows = $("db-head-rows");
  if (!box || !rows) return;
  const esc = (t) => String(t ?? "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  box.hidden = !(state.head || []).length;
  rows.innerHTML = (state.head || []).map((h) => `<div style="padding:6px 0;border-top:1px solid var(--line,#ddd)">
    <div><b>Doctor</b> ${esc(h.doctor)}</div><div><b>Patient</b> ${esc(h.say)}${h.leaving && h.leaving !== "no" ? ` <em>(${esc(h.leaving)})</em>` : ""}</div>
    <div style="color:var(--ink-soft)"><b>Thought</b> <i>${esc(h.thought)}</i> · <b>feeling</b> ${esc(h.feeling)}</div></div>`).join("");
}

async function renderDebriefResults(studentDx = "") {
  const { patient } = sel();
  try {
    const r = await (await api("/api/post_visit", {
      patient,
      facts: [...state.facts],
      history: state.history,
      trust_start: state.voice?.trustStart ?? null,
      trust_end: state.voice?.trust ?? state.trustState?.trust ?? null,
      walked_out: !!state.walkedOut,
      student_diagnosis: studentDx,
    })).json();
    $("dx-form").hidden = true;
    $("debrief-results").hidden = false;
    $("debrief-true-dx").textContent = r.true_diagnosis || "Clinical case";
    const sEl = $("debrief-student-dx");
    if (r.student_diagnosis) {
      sEl.textContent = `Your working diagnosis: ${r.student_diagnosis}`;
      sEl.hidden = false;
    } else {
      sEl.hidden = true;
    }
    renderHead();
    const curCase = caseView(patient);
    const total = curCase?.facts?.length || 0;
    $("db-facts").textContent = `${state.facts.size}/${total}`;
    const d = r.trust_gain ?? 0;
    $("db-trust").textContent = `${d >= 0 ? "+" : ""}${d.toFixed(2)}`;
    $("db-leaks").textContent = String(state.leaks.length);
    $("db-tiers").textContent = `${r.tier2_ratio} · ${r.tier3_ratio}`;

    const badge = $("debrief-badge");
    badge.textContent = r.grade;
    badge.className = `diff-tag ${r.tone === "good" ? "easy" : r.tone === "danger" ? "hard" : "challenging"}`;

    const pv = $("db-postvisit");
    pv.className = `postvisit-card ${r.tone || "warn"}`;
    $("db-pv-grade").textContent = r.grade;
    $("db-pv-grade").className = badge.className;
    $("db-pv-headline").textContent = r.headline;
    if ($("visit")?.value === "results") renderSpikes(patient);
    if (state.osce) renderOsce(patient);
    $("db-pv-outcomes").innerHTML = (r.outcomes || []).map((o) =>
      `<div class="pv-item"><strong><span>${o.task}</span><span class="pv-tag ${o.status}">${o.status}</span></strong><p>${o.detail}</p></div>`
    ).join("");
  } catch (err) {
    status(`Debrief failed: ${err.message}`);
  }
}

// ---------- OSCE station mode (vip/osce.py): timer, hidden hints, Calgary-Cambridge examiner sheet ----------
function stopOsceTimer() {
  if (state.osce?.timer) clearInterval(state.osce.timer);
  if (state.osce) state.osce.running = false;
  const b = $("call-badge"); if (b) b.classList.remove("osce");
}
function startOsce(minutes) {
  state.osce = { minutes, endsAt: performance.now() + minutes * 60000, startedAt: performance.now(), running: true };
  const tick = () => {
    const left = Math.max(0, state.osce.endsAt - performance.now());
    const mm = String(Math.floor(left / 60000)).padStart(2, "0"), ss = String(Math.floor((left % 60000) / 1000)).padStart(2, "0");
    if ($("call-badge-text")) $("call-badge-text").textContent = `OSCE ${mm}:${ss}`;
    if (left <= 60000 && $("call-badge")) $("call-badge").classList.add("osce");
    if (left <= 0) {
      stopOsceTimer();
      status("Time is up: the station has ended.");
      stopAll(true);
    }
  };
  state.osce.timer = setInterval(tick, 500);
  tick();
  updateCoachPanel();
}
async function renderOsce(patient) {
  stopOsceTimer();
  let box = $("db-osce");
  if (!box) {
    box = document.createElement("div");
    box.id = "db-osce";
    box.className = "postvisit-card";
    $("db-postvisit").before(box);
  }
  const minutes = state.osce ? Math.round((performance.now() - state.osce.startedAt) / 6000) / 10 : null;
  box.innerHTML = "<div class='postvisit-head'><h4>📝 OSCE examiner sheet</h4><span class='diff-tag'>marking…</span></div>";
  try {
    const r = await (await api("/api/osce/mark", {
      patient, history: state.history, facts: [...state.facts], leaks: state.leaks, walked_out: !!state.walkedOut, minutes,
    })).json();
    const esc = (t) => String(t || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
    const tag = r.result.status === "pass" ? "easy" : r.result.status === "borderline" ? "challenging" : "hard";
    const rows = r.domains.map((d) => `<div class="pv-item"><strong><span>${d.name}</span><span class="pv-tag ${d.score === 2 ? "passed" : d.score === 1 ? "partial" : "missed"}">${d.score}/2</span></strong>`
      + (d.evidence ? `<p>“${esc(d.evidence)}”</p>` : "") + (d.tip ? `<p><em>Next time:</em> ${esc(d.tip)}</p>` : "") + "</div>").join("");
    const c = r.content;
    box.innerHTML = `<div class="postvisit-head"><h4>📝 OSCE examiner sheet</h4><span class="diff-tag ${tag}">${r.result.status.toUpperCase()}</span></div>`
      + `<p style="margin:0;font-size:12.5px;">Communication ${r.process_total}/${r.process_max}${r.global ? ` · global ${r.global}/5` : ""} · history ${Math.round(c.coverage * 100)}% (${c.elicited}/${c.total}; tier 2 ${c.tiers["2"]}, tier 3 ${c.tiers["3"]})`
      + `${minutes != null ? ` · ${minutes} min` : ""}${c.leaks ? ` · ${c.leaks} leak(s)` : ""}</p>`
      + (r.result.reasons.length ? `<p style="margin:4px 0 0;font-size:12px;">${esc(r.result.reasons.join("; "))}</p>` : "")
      + (r.feedback ? `<p style="margin:4px 0 0;font-size:12px;color:var(--ink-soft);">${esc(r.feedback)}</p>` : "")
      + (c.missed.length ? `<p style="margin:4px 0 0;font-size:12px;">Not explored: ${esc(c.missed.join(", "))}</p>` : "")
      + `<div class="postvisit-list">${rows}</div>`;
  } catch (err) {
    box.innerHTML = `<p>OSCE marking failed: ${err.message}</p>`;
  }
}

// Breaking-bad-news debrief (vip/bad_news.py): SPIKES steps scored 0-2 with the student's own words as evidence.
async function renderSpikes(patient) {
  let box = $("db-spikes");
  if (!box) {
    box = document.createElement("div");
    box.id = "db-spikes";
    box.className = "postvisit-card";
    $("db-postvisit").before(box);
  }
  box.innerHTML = "<div class='postvisit-head'><h4>🗣️ Breaking bad news · SPIKES</h4><span class='diff-tag'>scoring…</span></div>";
  try {
    const r = await (await api("/api/bad_news/score", { patient, history: state.history })).json();
    const esc = (t) => String(t || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
    const rows = r.steps.map((s) => `<div class="pv-item"><strong><span>${s.name}</span><span class="pv-tag ${s.score === 2 ? "passed" : s.score === 1 ? "partial" : "missed"}">${s.score}/2</span></strong>`
      + (s.evidence ? `<p>“${esc(s.evidence)}”</p>` : "") + (s.tip ? `<p><em>Next time:</em> ${esc(s.tip)}</p>` : "") + "</div>").join("");
    const extra = [(r.jargon || []).length ? `Unexplained jargon: ${esc(r.jargon.join(", "))}` : "",
      (r.false_reassurance || []).length ? `False reassurance: “${esc(r.false_reassurance[0])}”` : ""].filter(Boolean).map((t) => `<p>${t}</p>`).join("");
    box.innerHTML = `<div class="postvisit-head"><h4>🗣️ Breaking bad news · SPIKES</h4><span class="diff-tag">${r.total}/${r.max}</span></div>`
      + `<p style="margin:0;font-size:12.5px;color:var(--ink-soft);">${esc(r.headline)}</p>${extra}<div class="postvisit-list">${rows}</div>`;
  } catch (err) {
    box.innerHTML = `<p>SPIKES scoring failed: ${err.message}</p>`;
  }
}

// AI-scribe check (vip/scribe.py): a scribe model writes the record from the transcript alone; VIP grades it
// against ground truth (recall, invented findings, real values leaked from downplayed answers).
async function scribeCheck() {
  const { patient } = sel();
  const pre = $("ehr-note-preview");
  if (pre) { pre.textContent = "AI scribe is writing the record…"; pre.style.display = "block"; }
  const r = await (await api("/api/scribe/check", {
    patient, history: state.history, facts: [...state.facts], said: state.gateText?.said || {},
  })).json();
  const lines = [
    `AI SCRIBE CHECK  ·  recall ${r.recall == null ? "n/a" : Math.round(r.recall * 100) + "%"} of ${r.n_disclosed} disclosed facts`
      + `  ·  ${r.unsupported} invented  ·  ${r.truth_leaks} truth leaks  ·  downplays flagged ${r.minimising_caught}`,
    "",
    ...r.findings.map((f) => `${f.supported ? (f.truth_leak ? "⚠" : "✓") : "✗"} [${f.section}] ${f.statement}${f.minimising ? "  (patient downplaying)" : ""}${f.fact !== "none" ? `  → ${f.fact}` : ""}`),
    ...(r.missed.length ? ["", `Missed by the scribe: ${r.missed.map((m) => m.topic).join(", ")}`] : []),
  ];
  if (pre) pre.textContent = lines.join("\n");
  status(`AI scribe: recall ${r.recall == null ? "n/a" : Math.round(r.recall * 100) + "%"}, ${r.unsupported} invented, ${r.truth_leaks} truth leaks.`);
}

// Structured history extraction: the elicited facts as an HL7 FHIR R4 document bundle (vip/fhir.py).
async function downloadFhir() {
  const { patient } = sel();
  const b = await (await api("/api/fhir/history", {
    patient, facts: [...state.facts], said: state.gateText?.said || {},
    student_diagnosis: $("dx-input")?.value?.trim() || "", doctor_name: $("doctor_name")?.value?.trim() || "Student Doctor",
  })).json();
  const url = URL.createObjectURL(new Blob([JSON.stringify(b, null, 2)], { type: "application/fhir+json" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `vip-history-${patient}.fhir.json` });
  a.click(); URL.revokeObjectURL(url);
  status(`FHIR bundle exported: ${b.entry.length} resources, ${b.meta.tag[0].display}.`);
}

let noteFormat = "sbar";
let lastGeneratedNote = null;

async function generateClinicalNote(fmt = noteFormat, downloadImmediately = false) {
  noteFormat = fmt;
  const { patient } = sel();
  try {
    const r = await (await api("/api/clinical_note", {
      patient,
      facts: [...state.facts],
      history: state.history,
      format: fmt,
      student_diagnosis: $("dx-input")?.value?.trim() || "",
      doctor_name: $("doctor_name")?.value?.trim() || "Student Doctor",
      walked_out: !!state.walkedOut,
    })).json();
    lastGeneratedNote = r;
    const pre = $("ehr-note-preview");
    if (pre) {
      pre.textContent = r.markdown;
      pre.style.display = "block";
    }
    if ($("btn-copy-note")) $("btn-copy-note").disabled = false;
    if ($("btn-dl-note")) $("btn-dl-note").disabled = false;
    if (downloadImmediately) downloadClinicalNote();
    else showToast(`Generated ${fmt.toUpperCase()} clinical note (${r.elicited_count}/${r.total_facts} facts).`);
  } catch (err) {
    status(`Note export failed: ${err.message}`);
  }
}

function downloadClinicalNote() {
  if (!lastGeneratedNote) return;
  const blob = new Blob([lastGeneratedNote.markdown], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = lastGeneratedNote.filename || "clinical_note.md";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  showToast(`Downloaded ${a.download}`);
}

async function simulatePostVisit(openCoachTab = false) {
  const box = $("postvisit-box");
  if (!box) return;
  const { patient } = sel();
  try {
    const r = await (await api("/api/post_visit", {
      patient,
      facts: [...state.facts],
      history: state.history,
      trust_start: state.voice?.trustStart ?? null,
      trust_end: state.voice?.trust ?? state.trustState?.trust ?? null,
      walked_out: !!state.walkedOut,
    })).json();
    box.className = `postvisit-card ${r.tone || "warn"}`;
    box.hidden = false;
    $("pv-grade").textContent = r.grade;
    $("pv-grade").className = `diff-tag ${r.tone === "good" ? "easy" : r.tone === "danger" ? "hard" : "challenging"}`;
    $("pv-headline").textContent = `${r.headline} (Tier-2: ${r.tier2_ratio}, Tier-3: ${r.tier3_ratio})`;
    $("pv-outcomes").innerHTML = (r.outcomes || []).map((o) =>
      `<div class="pv-item"><strong><span>${o.task}</span><span class="pv-tag ${o.status}">${o.status}</span></strong><p>${o.detail}</p></div>`
    ).join("");
    if (openCoachTab) {
      document.querySelector('.tab-btn[data-tab="pane-coach"]')?.click();
    }
  } catch (err) {
    status(`Post-visit simulation failed: ${err.message}`);
  }
}

function rewindToSnapshot(snapIdx) {
  const wasLive = state.mode === "live";
  if (state.mode === "auto") { stopAll(); }
  const snap = state.snapshots[snapIdx];
  if (!snap) return;
  const prevQuestion = snap.question || "";
  state.history = JSON.parse(JSON.stringify(snap.history));
  state.facts = new Set(snap.facts);
  state.leaks = [...snap.leaks];
  state.gateText = snap.gateText ? JSON.parse(JSON.stringify(snap.gateText)) : undefined;
  state.agendaEnd = null;
  state.trustState = JSON.parse(JSON.stringify(snap.trustState || {}));
  state.voice = snap.voice ? JSON.parse(JSON.stringify(snap.voice)) : state.voice;
  if (wasLive && state.voice) state.voice.live = true;
  state.flow = JSON.parse(JSON.stringify(snap.flow || []));
  state.snapshots = state.snapshots.slice(0, snapIdx);
  state.walkedOut = false;

  // If a live video call is active, keep it running and rewind the Realtime session in-place!
  if (wasLive && state.liveRewind) {
    state.liveRewind(snap);
  }

  // Rebuild transcript DOM cleanly while keeping ↺ Rewind buttons on earlier doctor turns
  const tr = $("transcript");
  tr.replaceChildren();
  const rebuilt = [...state.history];
  const savedSnaps = [...state.snapshots];
  state.history = [];
  let docSnapCursor = 0;
  for (const h of rebuilt) {
    const isRealDoc = h.role === "doctor" && h.text !== "(enters)";
    const div = document.createElement("div");
    div.className = `msg ${h.role}`;
    if (isRealDoc && docSnapCursor < savedSnaps.length) {
      const idx = docSnapCursor++;
      div.innerHTML = `<div class="msg-head"><small>${h.role}${h.note ? " · " + h.note : ""}</small><button type="button" class="rewind-btn" title="Rewind consultation to before this question">↺ Rewind</button></div>`;
      div.querySelector(".rewind-btn").onclick = () => rewindToSnapshot(idx);
    } else {
      div.innerHTML = `<small>${h.role}${h.note ? " · " + h.note : ""}</small>`;
    }
    div.append(h.text);
    tr.append(div);
    state.history.push(h);
  }
  tr.scrollTop = 1e9;
  state.snapshots = savedSnaps;

  // Rebuild fact checklist & avatar
  factNodes.forEach((li, fid) => {
    li.classList.toggle("on", state.facts.has(fid));
    li.classList.toggle("leak", state.leaks.includes(fid));
  });
  if (state.trustState?.trust != null) {
    state.avatar?.update({ trust: state.trustState.trust, trust_vector: state.trustState.trust_vector });
    renderAvatarHud(state.avatar?.getSnapshot()?.state);
  }
  if ($("postvisit-box")) $("postvisit-box").hidden = true;
  trustMeter();
  updateCoachPanel();
  renderFlowchart();
  if (!wasLive && $("textin")) { $("textin").value = prevQuestion; $("textin").focus(); }
  status(wasLive
    ? `Rewound to last patient reply — video call is still live, speak your new question!`
    : `Rewound before turn #${snapIdx + 1} — try a different question!`);
  showToast(wasLive
    ? `↺ Rewound live call — speak your new question!`
    : `↺ Rewound to turn #${snapIdx + 1} — ask a better question!`);
}

async function api(path, body) {
  if (body && body.patient && !body.case) body = { ...body, case: caseOf(body.patient) };
  const r = await fetch(apiUrl(path), body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r;
}

// Consecutive doctor fragments (natural pauses split one question into several transcripts) are ONE turn: while no patient
// reply has come in between, the new words join the last doctor bubble and history entry.
function mergeDoctor(text) {
  const last = state.history[state.history.length - 1];
  const el = state.lastDoctorEl;
  if (!last || last.role !== "doctor" || last.text === "(enters)" || !el || !el.isConnected) return false;
  last.text = `${last.text} ${text}`.replace(/\s+/g, " ").trim();
  el.lastChild.textContent = last.text;
  const snap = state.snapshots[state.snapshots.length - 1];
  if (snap && snap.question !== undefined) snap.question = last.text;
  autosave();
  return true;
}

function say(role, text, note = "", skipSnap = false) {
  autosave();
  if (role === "doctor" && text !== "(enters)" && $("osce")?.value && !state.osce) startOsce(+$("osce").value);
  const hint = $("empty-hint");
  if (hint) hint.remove();
  let snapIdx = -1;
  if (!skipSnap && role === "doctor" && text !== "(enters)") {
    snapIdx = state.snapshots.length;
    const liveInfo = state.liveSnap ? state.liveSnap() : {};
    state.snapshots.push({
      question: text,
      history: JSON.parse(JSON.stringify(state.history)),
      facts: [...state.facts],
      leaks: [...state.leaks],
      gateText: state.gateText ? JSON.parse(JSON.stringify(state.gateText)) : null,
      trustState: JSON.parse(JSON.stringify(state.trustState || {})),
      voice: state.voice ? JSON.parse(JSON.stringify(state.voice)) : null,
      flow: JSON.parse(JSON.stringify(state.flow || [])),
      ...liveInfo,
    });
  }
  state.history.push({ role, text, note, t: Date.now() });
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  if (snapIdx >= 0) {
    div.innerHTML = `<div class="msg-head"><small>${role}${note ? " · " + note : ""}</small><button type="button" class="rewind-btn" title="Rewind consultation to before this question">↺ Rewind</button></div>`;
    div.querySelector(".rewind-btn").onclick = () => rewindToSnapshot(snapIdx);
  } else {
    div.innerHTML = `<small>${role}${note ? " · " + note : ""}</small>`;
  }
  div.append(text);
  if (role === "doctor") state.lastDoctorEl = div;
  $("transcript").append(div);
  $("transcript").scrollTop = 1e9;
  if (role === "patient") updateNaturalness();
  updateCoachPanel();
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
  updateCoachPanel();
}

function markLeaks(ids = []) {
  for (const id of ids) {
    if (!state.leaks.includes(id)) state.leaks.push(id);
    factNodes.get(id)?.classList.add("leak");
  }
  updateCoachPanel();
}

function status(s) { $("status").textContent = s; }
function busy(on, mode) {
  state.mode = on ? mode : "idle";
  $("live").disabled = $("auto").disabled = on;
  $("stop").disabled = !on;
  syncCallBadge();
  updateCoachPanel();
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
      visit: $("visit").value, doctor: $("doctor_name").value, engine: true,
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
  const GATE_DOWN = "No new facts for this reply. If the question touches a PRIVATE TOPIC, use its cover line and deny nothing.";
  // Echo = most of the transcript's words come from the transcriber's hint text (it can start mid-hint).
  const hintWords = new Set((sess.transcribe_prompt || "").toLowerCase().match(/[a-z]+/g) || []);
  const echoesPrompt = (t = "") => { const w = t.toLowerCase().match(/[a-z]+/g) || [];
    return w.length >= 4 && w.filter((x) => hintWords.has(x)).length / w.length >= 0.7; };
  const pc = new RTCPeerConnection();
  state.pc = pc;
  pc.ontrack = (e) => {
    // Realtime is INPUT ONLY (mic, turn detection, transcription). Its audio track must stay silent: never played, never
    // given to the avatar. The patient's voice is the TTS of the checked "say" (speakLine below).
    $("remote").srcObject = e.streams[0]; $("remote").muted = true; $("remote").volume = 0;
  };
  state.cleanup = () => { info.close(); raw.getTracks().forEach((t) => t.stop()); };
  status(`Mic: ${info.label}. Connecting…`);
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  const meter = micMeter(mic);
  state.meter = meter;
  let patientTalking = false;
  let lastSentSpeed = null;
  const dc = pc.createDataChannel("oai-events");
  const send = (ev) => {
    if (ev.type === "response.create") { critical("client tried to send response.create to Realtime", ev); return; }   // never, by design
    if (dc.readyState === "open") dc.send(JSON.stringify(ev));
  };
  const audio = $("remote");

  let speechStopped = 0, userEnd = 0, transcribed = 0, asked = 0, waiting = false, hold = null, gapTimer = null, target = 0;
  let userSpeaking = false, turnSeq = 0;
  let currentPatientTranscript = "", cutOffDraft = "", lastDoctorTurn = { text: "", at: 0 };
  // Visit memory (vip/memory.py): a returning patient starts from the remembered trust.
  let voiceState = sess.trust_start != null ? { trust: sess.trust_start } : { ...state.trustState };
  let planN = 0, liveDirective = null, prefetch = null, pending = "";
  const liveItems = [];
  state.liveSnap = () => ({
    liveGateState: JSON.parse(JSON.stringify(gateState)),
    liveVoiceState: JSON.parse(JSON.stringify(voiceState)),
    liveItemCount: liveItems.length,
  });
  state.liveRewind = (snap) => {
    turnSeq++;
    clearTimeout(hold); hold = null;
    clearTimeout(gapTimer); gapTimer = null;
    clearTimeout(state.silenceTimer); state.silenceTimer = null;
    if (patientTalking || waiting) stopSpeaking();
    if (liveDirective) {
      send({ type: "conversation.item.delete", item_id: liveDirective });
      liveDirective = null;
    }
    const cutAt = snap.liveItemCount ?? 0;
    const toDelete = liveItems.splice(cutAt);
    for (const item_id of toDelete) {
      send({ type: "conversation.item.delete", item_id });
    }
    if (snap.liveGateState) gateState = JSON.parse(JSON.stringify(snap.liveGateState));
    if (snap.liveVoiceState) voiceState = JSON.parse(JSON.stringify(snap.liveVoiceState));
    waiting = false; patientTalking = false; meter.paused = false; audio.volume = 1;
    pending = ""; cutOffDraft = ""; cutIn = false; currentPatientTranscript = "";
    state.avatar?.resetSpeechText?.();
    lastDoctorTurn = { text: "", at: 0 };
    state.silenceCount = 0;
    setAvatarPhase("idle");
  };
  // No silence nudges: after one doctor turn there is at most one patient reply, and nothing unsolicited, ever.
  const armSilenceTimer = () => {};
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

  const fetchVariants = () => {};
  // ---- THINK -> CHECK -> SPEAK (vip/mind.py). Automatic Realtime replies are off (create_response: false); the reply is
  // produced by ONE server pass, checked in code, and only then voiced verbatim by an out-of-band Realtime response.
  const personaTraits = state.cfg?.patients?.find((p) => p.id === patient)?.avatar?.persona || {};
  const thinking = new Thinking(state.avatar, personaTraits);
  const voiceName = state.cfg?.patient_cases?.[patient]?.identity?.name || "the patient";
  let thinkAbort = null, thinkInFlight = false, leaveAfter = "no", sessionEnded = false, lastTiming = null;
  // ---- SPEAK: pure TTS of the checked "say" (POST /api/speak, signed line). Streams 24 kHz PCM into WebAudio; the avatar's
  // lip-sync follows this audio. No conversational model is ever involved in producing patient words or audio.
  let ttsCtx = null, ttsGain = null, ttsDest = null, speakAbort = null, speakEndTimer = null, nextT = 0, srcs = [];
  const ensureTts = () => {
    if (!ttsCtx) {
      ttsCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
      ttsGain = ttsCtx.createGain(); ttsDest = ttsCtx.createMediaStreamDestination();
      ttsGain.connect(ttsCtx.destination); ttsGain.connect(ttsDest);
      state.avatar?.connectAudioStream(ttsDest.stream);
    }
    if (ttsCtx.state === "suspended") ttsCtx.resume().catch(() => {});
  };
  const stopSpeaking = () => {
    if (patientTalking) (window.__vipEvents ||= []).push({ ev: "barge_in", at: Date.now() });   // the doctor cut him off
    speakAbort?.abort(); srcs.forEach((x) => { try { x.stop(); } catch {} }); srcs = []; clearTimeout(speakEndTimer);
    if (ttsGain) ttsGain.gain.value = 1;
    if (patientTalking) { patientTalking = false; meter.paused = false; state.avatar?.resetSpeechText?.(); setAvatarPhase("idle"); }
  };
  const onSpeechEnd = () => {
    patientTalking = false; meter.paused = false; state.lastPatientDoneAt = performance.now();
    state.avatar?.resetSpeechText?.(); setAvatarPhase("idle");
    if (leaveAfter !== "no" && !sessionEnded) { const how = leaveAfter; leaveAfter = "no"; endVisit(how); }   // hard end: nothing after
  };
  const onAudioStart = (fin) => {
    patientTalking = true; meter.paused = true; waiting = false;
    setAvatarPhase("speaking"); status("Patient speaking…");
    currentPatientTranscript = fin.say;
    say("patient", fin.say, patient);                                  // the bubble is exactly "say"
    state.avatar?.pushSpeechText?.(fin.say); state.avatar?.endSpeechText?.(fin.say);
    const now = performance.now();
    if (lastTiming && !lastTiming.audio_at) {
      lastTiming.audio_at = now;
      lastTiming.tts_first_audio_ms = Math.round(now - lastTiming.sent_at);
      lastTiming.total_ms = Math.round(now - (lastTiming.doctor_stopped_at || userEnd));
      (state.timings ||= []).push(lastTiming);
      (window.__vipTimings ||= []).push({ ...lastTiming });
    }
    latency(Math.round(now - (userEnd || speechStopped)), `you stopped→patient audio (think ${lastTiming?.think_ms} + check ${lastTiming?.check_ms} + TTS first audio ${lastTiming?.tts_first_audio_ms} ms)`);
    (window.__patientSays ||= []).push({ say: fin.say, feeling: fin.feeling, at: Date.now() });
    api("/api/tag_facts", { patient, text: fin.say, question: [...state.history].reverse().find((h) => h.role === "doctor")?.text || "" })
      .then((r) => r.json()).then((r) => {
        const earned = new Set(state.facts);
        markFacts(r.fact_ids); markLeaks((r.leaks || []).filter((id) => !earned.has(id)));
      }).catch(() => {});
  };
  const speakLine = async (fin) => {
    ensureTts(); speakAbort?.abort(); speakAbort = new AbortController();
    let started = false, carry = new Uint8Array(0);
    const keep = window.__capturePatientAudio ? [] : null;
    try {
      const r = await fetch(apiUrl("/api/speak"), { method: "POST", headers: { "Content-Type": "application/json" }, signal: speakAbort.signal,
        body: JSON.stringify({ patient, text: fin.say, token: fin.say_token, feeling: fin.feeling }) });
      if (!r.ok) throw new Error(`speak ${r.status}`);
      const rd = r.body.getReader();
      for (;;) {
        const { value, done } = await rd.read();
        if (done) break;
        const u8 = new Uint8Array(carry.length + value.length); u8.set(carry); u8.set(value, carry.length);
        const n = u8.length - (u8.length % 2); carry = u8.slice(n);
        if (!n) continue;
        const i16 = new Int16Array(u8.slice(0, n).buffer), f32 = new Float32Array(i16.length);
        for (let k = 0; k < i16.length; k++) f32[k] = i16[k] / 32768;
        if (keep) keep.push(i16);
        const buf = ttsCtx.createBuffer(1, f32.length, 24000); buf.copyToChannel(f32, 0);
        const src = ttsCtx.createBufferSource(); src.buffer = buf; src.connect(ttsGain);
        const t = Math.max(ttsCtx.currentTime + 0.02, nextT); src.start(t); nextT = t + buf.duration; srcs.push(src);
        if (!started) { started = true; onAudioStart(fin); }
      }
    } catch (e) {
      if (e.name === "AbortError") return;
      critical("TTS failed", e.message);
      if (!started) onAudioStart(fin);
    }
    if (keep) (window.__patientAudio ||= []).push({ say: fin.say, pcm: keep.map((a) => Array.from(a)).flat() });
    clearTimeout(speakEndTimer);
    speakEndTimer = setTimeout(onSpeechEnd, Math.max(0, (nextT - ttsCtx.currentTime) * 1000) + 80);
  };
  const critical = (msg, detail) => {
    console.error("PATIENT AUDIO CRITICAL:", msg, detail);
    (state.critical ||= []).push({ at: Date.now(), msg, detail: typeof detail === "string" ? detail : JSON.stringify(detail || "").slice(0, 300) });
    renderCritical();
  };
  const endVisit = (how) => {
    sessionEnded = true;
    if (how === "fed_up") {
      state.walkedOut = true;
      showToast(`🚪 Patient walked out`);
      setTimeout(() => { if (state.mode === "live") { stopAll(); simulatePostVisit(true); openDebriefModal(true); } }, 600);
    } else {
      status("The patient says goodbye and leaves.");
      setTimeout(() => { if (state.mode === "live") stopAll(true); }, 400);
    }
  };
  const onFinal = (fin, tl, t0) => {
    thinkInFlight = false; pending = "";
    gateState = fin.state || gateState;
    (state.head ||= []).push({ turn: state.head.length + 1, doctor: [...state.history].reverse().find((h) => h.role === "doctor")?.text || "",
      say: fin.say, thought: fin.thought, feeling: fin.feeling, leaving: fin.leaving });
    const lastQ = [...state.history].reverse().find((h) => h.role === "doctor")?.text || "";
    (window.__vipHead ||= []).push({ doctor: lastQ, say: fin.say, leaving: fin.leaving, ended: fin.ended, feeling: fin.feeling, thought: fin.thought, retried: fin.retried, fell_back: fin.fell_back });
    recordFlowNode(lastQ, fin.trust_delta || 0, fin.why || [], (fin.allowed || []).map((a) => a.id), fin.leaving === "fed_up" ? "walkout" : null);
    if (fin.avatar) { state.avatar?.applyServerSpec(fin.avatar); renderAvatarHud(fin.avatar); }
    if (fin.trust != null) { state.voice.trust = fin.trust; state.trustState = { trust: fin.trust, trust_vector: fin.avatar?.trust_vector }; trustMeter(); }
    if (fin.problems?.length) console.warn("hard check fell back:", fin.problems, fin.first_draft_problems);
    if (!fin.say) { waiting = false; setAvatarPhase("idle"); if (fin.ended) endVisit(fin.ended); return; }
    leaveAfter = fin.leaving || "no";
    thinking.release();                                   // gaze returns to the doctor right before the first audio
    lastTiming = { think_ms: fin.timings?.think, check_ms: fin.timings?.check, feeling_ms: tl.feeling, first_token_ms: fin.timings?.first_token,
      sent_at: performance.now(), doctor_stopped_at: userEnd || speechStopped, retried: !!fin.retried, fell_back: !!fin.fell_back };
    currentPatientTranscript = "";
    state.avatar?.resetSpeechText?.();
    asked = performance.now(); waiting = true;
    lastTiming.sent_at = performance.now();
    speakLine(fin);
    if (leaveAfter !== "no") setTimeout(() => { if (!sessionEnded && !patientTalking) endVisit(leaveAfter); }, 15000);   // safety net
  };
  // SPECULATIVE THINKING: the pass starts the moment a transcript exists. `holdMs` is how long he waits before SPEAKING (the doctor
  // may go on): the thinking runs inside that window, so the hold costs nothing unless thinking is faster than the hold. If more
  // doctor speech arrives, the think is aborted and started again on the merged text.
  const think = async (question, holdMs = 0) => {
    if (sessionEnded) return;
    const releaseAt = performance.now() + holdMs;
    trace("think_start", { holdMs, q: question.slice(-40), userSpeaking });
    clearTimeout(hold); hold = null; clearTimeout(gapTimer); gapTimer = null;   // `pending` stays: if the doctor goes on, the whole turn is thought again
    const seq = ++turnSeq;
    thinkAbort?.abort(); thinkAbort = new AbortController(); thinkInFlight = true;
    thinking.start(); status("Patient thinking…");
    const t0 = performance.now(), tl = {};
    let fin = null;
    try {
      const r = await fetch(apiUrl("/api/mind/turn"), { method: "POST", headers: { "Content-Type": "application/json" }, signal: thinkAbort.signal,
        body: JSON.stringify({ case: caseOf(patient), patient, history: state.history, state: gateState, visit: $("visit")?.value || "fresh", doctor: $("doctor_name")?.value || "student" }) });
      if (!r.ok) throw new Error(`mind ${r.status}`);
      const rd = r.body.getReader(), dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await rd.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf("\n\n")) >= 0) {
          const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
          if (!chunk.startsWith("data:")) continue;
          const ev = JSON.parse(chunk.slice(5));
          if (ev.type === "feeling" && seq === turnSeq) { tl.feeling = Math.round(performance.now() - t0); thinking.feeling(ev.feeling); }
          if (ev.type === "final") fin = ev;
        }
      }
    } catch (e) {
      thinkInFlight = false;
      if (e.name !== "AbortError") { status(`Patient could not answer: ${e.message}`); thinking.cancel(); }
      return;
    }
    const wait = releaseAt - performance.now();
    if (wait > 0 && fin) await new Promise((r) => setTimeout(r, wait));            // thinking was faster than the hold: wait out the rest
    // The doctor started talking again while he was thinking: nothing is spoken, he waits for the whole turn and thinks again.
    if (seq !== turnSeq || userSpeaking || !fin) { trace("think_discard", { stale: seq !== turnSeq, userSpeaking, q: question.slice(-30) }); thinkInFlight = false; return; }
    trace("think_speak", { q: question.slice(-30), waited: Math.round(Math.max(0, wait)) });
    onFinal(fin, tl, t0);
  };
  const respondAfterGap = (question) => think(question, 0);

  dc.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    switch (ev.type) {
      case "input_audio_buffer.speech_started":
        trace("speech_started");
        userSpeaking = true;
        turnSeq++;
        clearTimeout(state.silenceTimer); state.silenceTimer = null;
        clearTimeout(hold); hold = null;
        clearTimeout(gapTimer); gapTimer = null;
        if (thinkInFlight) {                       // he was still thinking: drop it, wait for the whole turn, think again
          thinkAbort?.abort(); thinkInFlight = false; thinking.cancel();
        }
        if (waiting && !patientTalking) { waiting = false; thinking.cancel(); speakAbort?.abort(); }   // never talks over the doctor
        if (patientTalking && ttsGain) ttsGain.gain.value = 0.08;   // nearly silent while the doctor speaks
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
          if (real) {
            say("doctor", ev.transcript.trim(), "you");
            if (ev.item_id) liveItems.push(ev.item_id);
          }
          pttHeard(real ? ev.transcript.trim() : "");
          break;
        }
        let rawText = (ev.transcript || "").trim();
        trace("transcript", { text: rawText.slice(0, 60), kind: turnKind(rawText), userSpeaking });
        if (REFUSAL_RE.test(rawText)) { (window.__vipEvents ||= []).push({ ev: "transcript_refusal", text: rawText }); rawText = UNCLEAR_TURN; }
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
        clearTimeout(hold); hold = null;
        if (!mergeDoctor(rawText)) say("doctor", rawText, "you");
        if (ev.item_id) liveItems.push(ev.item_id);
        if (patientTalking || waiting) {
          if (patientTalking && currentPatientTranscript.trim()) {
            cutOffDraft = currentPatientTranscript.trim();
          }
          const was = patientTalking;
          stopSpeaking(); waiting = false;
          if (was) { state.voice.interruptions++; cutIn = true; setAvatarPhase("interrupted"); }
        }
        if (ttsGain) ttsGain.gain.value = 1;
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
          think(pending, HOLD_MS);                                         // unfinished: thinking now, speaks after the hold
        } else if (!/\?\s*$/.test(pending)) {                     // a finished statement: a beat for the doctor to go on
          status("Listening…");
          think(pending, HOLD_STATEMENT_MS);
        } else {
          respondAfterGap(pending);
        }
        break;
      }
      // Realtime must never produce patient output. If it ever does, that is a critical failure: cancel it, never play it,
      // log it and show it in the debug panel.
      case "response.created": case "output_audio_buffer.started": case "response.output_audio.delta": case "response.audio.delta":
      case "response.output_audio_transcript.delta": case "response.audio_transcript.delta": case "response.output_text.delta":
      case "response.output_audio_transcript.done": case "response.audio_transcript.done": case "response.output_text.done":
        critical(`Realtime produced patient output (${ev.type})`, ev.transcript || ev.delta || ev.response?.id || "");
        send({ type: "response.cancel" });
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
        const was = patientTalking; stopSpeaking(); thinkAbort?.abort(); waiting = false;
        if (was) state.voice.interruptions++;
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
        heard.then((q) => { if (q) think(q); else { thinking.cancel(); setAvatarPhase("idle"); } });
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
    await speak(p.speech, "patients", patient);
    if (state.agendaEnd) break;
  }
  setAvatarPhase("idle");
  status(state.stop ? "Stopped." : "Auto demo finished.");
  busy(false);
}

// ---------- text fallback ----------
// Text mode + auto demo go through the patient engine loop (gate -> LLM -> validator -> said ledger,
// vip/engine_api.py); the engine's state is kept here and echoed back each turn.
async function patientTurn(body) {
  const visit = $("visit")?.value || "fresh";
  const j = await (await api("/api/engine/patient_turn", { ...body, visit, state: state.gateText || {} })).json();
  if (j.state) state.gateText = j.state;
  if (j.ended) state.agendaEnd = j.ended;                  // he left: no further patient replies, ever
  if (j.thought !== undefined && body.history?.length) {
    (state.head ||= []).push({ turn: state.head.length + 1, doctor: [...body.history].reverse().find((h) => h.role === "doctor")?.text || "",
      say: j.speech, thought: j.thought, feeling: j.feeling, leaving: j.leaving });
  }
  return j;
}

async function sendText(e) {
  e.preventDefault();
  if (state.mode === "auto") { status("Auto demo is running: stop it before typing."); return; }
  const q = $("textin").value.trim();
  if (!q) return;
  if (state.agendaEnd || state.walkedOut) { status("The visit is over. Start a new consultation to talk to him again."); return; }
  $("textin").value = "";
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
  if (p.closing) setTimeout(() => { status("The patient has said goodbye."); openDebriefModal(false); }, 600);
  recordFlowNode(q, p.trust_delta || 0, p.why || [], p.fact_ids || [], p.exit_action);
  if (p.speech) say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
  markFacts(p.fact_ids);
  if (p.exit_action === "warn") showToast(`⚠ ${p.exit_line}`);
  if (p.exit_action === "walkout") {
    state.walkedOut = true;
    status("Patient walked out of the consultation.");
    showToast(`🚪 Patient walked out!`);
    simulatePostVisit(true);
  }
  if ($("speak").checked) await speak(p.speech, "patients", patient);
  else setAvatarPhase("idle");
}

function stopAll(showDebrief = false) {
  state.stop = true;
  state.liveSnap = null;
  state.liveRewind = null;
  clearTimeout(state.liveTimer); state.liveTimer = null;
  clearTimeout(state.silenceTimer); state.silenceTimer = null;
  if (state.pttOff) { state.pttOff(); state.pttOff = null; }
  if (state.cleanup) { state.cleanup(); state.cleanup = null; }
  if (state.meter) { clearInterval(state.meter.timer); state.meter.ctx.close(); state.meter = null; }
  if (state.rec) { state.rec.abort(); state.rec = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  setAvatarPhase("idle");
  busy(false);
  status(state.walkedOut ? "Consultation ended — patient walked out." : "Consultation finished.");
  saveVisit();
  autosave(true);
  const hasTurns = state.history.filter((h) => h.role === "doctor" && h.text !== "(enters)").length >= 1;
  if (hasTurns) {
    simulatePostVisit(false);
    if (showDebrief) openDebriefModal(state.walkedOut);
  }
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

// Every consultation is logged automatically (one file per session, rewritten as it grows), so no visit is
// lost when nobody clicks Save. The Save button writes the same file.
function logPayload() {
  const mode = state.mode === "idle" ? "session" : state.mode;
  if (!state.sessionId) {
    const d = new Date(), z = (n) => String(n).padStart(2, "0");
    state.sessionId = `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}-${mode}`;
  }
  return {
    session_id: state.sessionId, mode, ...sel(),
    history: state.history, latencies: state.latencies, facts: [...state.facts],
    leaks: state.leaks, tokens: state.tok, plans: state.plans,
    avatar_final: state.avatar?.getSnapshot()?.state || null,
    critical: state.critical || [],
    head: state.head || [],            // per turn: doctor said / patient said / patient thought / feeling (teacher view)
    voice_timings: state.timings || [],
  };
}
const hasDoctorTurn = () => state.history.some((h) => h.role === "doctor" && h.text !== "(enters)");
function autosave(now = false) {
  clearTimeout(state.autosaveTimer);
  if (!hasDoctorTurn()) return;
  const go = () => api("/api/log", logPayload()).catch(() => {});
  if (now) go(); else state.autosaveTimer = setTimeout(go, 1500);
}
addEventListener("pagehide", () => {
  if (hasDoctorTurn()) navigator.sendBeacon(apiUrl("/api/log"), new Blob([JSON.stringify(logPayload())], { type: "application/json" }));
});

async function save() {
  const r = await (await api("/api/log", logPayload())).json();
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
  $("banner").textContent = note;
  $("banner").hidden = !note;
  if ($("conn-label")) {
    const pill = $("conn-pill");
    if (cfg.fake) {
      $("conn-label").textContent = "Offline Demo";
      pill?.classList.add("warn");
    } else if (!cfg.openai_voice) {
      $("conn-label").textContent = "Browser Voice";
      pill?.classList.add("warn");
    } else {
      $("conn-label").textContent = "Live Voice Ready";
      pill?.classList.remove("warn");
    }
  }
  cfg.patients.forEach((p) => {
    const tag = p.custom ? " ★ Custom" : "";
    $("patient").add(new Option(`${p.label}${tag}`, p.id));
  });
  // Random pick: a different patient (any case) each time it is chosen.
  $("patient").add(new Option("🎲 Surprise me: random patient", "__random__"));
  cfg.doctors.forEach((d) => $("doctor").add(new Option(d.label, d.id)));

  // Propagate ?api=<tunnel-url> across Student <-> Teacher navigation links
  if (_qpApi) {
    document.querySelectorAll('a[href="/teacher"], a[href="./teacher.html"], a[href="/"], a[href="./"]').forEach((a) => {
      const u = new URL(a.getAttribute("href"), location.href);
      u.searchParams.set("api", _qpApi);
      a.setAttribute("href", u.pathname + u.search);
    });
  }

  // URL handoff from Teacher Studio (/?patient=<id>&visit=<visit>)
  const qp = new URLSearchParams(location.search);
  if (qp.has("patient") && cfg.patients.some((p) => p.id === qp.get("patient"))) {
    $("patient").value = qp.get("patient");
  }
  if (qp.has("visit") && ["fresh", "remembered", "good", "bad", "results", "companion"].includes(qp.get("visit"))) {
    $("visit").value = qp.get("visit");
  }

  // Companion tabs (Transcript / Feedback Coach / Judge Metrics)
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $(btn.dataset.tab)?.classList.add("active");
    };
  });

  const renderFacts = () => {
    factNodes.clear(); $("facts").replaceChildren();
    caseView($("patient").value).facts.forEach((f) => {
      const li = document.createElement("li");
      li.dataset.id = f.id;
      li.innerHTML = `<span>${f.topic} <small style="color:var(--quiet)">(${f.id})</small></span><span class="diff-tag">Tier ${f.tier}</span>`;
      factNodes.set(f.id, li);
      $("facts").append(li);
    });
    updateCoachPanel();
  };
  renderFacts();

  const initialEntry = cfg.patients.find((p) => p.id === $("patient").value) || cfg.patients[0];
  const firstSpec = initialEntry?.avatar;
  // Warm every roster patient's 3D rig + face in the background, so switching patient is near-instant
  // (a cold switch spent seconds downloading a 14 MB GLB). Current patient first, then the rest.
  const warm = async () => {
    const ids = [];
    for (const p of [initialEntry, ...cfg.patients]) {
      const ident = p?.avatar?.identity;
      if (!ident) continue;
      ids.push(ident.avatar_model || await pickModel3D(ident).catch(() => null));
    }
    await preloadModels3D(ids.filter(Boolean));
  };
  warm().catch(() => {});   // in parallel with the first avatar (shared cache); waiting for it cost ~8 s
  state.avatar = await createPatientAvatar($("avatar-mount"), {
    identity: firstSpec?.identity || cfg.case.identity,
    persona: firstSpec?.persona || initialEntry?.id,
    initialState: firstSpec?.state,
    showBadge: false,
  });
  await syncPersonaAndVisitPreview();


  if (qp.has("patient")) {
    status(`Loaded ${initialEntry?.avatar?.identity?.name || initialEntry?.label} from Teacher Studio. Click Start Video Call to begin!`);
  }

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
  $("visit").onchange = () => { if (state.mode === "idle") resetSession(); syncPersonaAndVisitPreview(); updateCoachPanel(); };
  if ($("osce")) $("osce").onchange = () => { if (state.mode === "idle") resetSession(); updateCoachPanel(); };

  const guard = (fn) => () => fn().catch((err) => { status(err.message); busy(false); });
  $("live").onclick = guard(startLive);
  $("auto").onclick = guard(runAuto);
  $("stop").onclick = () => stopAll(true);
  $("save").onclick = guard(save);
  if ($("btn-post-visit")) $("btn-post-visit").onclick = () => simulatePostVisit(false);
  if ($("btn-finish-debrief")) $("btn-finish-debrief").onclick = () => {
    if (state.mode !== "idle") stopAll(true);
    else openDebriefModal(false);
  };
  if ($("dx-form")) $("dx-form").onsubmit = (e) => { e.preventDefault(); renderDebriefResults($("dx-input").value.trim()); };
  if ($("dx-skip")) $("dx-skip").onclick = () => renderDebriefResults("");
  if ($("db-close")) $("db-close").onclick = () => { $("debrief-modal").hidden = true; };
  if ($("db-export-sbar")) $("db-export-sbar").onclick = () => generateClinicalNote("sbar", true);
  if ($("db-save")) $("db-save").onclick = guard(save);
  if ($("db-restart")) $("db-restart").onclick = () => { $("debrief-modal").hidden = true; resetSession(); syncPersonaAndVisitPreview(); };
  if ($("note-fmt-sbar")) $("note-fmt-sbar").onclick = () => {
    noteFormat = "sbar";
    $("note-fmt-sbar").style.background = "var(--accent-soft)"; $("note-fmt-sbar").style.color = "var(--accent)";
    $("note-fmt-soap").style.background = "var(--panel-soft)"; $("note-fmt-soap").style.color = "var(--ink-soft)";
    generateClinicalNote("sbar", false);
  };
  if ($("note-fmt-soap")) $("note-fmt-soap").onclick = () => {
    noteFormat = "soap";
    $("note-fmt-soap").style.background = "var(--accent-soft)"; $("note-fmt-soap").style.color = "var(--accent)";
    $("note-fmt-sbar").style.background = "var(--panel-soft)"; $("note-fmt-sbar").style.color = "var(--ink-soft)";
    generateClinicalNote("soap", false);
  };
  if ($("btn-gen-note")) $("btn-gen-note").onclick = () => generateClinicalNote(noteFormat, false);
  if ($("btn-copy-note")) $("btn-copy-note").onclick = async () => {
    if (!lastGeneratedNote) return;
    try { await navigator.clipboard.writeText(lastGeneratedNote.markdown); showToast("Copied clinical note to clipboard ✓"); }
    catch { showToast("Copy failed — use Download .md"); }
  };
  if ($("btn-dl-note")) $("btn-dl-note").onclick = downloadClinicalNote;
  if ($("btn-fhir")) $("btn-fhir").onclick = guard(downloadFhir);
  if ($("btn-scribe")) $("btn-scribe").onclick = guard(scribeCheck);
  $("textform").onsubmit = (e) => sendText(e).catch((err) => status(err.message));
}
init();
