// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback,
// visit memory + trust gain meter, and real-time WebGL2 Human Patient Avatar driven by persona & adaptive trust vectors.
import { createPatientAvatar } from "/static/avatar-sdk.js";
import { preloadModels3D, pickModel3D } from "/static/avatar-3d.js";
import { createWorkspace } from "/static/workspace.js";

const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const _qpApi = new URLSearchParams(location.search).get("api");
const API_BASE = (_qpApi || window.VIP_API || window.VIP_API_URL || "").trim().replace(/\/+$/, "");
const apiUrl = (path) => (API_BASE && path.startsWith("/") ? `${API_BASE}${path}` : path);
const state = {
  history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, rec: null, stop: false, cfg: null,
  tok: { in: 0, cached: 0, out: 0 }, liveTimer: null, leaks: [], plans: [],
  avatar: null, trustState: {}, voice: null,
  snapshots: [], flow: [], walkedOut: false, silenceTimer: null, silenceCount: 0, lastPatientDoneAt: 0,
};
const workspace = createWorkspace({
  signals: () => ({ mic: state.meter?.rms, patient: state.avatar?.audio?.analyser }),
});
const htmlText = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[character]));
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
    $("bar-patient").textContent = identity.name || "Patient";
    const job = (identity.job || "").split(",")[0];
    $("avatar-sub").textContent = job ? `${job[0].toUpperCase()}${job.slice(1)}` : "GP consultation";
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
  for (const tier of [2, 3]) {
    const tick = $(`theta${tier}-tick`);
    tick.hidden = theta[tier] == null;
    if (!tick.hidden) tick.style.left = `${Math.round(theta[tier] * 100)}%`;
  }

  const tv = avState.trust_vector || {};
  if (tv.rapport != null) $("tv-rap").textContent = tv.rapport.toFixed(2);
  if (tv.emotional_safety != null) $("tv-saf").textContent = tv.emotional_safety.toFixed(2);
  if (tv.clinical_confidence != null) $("tv-cli").textContent = tv.clinical_confidence.toFixed(2);
}

function setAvatarPhase(phase) {
  state.avatar?.setPhase(phase);
  if ($("avatar-phase")) $("avatar-phase").textContent = phase;
  const card = $("avatar-card");
  card.classList.toggle("speaking", phase === "speaking");
  card.classList.toggle("listening", phase === "listening");
  workspace.phase(phase);
  if (phase === "idle" && $("status").textContent === "Patient speaking…") status("");
}

function updateCoachPanel() {
  const curCase = caseView($("patient").value);
  const totalFacts = curCase?.facts?.length || 0;
  const got = state.facts.size;
  workspace.debriefAvailable(hasDoctorTurn());
  $("facts-badge").hidden = got === 0;
  $("facts-badge").textContent = `${got}/${totalFacts}`;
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
      tips.unshift(`Results to deliver: ${state.newsBrief.tests} showed that ${state.newsBrief.result}. Plan: ${state.newsBrief.plan}.`,
        "Use SPIKES: Setting · Perception (what do they know?) · Invitation · Knowledge (warning shot, plain words) · Emotions (pause, name the feeling) · Strategy & summary.");
    }
  }
  tipsEl.innerHTML = tips.map((t) => `<li>${htmlText(t)}</li>`).join("");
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
    .map(([k, v]) => `<div class="vital-tile"><dt>${htmlText(k)}</dt><dd>${htmlText(v)}</dd></div>`)
    .join("") || `<div class="vital-tile"><dt>Vitals</dt><dd>Not recorded</dd></div>`;

  const fillList = (elId, items, fallback) => {
    const arr = (items || []).filter(Boolean);
    $(elId).innerHTML = arr.length
      ? arr.map((x) => `<li>${htmlText(x)}</li>`).join("")
      : `<li class="reading-note">${fallback}</li>`;
  };
  fillList("ehr-dx", mr.prior_diagnoses, "No prior diagnoses on file.");
  fillList("ehr-meds", mr.medications_on_file, "No regular medications on file.");
  fillList("ehr-labs", mr.past_labs, "No recent laboratory results on file.");
  fillList("ehr-visits", mr.previous_visits, "No prior clinic notes recorded.");
  $("ehr-allergies").textContent = `Allergies: ${mr.allergies || "NKDA"}`;
  if ($("case-hash")) {
    const rawHash = curCase?.case_hash || state.cfg?.cases?.[caseOf(patientId)]?.case_hash || "–";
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
    el.innerHTML = `<li class="reading-note">No history elicited yet — ask the patient open questions to document today's encounter.</li>`;
    return;
  }
  el.innerHTML = disclosed.map((f) => `<li><strong>${htmlText(f.topic)}</strong> <small class="reading-note">(${htmlText(f.id)} · Tier ${htmlText(f.tier)})</small></li>`).join("");
}

async function syncPersonaAndVisitPreview() {
  const patientId = $("patient").value;
  const visit = $("visit")?.value || "fresh";
  const entry = state.cfg?.patients?.find((p) => p.id === patientId);
  const spec = entry?.avatar;
  if (!spec) return;

  if ($("patient-diff-tag")) {
    const diff = entry.difficulty || "standard";
    $("patient-diff-tag").hidden = false;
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
    m.rms = rms;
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
  autosave(true);            // flush the previous consultation before its state is cleared
  state.sessionId = null;
  workspace.reset();
  state.sessionSelection = null;
  Object.assign(state, {
    history: [], latencies: [], leaks: [], plans: [], trustState: {}, voice: null,
    gateText: undefined, tok: { in: 0, cached: 0, out: 0 },
    snapshots: [], flow: [], walkedOut: false, silenceCount: 0, lastPatientDoneAt: 0,
  });
  state.facts.clear();
  factNodes.forEach((li) => {
    li.classList.remove("on", "leak");
    const warning = li.querySelector(".disclosure-state");
    if (warning) warning.hidden = true;
  });
  workspace.transcript.clear();
  updateDisclosureCount();
  $("postvisit-box").hidden = true;
  $("db-spikes")?.remove();
  if ($("debrief-modal").open) $("debrief-modal").close();
  $("dx-input").value = "";
  lastGeneratedNote = null;
  $("ehr-note-preview").hidden = true;
  $("ehr-note-preview").textContent = "";
  $("btn-copy-note").disabled = true;
  $("btn-dl-note").disabled = true;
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
        <span>Turn ${i + 1}${htmlText(factsTxt)}${warnTxt}</span>
        <span class="flow-delta ${cls}">${sign}${(n.delta || 0).toFixed(2)}${htmlText(whyTxt)}</span>
      </div>
      <div>${htmlText(n.question)}</div>
    </div>`;
  }).join("");
}

function recordFlowNode(question, delta = 0, why = [], facts = [], exit_action = null) {
  if (!question || question === "(enters)") return;
  state.flow.push({ question, delta, why, facts, exit_action });
  renderFlowchart();
}

const CLOSING_RE = /\b(goodbye|good bye|bye for now|take care|see you (soon|next|later)|have a (good|great|nice) (day|afternoon|evening)|that'?s (all|everything) for today|all done for today|we'?re all done|end (the )?consultation)\b/i;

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
  $("debrief-error").hidden = true;
  $("dx-form").hidden = autoReveal;
  $("debrief-results").hidden = !autoReveal;
  $("debrief-badge").textContent = "Debrief";
  $("debrief-badge").className = "diff-tag standard";
  $("db-spikes")?.remove();
  if (!modal.open) modal.showModal();
  if (autoReveal) {
    renderDebriefResults("");
  } else {
    $("dx-input").focus();
  }
}

async function renderDebriefResults(studentDx = "") {
  const { patient } = sel();
  const history = state.history;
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
    if (history !== state.history || !$("debrief-modal").open) return;
    $("debrief-error").hidden = true;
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
    $("db-pv-outcomes").innerHTML = (r.outcomes || []).map((o) =>
      `<div class="pv-item"><strong><span>${htmlText(o.task)}</span><span class="pv-tag ${htmlText(o.status)}">${htmlText(o.status)}</span></strong><p>${htmlText(o.detail)}</p></div>`
    ).join("");
  } catch (err) {
    if (history !== state.history || !$("debrief-modal").open) return;
    $("debrief-error").textContent = "Debrief failed. " + err.message;
    $("debrief-error").hidden = false;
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
  box.innerHTML = "<div class='postvisit-head'><h4>Breaking bad news · SPIKES</h4><span class='diff-tag'>scoring…</span></div>";
  try {
    const r = await (await api("/api/bad_news/score", { patient, history: state.history })).json();
    const rows = r.steps.map((s) => `<div class="pv-item"><strong><span>${htmlText(s.name)}</span><span class="pv-tag ${s.score === 2 ? "passed" : s.score === 1 ? "partial" : "missed"}">${s.score}/2</span></strong>`
      + (s.evidence ? `<p>“${htmlText(s.evidence)}”</p>` : "") + (s.tip ? `<p><em>Next time:</em> ${htmlText(s.tip)}</p>` : "") + "</div>").join("");
    const extra = [(r.jargon || []).length ? `Unexplained jargon: ${htmlText(r.jargon.join(", "))}` : "",
      (r.false_reassurance || []).length ? `False reassurance: “${htmlText(r.false_reassurance[0])}”` : ""].filter(Boolean).map((t) => `<p>${t}</p>`).join("");
    box.innerHTML = `<div class="postvisit-head"><h4>Breaking bad news · SPIKES</h4><span class="diff-tag">${r.total}/${r.max}</span></div>`
      + `<p class="reading-note">${htmlText(r.headline)}</p>${extra}<div class="postvisit-list">${rows}</div>`;
  } catch (err) {
    box.innerHTML = `<p>SPIKES scoring failed: ${htmlText(err.message)}</p>`;
  }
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
  const history = state.history;
  for (const format of ["sbar", "soap"]) {
    $("note-fmt-" + format).setAttribute("aria-pressed", String(format === fmt));
  }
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
    if (history !== state.history || noteFormat !== fmt) return;
    lastGeneratedNote = r;
    const pre = $("ehr-note-preview");
    if (pre) {
      pre.textContent = r.markdown;
      pre.hidden = false;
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
  const history = state.history;
  try {
    const r = await (await api("/api/post_visit", {
      patient,
      facts: [...state.facts],
      history: state.history,
      trust_start: state.voice?.trustStart ?? null,
      trust_end: state.voice?.trust ?? state.trustState?.trust ?? null,
      walked_out: !!state.walkedOut,
    })).json();
    if (history !== state.history) return;
    box.className = `postvisit-card ${r.tone || "warn"}`;
    box.hidden = false;
    $("pv-grade").textContent = r.grade;
    $("pv-grade").className = `diff-tag ${r.tone === "good" ? "easy" : r.tone === "danger" ? "hard" : "challenging"}`;
    $("pv-headline").textContent = `${r.headline} (Tier-2: ${r.tier2_ratio}, Tier-3: ${r.tier3_ratio})`;
    $("pv-outcomes").innerHTML = (r.outcomes || []).map((o) =>
      `<div class="pv-item"><strong><span>${htmlText(o.task)}</span><span class="pv-tag ${htmlText(o.status)}">${htmlText(o.status)}</span></strong><p>${htmlText(o.detail)}</p></div>`
    ).join("");
    if (openCoachTab) {
      workspace.showObservation("coach-tab");
    }
  } catch (err) {
    status(`Post-visit simulation failed: ${err.message}`);
  }
}

function rewindToSnapshot(snapIdx) {
  const snap = state.snapshots[snapIdx];
  if (!snap) return;
  const wasLive = state.mode === "live" && Boolean(state.liveRewind);
  if (!wasLive && state.mode !== "idle") stopAll();
  const prevQuestion = snap.question || "";
  state.history = JSON.parse(JSON.stringify(snap.history));
  state.facts = new Set(snap.facts);
  state.leaks = [...snap.leaks];
  state.latencies = snap.latencies.slice();
  state.plans = snap.plans.slice();
  renderLatency();
  $("nat").textContent = "–";
  updateNaturalness();
  state.gateText = snap.gateText ? JSON.parse(JSON.stringify(snap.gateText)) : undefined;
  state.trustState = JSON.parse(JSON.stringify(snap.trustState || {}));
  state.voice = snap.voice ? JSON.parse(JSON.stringify(snap.voice)) : state.voice;
  if (wasLive && state.voice) state.voice.live = true;
  state.flow = JSON.parse(JSON.stringify(snap.flow || []));
  state.snapshots = state.snapshots.slice(0, snapIdx);
  state.walkedOut = false;
  state.stop = false;
  state.lastPatientDoneAt = 0;
  lastGeneratedNote = null;
  $("ehr-note-preview").hidden = true;
  $("btn-copy-note").disabled = $("btn-dl-note").disabled = true;

  // If a live video call is active, keep it running and rewind the Realtime session in-place!
  if (wasLive && state.liveRewind) {
    state.liveRewind(snap);
  }

  workspace.transcript.clear();
  let doctorTurn = 0;
  for (const utterance of state.history) {
    if (utterance.text === "(enters)") continue;
    const index = utterance.role === "doctor" ? doctorTurn++ : -1;
    const rewind = index >= 0 && index < state.snapshots.length ? () => rewindToSnapshot(index) : null;
    workspace.transcript.final(utterance, speakerName(utterance.role, utterance.note || ""), null, rewind);
  }

  // Rebuild fact checklist & avatar
  factNodes.forEach((li, fid) => {
    li.classList.toggle("on", state.facts.has(fid));
    li.classList.toggle("leak", state.leaks.includes(fid));
    li.querySelector(".disclosure-state").hidden = !state.leaks.includes(fid);
  });
  if (state.trustState?.trust != null) {
    state.avatar?.update({ trust: state.trustState.trust, trust_vector: state.trustState.trust_vector });
    renderAvatarHud(state.avatar?.getSnapshot()?.state);
  }
  if ($("postvisit-box")) $("postvisit-box").hidden = true;
  updateDisclosureCount();
  trustMeter();
  updateCoachPanel();
  renderFlowchart();
  autosave(true);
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
  if (!r.ok) {
    if (r.status === 403 && !API_BASE && location.pathname === "/teacher/simulation") {
      location.assign("/teacher?next=/teacher/simulation");
    }
    throw new Error(`${path}: ${r.status} ${await r.text()}`);
  }
  return r;
}

function speakerName(role, note) {
  if (role === "patient") {
    const patientId = note.split(" · ")[0] || $("patient").value;
    return state.cfg?.patients?.find((p) => p.id === patientId)?.avatar?.identity?.name || "Patient";
  }
  if (note !== "you" && note !== "typed") return "Doctor";
  const name = $("doctor_name").value.trim();
  return name && name.toLowerCase() !== "student" ? `${name} (doctor)` : "You (doctor)";
}

function say(role, text, note = "", itemId) {
  state.sessionSelection ||= sel();
  let snapIdx = -1;
  if (role === "doctor" && text !== "(enters)") {
    snapIdx = state.snapshots.length;
    const liveInfo = state.liveSnap ? state.liveSnap() : {};
    state.snapshots.push({
      question: text,
      history: JSON.parse(JSON.stringify(state.history)),
      facts: [...state.facts],
      leaks: [...state.leaks],
      latencies: state.latencies.slice(),
      plans: state.plans.slice(),
      gateText: state.gateText ? JSON.parse(JSON.stringify(state.gateText)) : null,
      trustState: JSON.parse(JSON.stringify(state.trustState || {})),
      voice: state.voice ? JSON.parse(JSON.stringify(state.voice)) : null,
      flow: JSON.parse(JSON.stringify(state.flow || [])),
      ...liveInfo,
    });
  }
  const utterance = { role, text, note, t: Date.now() };
  state.history.push(utterance);
  if (text !== "(enters)") {
    workspace.lockPatient();
    const rewind = snapIdx >= 0 ? () => rewindToSnapshot(snapIdx) : null;
    workspace.transcript.final(utterance, speakerName(role, note), itemId, rewind);
    autosave();
  }
  if (role === "patient") updateNaturalness();
  updateCoachPanel();
}

function updateNaturalness() {
  const el = $("nat");
  if (!el) return;
  const history = state.history;
  const turns = history.filter((h) => h.role === "patient").map((h) => h.text);
  if (!turns.length) return;
  const latencies_ms = state.latencies.map((l) => l.ms);
  api("/api/naturalness", { turns, latencies_ms }).then((r) => r.json()).then((d) => {
    if (d.score == null || history !== state.history) return;
    const m = d.metrics || {};
    const parts = [];
    if (m.words_per_turn) parts.push(`${m.words_per_turn.ours}w/turn`);
    if (m.short_turns) parts.push(`${Math.round(m.short_turns.ours * 100)}% short`);
    if (m.filler_rate) parts.push(`${m.filler_rate.ours} fillers/100w`);
    renderReading(el, `${d.score}/100`, parts.join(" · "));
  }).catch(() => {});
}

function latency(ms, label) {
  state.latencies.push({ ms, label });
  renderLatency();
}

function renderLatency() {
  const latest = state.latencies.at(-1);
  if (!latest) { $("lat").textContent = "–"; return; }
  const { ms, label } = latest;
  const xs = state.latencies.map((l) => l.ms).sort((a, b) => a - b);
  const pct = (p) => xs[Math.min(xs.length - 1, Math.floor(p * xs.length))];
  renderReading($("lat"), `${ms} ms`, `P50 ${pct(0.5)} ms · P95 ${pct(0.95)} ms · n=${xs.length}`, label);
}

function renderReading(element, value, summary, detail) {
  const number = document.createElement("strong");
  number.className = "measurement-value";
  number.textContent = value;
  element.replaceChildren(number);
  for (const text of [summary, detail]) {
    if (!text) continue;
    const line = document.createElement("span");
    line.className = "measurement-note";
    line.textContent = text;
    element.append(line);
  }
}

const factNodes = new Map();
function updateDisclosureCount() {
  const disclosed = [...factNodes.values()].filter((node) => node.classList.contains("on")).length;
  workspace.disclosures(disclosed);
}

function markFacts(ids = []) {
  for (const id of ids) {
    state.facts.add(id);
    factNodes.get(id)?.classList.add("on");
  }
  updateDisclosureCount();
  updateCoachPanel();
}

function markLeaks(ids = []) {
  for (const id of ids) {
    if (!state.leaks.includes(id)) state.leaks.push(id);
    const node = factNodes.get(id);
    if (!node) continue;
    node.classList.add("leak");
    node.querySelector(".disclosure-state").hidden = false;
  }
  updateCoachPanel();
}

function status(s, error = false) { workspace.status(s, error); }
function busy(on, mode) {
  state.mode = on ? mode : "idle";
  workspace.busy(on, mode);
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
  state.stop = false;
  const history = state.history;
  const isCurrent = () => history === state.history && !state.stop;
  const releaseMic = ({ raw, info }) => {
    info.close();
    raw.getTracks().forEach((track) => track.stop());
  };
  status("Requesting session & mic…");
  const { patient } = sel();
  const ptt = $("turnmode").value === "ptt";
  const filter = $("filter").value;
  // Parallelize session minting, persona preview, and mic setup to cut connection latency.
  const micSetup = navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: filter === "browser", autoGainControl: true },
  }).then((raw) => cleanMic(raw, filter).then((cleaned) => ({ raw, ...cleaned })));
  let sess, micRes;
  try {
    [, sess, micRes] = await Promise.all([
      syncPersonaAndVisitPreview(),
      api("/api/realtime/session", {
        patient, vad: ptt ? "none" : $("vad").value, silence_ms: +$("silence").value,
        threshold: +$("threshold").value, noise: $("mic").value,
        visit: $("visit").value, doctor: $("doctor_name").value, engine: true,
      }).then((r) => r.json()),
      micSetup,
    ]);
  } catch (error) {
    micSetup.then(releaseMic).catch(() => {});
    if (isCurrent()) throw error;
    return;
  }
  if (!isCurrent()) {
    releaseMic(micRes);
    return;
  }
  const { stream: mic, info } = micRes;
  if (sess.secret.fake) {
    releaseMic(micRes);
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
    $("remote").srcObject = e.streams[0];
    state.avatar?.connectAudioStream(e.streams[0]);
  };
  state.cleanup = () => releaseMic(micRes);
  status(`Mic: ${info.label}. Connecting…`);
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  const meter = micMeter(mic);
  state.meter = meter;
  let patientTalking = false;
  let lastSentSpeed = null;
  const dc = pc.createDataChannel("oai-events");
  const send = (ev) => { if (dc.readyState === "open") dc.send(JSON.stringify(ev)); };
  const audio = $("remote");
  let patientUtterance;
  const transcriptId = (event) => event.item_id
    ? `${event.item_id}:${event.content_index ?? 0}`
    : event.response_id && `${event.response_id}:${event.output_index ?? 0}:${event.content_index ?? 0}`;

  let speechStopped = 0, userEnd = 0, transcribed = 0, asked = 0, waiting = false, hold = null, gapTimer = null, target = 0;
  let userSpeaking = false, turnSeq = 0, closingCall = false;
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
    closingCall = false;
    clearTimeout(state.walkoutTimer); state.walkoutTimer = null;
    clearTimeout(hold); hold = null;
    clearTimeout(gapTimer); gapTimer = null;
    clearTimeout(state.silenceTimer); state.silenceTimer = null;
    if (patientTalking || waiting) {
      send({ type: "response.cancel" });
      send({ type: "output_audio_buffer.clear" });
    }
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
  const gateFor = (question, interrupted) => {
    const replyGapMs = state.lastPatientDoneAt ? Math.round(performance.now() - state.lastPatientDoneAt) : null;
    return Promise.race([
      api("/api/engine/turn", { patient, question, interrupted, reply_gap_ms: replyGapMs, state: gateState, voice: voiceState }).then((r) => r.json()),
      new Promise((r) => setTimeout(() => r(null), 600)),
    ]).catch(() => null);
  };
  const armSilenceTimer = () => {
    clearTimeout(state.silenceTimer); state.silenceTimer = null;
    if (ptt || state.walkedOut || state.silenceCount >= 2 || state.mode !== "live") return;
    const tr = state.cfg?.patients?.find((p) => p.id === patient)?.avatar?.persona || {};
    const waitMs = (tr.anxiety ?? 0.3) >= 0.6 ? 6500 : (tr.bluff ?? 0.4) >= 0.65 ? 11000 : 8500;
    state.silenceTimer = setTimeout(() => {
      if (state.mode !== "live" || patientTalking || userSpeaking || waiting || state.walkedOut) return;
      state.silenceCount++;
      const nudgeId = `sil${state.silenceCount}`;
      send({ type: "conversation.item.create", item: { id: nudgeId, type: "message", role: "system",
        content: [{ type: "input_text", text: "The doctor has gone silent for a long pause. Break the silence naturally in character in ONE short sentence (under 10 words) — e.g. asking if it's serious or making a wry remark. Reveal NO new medical facts." }] } });
      send({ type: "response.create" });
      showToast("Patient broke the awkward silence…");
    }, waitMs);
  };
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
    if (state.pc !== pc) return;
    clearTimeout(hold); hold = null;
    clearTimeout(gapTimer); gapTimer = null;
    pending = "";
    if (gate?.state) gateState = gate.state;
    if (gate) {
      const lastQ = [...state.history].reverse().find((h) => h.role === "doctor")?.text || "";
      recordFlowNode(lastQ, gate.trust_delta || 0, gate.why || [], (gate.allowed || []).map((a) => a.id), gate.exit_action);
      if (gate.exit_action === "warn") showToast(`⚠ ${gate.exit_line}`);
      if (gate.exit_action === "walkout") {
        state.walkedOut = true;
        showToast(`🚪 Patient walked out: "${gate.exit_line}"`);
        state.walkoutTimer = setTimeout(() => { if (state.pc === pc && state.walkedOut) stopAll(true); }, 4500);
      }
    }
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
    const closingNote = closingCall
      ? "The doctor is wrapping up and saying goodbye. Give a brief, natural, in-character closing goodbye (under 12 words) and reveal NO new medical facts."
      : "";
    // A conversation item, not response.create instructions: those would replace the session prompt.
    liveDirective = `vd${++planN}`;
    send({ type: "conversation.item.create", item: { id: liveDirective, type: "message", role: "system",
      content: [{ type: "input_text", text: [closingNote || gate?.note || GATE_DOWN, continuityNote, recentLines(), plan?.directive].filter(Boolean).join("\n\n") }] } }); // delivery last = most salient
    currentPatientTranscript = "";
    state.avatar?.resetSpeechText?.();
    setAvatarPhase("thinking");
    asked = performance.now(); waiting = true; status("Patient thinking…");
    send({ type: "response.create" });
  };
  const respondAfterGap = async (question) => {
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
    if (state.pc !== pc) return;
    const ev = JSON.parse(e.data);
    switch (ev.type) {
      case "input_audio_buffer.speech_started":
        userSpeaking = true;
        turnSeq++;
        clearTimeout(state.silenceTimer); state.silenceTimer = null;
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
      case "conversation.item.input_audio_transcription.delta":
        workspace.transcript.partial("doctor", transcriptId(ev), ev.delta, speakerName("doctor", "you"));
        break;
      case "conversation.item.input_audio_transcription.failed":
        workspace.transcript.discard("doctor", transcriptId(ev));
        status("Transcription failed. Try speaking again or type your question.", true);
        break;
      case "conversation.item.input_audio_transcription.completed": {
        transcribed = performance.now();
        const id = transcriptId(ev);
        if (ptt) {
          const real = !echoesPrompt(ev.transcript) && turnKind(ev.transcript) !== "noise";
          if (real) {
            say("doctor", ev.transcript.trim(), "you", id);
            if (ev.item_id) liveItems.push(ev.item_id);
            if (CLOSING_RE.test(ev.transcript) && state.snapshots.length >= 2) closingCall = true;
          } else workspace.transcript.discard("doctor", id);
          pttHeard(real ? ev.transcript.trim() : "");
          break;
        }
        const rawText = (ev.transcript || "").trim();
        const kind = echoesPrompt(rawText) ? "noise" : turnKind(rawText);
        if (kind === "noise") {
          workspace.transcript.discard("doctor", id);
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
        say("doctor", rawText, "you", id);
        if (ev.item_id) liveItems.push(ev.item_id);
        if (CLOSING_RE.test(rawText) && state.history.filter((h) => h.role === "doctor").length >= 2) {
          closingCall = true;
        }
        if (patientTalking || waiting) {
          if (patientTalking && currentPatientTranscript.trim()) {
            cutOffDraft = currentPatientTranscript.trim();
          }
          send({ type: "response.cancel" });
          send({ type: "output_audio_buffer.clear" });
          waiting = false;
          if (patientTalking) {
            workspace.transcript.discard("patient", patientUtterance, { interrupted: true });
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
        state.lastPatientDoneAt = performance.now();
        state.avatar?.resetSpeechText?.();
        setAvatarPhase("idle");
        if (closingCall && ev.type === "output_audio_buffer.stopped") {
          closingCall = false;
          stopAll(true);
        } else {
          armSilenceTimer();
        }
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
        state.avatar?.pushSpeechText?.(ev.delta || "");
        patientUtterance = transcriptId(ev);
        workspace.transcript.partial("patient", patientUtterance, ev.delta, speakerName("patient", patient));
        break;
      case "response.output_audio_transcript.done":
      case "response.audio_transcript.done":
        if (ev.item_id) liveItems.push(ev.item_id);
        currentPatientTranscript = ev.transcript || currentPatientTranscript;
        state.avatar?.endSpeechText?.(ev.transcript || null);
        patientUtterance = transcriptId(ev);
        say("patient", ev.transcript || "…", patient, patientUtterance);
        { const q = [...state.history].reverse().find((h) => h.role === "doctor")?.text || "";
          const history = state.history;
          api("/api/tag_facts", { patient, text: ev.transcript || "", question: q }).then((r) => r.json())
            .then((r) => {
              if (history !== state.history) return;
              const earned = new Set(state.facts);           // a fact said again after it was earned is no leak
              markFacts(r.fact_ids); markLeaks((r.leaks || []).filter((id) => !earned.has(id)));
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
        if (ev.response?.status === "cancelled") {
          for (const item of ev.response.output || []) {
            if (item.role !== "assistant") continue;
            item.content?.forEach((_, content_index) => {
              workspace.transcript.discard("patient", transcriptId({ item_id: item.id, content_index }), { interrupted: true });
            });
          }
        }
        // A cancelled reply must not delete the note of the reply that replaces it.
        if (liveDirective && ev.response?.status !== "cancelled") { send({ type: "conversation.item.delete", item_id: liveDirective }); liveDirective = null; }
        break;
      case "error":
        if (!/cancel|not.?active|no active/i.test(ev.error?.message || "")) status(`Error: ${ev.error?.message || "unknown"}`, true);
        break;
    }
  };
  const offer = await pc.createOffer();
  await pc.setLocalDescription(offer);
  const r = await fetch(REALTIME_CALLS, {
    method: "POST", body: offer.sdp,
    headers: { Authorization: `Bearer ${sess.secret.value}`, "Content-Type": "application/sdp" },
  });
  if (state.pc !== pc) return;
  if (!r.ok) { stopAll(); status(`WebRTC setup failed (${r.status}). Try again or use text.`, true); return; }
  await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
  pc.addEventListener("connectionstatechange", () => {
    if (state.pc !== pc) return;
    if (["failed", "disconnected"].includes(pc.connectionState)) {
      status("Voice connection interrupted. You can end the session or continue by text.", true);
    } else if (pc.connectionState === "connected") {
      status(ptt ? "Connected. Hold Space to talk." : "Connected. Speak when ready.");
    }
  });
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
        if (patientTalking) {
          workspace.transcript.discard("patient", patientUtterance, { interrupted: true });
          state.voice.interruptions++;
        }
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
          const gate = q ? await gateFor(q, false) : null;
          const plan = gate?.plan || (await planFor(q));
          target = plan?.gap_ms ?? sampleGap();
          const extra = Math.max(0, target - (performance.now() - releasedAt) - modelMs);
          if (extra > 0) setTimeout(() => respond(plan, gate), extra);
          else respond(plan, gate);
        });
      }, 200);
    };
    const typing = (e) => {
      const control = e.target.closest?.("input, textarea, select, button, summary, a[href], [contenteditable], dialog");
      return control && control.id !== "ptt";
    };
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
    if (!o) return;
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
    if (state.stop || !p) break;
    applyTextAvatarTurn(p);
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    recordFlowNode(heard, p.trust_delta || 0, p.why || [], p.fact_ids || [], p.exit_action);
    if (p.exit_action === "warn") showToast(p.exit_line);
    if (p.exit_action === "walkout") state.walkedOut = true;
    status("Patient speaking…");
    await browserSpeak(p.speech, patient, () => latency(Math.round(performance.now() - ended), "voice→voice (browser)"), "patients");
    if (!state.stop && (state.walkedOut || (CLOSING_RE.test(heard) && state.snapshots.length >= 2))) stopAll(true);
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
    if (state.stop) break;
    say("doctor", d.speech, `${doctor} · ${d.ms} ms`);
    await speak(d.speech, "doctors", doctor);
    if (state.stop) break;
    setAvatarPhase("thinking");
    status("Patient thinking…");
    const t0 = performance.now();
    const p = await patientTurn({ patient, doctor, history: state.history, state: state.trustState });
    if (state.stop || !p) break;
    latency(Math.round(performance.now() - t0), "text turn");
    applyTextAvatarTurn(p);
    say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
    markFacts(p.fact_ids);
    recordFlowNode(d.speech, p.trust_delta || 0, p.why || [], p.fact_ids || [], p.exit_action);
    if (p.exit_action === "warn") showToast(p.exit_line);
    if (p.exit_action === "walkout") state.walkedOut = true;
    await speak(p.speech, "patients", patient);
    if (CLOSING_RE.test(d.speech) || state.walkedOut) break;
  }
  if (!state.stop) stopAll(true);
}

// ---------- text fallback ----------
// Text mode + auto demo go through the patient engine loop (gate -> LLM -> validator -> said ledger,
// vip/engine_api.py); the engine's state is kept here and echoed back each turn.
async function patientTurn(body) {
  const history = state.history;
  const j = await (await api("/api/engine/patient_turn", { ...body, visit: $("visit")?.value || "fresh", state: state.gateText || {} })).json();
  if (history !== state.history) return null;
  if (j.state) state.gateText = j.state;
  return j;
}

async function sendText(e) {
  e.preventDefault();
  if (state.mode === "auto") return;
  if (state.walkedOut) { status("Rewind to an earlier turn or start a new consultation.", true); return; }
  const q = $("textin").value.trim();
  if (!q) return;
  $("textin").value = "";
  const { patient } = sel();
  if (!state.history.length) {
    const o = await patientTurn({ patient, history: [], state: state.trustState });
    if (!o) return;
    if (o.avatar) { state.avatar?.applyServerSpec(o.avatar); renderAvatarHud(o.avatar); }
    say("doctor", "(enters)"); say("patient", o.speech, patient);
  }
  say("doctor", q, "typed");
  setAvatarPhase("thinking");
  const t0 = performance.now();
  const p = await patientTurn({ patient, history: state.history, state: state.trustState });
  if (!p) return;
  latency(Math.round(performance.now() - t0), "text turn");
  applyTextAvatarTurn(p);
  recordFlowNode(q, p.trust_delta || 0, p.why || [], p.fact_ids || [], p.exit_action);
  say("patient", p.speech, `${patient} · ${p.fact_ids.join(", ") || "no facts"}`);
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
  if (CLOSING_RE.test(q) || state.walkedOut) stopAll(true);
}

function stopAll(showDebrief = false) {
  state.stop = true;
  state.liveSnap = null;
  state.liveRewind = null;
  clearTimeout(state.liveTimer); state.liveTimer = null;
  clearTimeout(state.silenceTimer); state.silenceTimer = null;
  clearTimeout(state.walkoutTimer); state.walkoutTimer = null;
  if (state.pttOff) { state.pttOff(); state.pttOff = null; }
  if (state.cleanup) { state.cleanup(); state.cleanup = null; }
  if (state.meter) { clearInterval(state.meter.timer); state.meter.ctx.close(); state.meter = null; }
  if (state.rec) { state.rec.abort(); state.rec = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  setAvatarPhase("idle");
  busy(false);
  status(state.walkedOut ? "Consultation ended — patient walked out." : "Consultation finished.");
  const savedVisit = saveVisit();
  autosave(true);
  const hasTurns = state.history.filter((h) => h.role === "doctor" && h.text !== "(enters)").length >= 1;
  if (hasTurns) {
    simulatePostVisit(false);
    if (showDebrief) openDebriefModal(state.walkedOut);
  }
  return savedVisit;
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
    state.sessionId = `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}-${z(d.getHours())}${z(d.getMinutes())}${z(d.getSeconds())}-${mode}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return {
    session_id: state.sessionId, mode, ...(state.sessionSelection || sel()),
    history: state.history, latencies: state.latencies, facts: [...state.facts],
    leaks: state.leaks, tokens: state.tok, plans: state.plans,
    avatar_final: state.avatar?.getSnapshot()?.state || null,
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
  const record = logPayload();
  const r = await (await api("/api/log", record)).json();
  const url = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }));
  const download = Object.assign(document.createElement("a"), { href: url, download: r.saved });
  download.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  status(`Session log saved and downloaded as ${r.saved}.`);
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

function reportError(error) {
  const message = error.message || String(error);
  if (error.name === "NotAllowedError" || /recognition: (?:not-allowed|service-not-allowed)/i.test(message)) {
    status("Microphone access was denied. Allow access in Chrome or continue by text.", true);
  } else if (error.name === "NotFoundError") {
    status("No microphone was found. Connect a microphone or continue by text.", true);
  } else {
    status(message, true);
  }
}

async function selectAvatarAppearance() {
  const select = $("avatar-model");
  const model = select.value;
  select.disabled = true;
  try {
    const identity = state.avatar.getSnapshot().identity;
    await state.avatar.setAvatarModel(model === "case" ? await pickModel3D(identity) : model);
    // The SDK pins explicit Studio choices. Release that pin for normal persona-driven selection.
    if (model === "case") state.avatar.explicitModel3D = null;
  } finally {
    select.disabled = state.mode !== "idle";
  }
}

async function init() {
  let cfg;
  try { cfg = await (await api("/api/config")).json(); }
  catch (err) { backendPrompt(err); return; }
  state.cfg = cfg;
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
  const restoredSettings = workspace.restoreSettings();
  const qp = new URLSearchParams(location.search);
  const demo = qp.get("demo");
  const ogDemo = qp.get("og") === "1" || ["og", "demo_og", "1"].includes(demo);
  const incomingPatient = qp.get("patient") || (ogDemo ? "demo_og" : null);
  if (cfg.patients.some((p) => p.id === incomingPatient)) $("patient").value = incomingPatient;
  const autoStart = qp.get("autostart") === "1";
  if (!restoredSettings && (autoStart || demo === "auto")) workspace.selectMode("auto");
  if (qp.has("visit") && ["fresh", "remembered", "good", "bad", "results"].includes(qp.get("visit"))) {
    $("visit").value = qp.get("visit");
  }

  const renderFacts = () => {
    const caseId = caseOf($("patient").value);
    workspace.patientCase(caseId, caseView($("patient").value));
    factNodes.clear(); $("facts").replaceChildren();
    for (const fact of caseView($("patient").value).facts) {
      const item = document.createElement("li");
      item.dataset.id = fact.id;
      const topic = document.createElement("span");
      topic.textContent = fact.topic.charAt(0).toUpperCase() + fact.topic.slice(1);
      const tier = document.createElement("small");
      tier.className = "disclosure-meta";
      tier.textContent = `Tier ${fact.tier}`;
      tier.title = fact.id;
      const warning = document.createElement("small");
      warning.className = "disclosure-state";
      warning.textContent = "Potential leak";
      warning.hidden = true;
      item.append(topic, tier, warning);
      factNodes.set(fact.id, item);
      $("facts").append(item);
    }
    updateDisclosureCount();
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
  if ($("avatar-model").value !== "case") await selectAvatarAppearance();
  setAvatarPhase("idle");


  if (incomingPatient === initialEntry?.id) {
    status(`Loaded ${initialEntry?.avatar?.identity?.name || initialEntry?.label} from Teacher Studio.`);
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
    syncPersonaAndVisitPreview().catch(reportError);
    if (state.mode === "idle") status(`Switched persona to ${$("patient").selectedOptions[0]?.text}.`);
  };
  $("visit").onchange = () => { if (state.mode === "idle") resetSession(); syncPersonaAndVisitPreview().catch(reportError); };
  $("avatar-model").onchange = () => selectAvatarAppearance().catch(reportError);

  const guard = (fn) => () => fn().catch((err) => {
    stopAll();
    reportError(err);
  });
  $("live").onclick = guard(startLive);
  $("auto").onclick = guard(runAuto);
  $("stop").onclick = () => stopAll(true);
  $("save").onclick = () => save().catch(reportError);
  if ($("btn-post-visit")) $("btn-post-visit").onclick = () => simulatePostVisit(false);
  if ($("btn-finish-debrief")) $("btn-finish-debrief").onclick = () => {
    stopAll(true);
  };
  if ($("dx-form")) $("dx-form").onsubmit = (e) => { e.preventDefault(); renderDebriefResults($("dx-input").value.trim()); };
  if ($("dx-skip")) $("dx-skip").onclick = () => renderDebriefResults("");
  $("db-close").onclick = () => $("debrief-modal").close();
  if ($("db-export-sbar")) $("db-export-sbar").onclick = () => generateClinicalNote("sbar", true);
  $("db-save").onclick = () => save().catch(reportError);
  $("db-restart").onclick = () => {
    $("debrief-modal").close();
    resetSession();
    syncPersonaAndVisitPreview().catch(reportError);
    status("");
  };
  for (const format of ["sbar", "soap"]) {
    $("note-fmt-" + format).onclick = () => generateClinicalNote(format);
  }
  if ($("btn-gen-note")) $("btn-gen-note").onclick = () => generateClinicalNote(noteFormat, false);
  if ($("btn-copy-note")) $("btn-copy-note").onclick = async () => {
    if (!lastGeneratedNote) return;
    try { await navigator.clipboard.writeText(lastGeneratedNote.markdown); showToast("Copied clinical note to clipboard ✓"); }
    catch { showToast("Copy failed — use Download .md"); }
  };
  if ($("btn-dl-note")) $("btn-dl-note").onclick = downloadClinicalNote;
  $("btn-fhir").onclick = () => downloadFhir().catch(reportError);
  $("textform").onsubmit = (e) => {
    e.preventDefault();
    if (!$("textin").value.trim() || $("textform").querySelector("button").disabled) return;
    workspace.textStarted();
    workspace.textPending(true);
    sendText(e).catch(reportError).finally(() => workspace.textPending(false));
  };
  workspace.onRestart(() => stopAll());
  workspace.ready(cfg);
  if (incomingPatient !== initialEntry?.id) status("");
  if (autoStart && !restoredSettings) $("auto").click();
}
init().catch(reportError);
