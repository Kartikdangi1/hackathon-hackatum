// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback.
const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const state = { history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, rec: null, stop: false, cfg: null,
  tok: { in: 0, cached: 0, out: 0 }, liveTimer: null };
// Cost guard: a live OpenAI voice session ends itself after this long (a forgotten open mic in a
// noisy room keeps triggering paid replies).
const LIVE_MAX_MS = 10 * 60 * 1000;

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

function status(s) { $("status").textContent = s; }

// Everything about the previous consultation goes: connection, transcript, log, facts, mood, latency, tokens.
function resetConsultation() {
  stopAll();
  state.critical = []; state.history = []; state.latencies = []; state.facts = new Set(); state.tok = { in: 0, cached: 0, out: 0 };
  $("transcript").textContent = ""; $("lat").textContent = "–"; $("tok").textContent = "–";
  $("mood").textContent = "calm"; $("rapport").textContent = "0";
  if (/^Patient left/.test($("banner").textContent)) $("banner").hidden = true;
  $("remote").muted = false;
  markFacts([]);
  status("New consultation. Press Start live voice.");
}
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
  resetConsultation();   // a new live session never inherits the last one's history, facts or mood
  busy(true, "live");
  status("Requesting session…");
  const { patient } = sel();
  const sess = await (await api("/api/realtime/session", {
    patient, vad: $("vad").value || null, silence_ms: +$("silence").value || null,
  })).json();
  if (sess.secret.fake) { status("Offline mode: live voice needs OPENAI_API_KEY. Use the text box."); busy(false); return; }
  const pc = new RTCPeerConnection();
  state.pc = pc;
  pc.ontrack = (e) => { $("remote").srcObject = e.streams[0]; };
  const mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  const dc = pc.createDataChannel("oai-events");
  let speechStopped = 0, waiting = false;
  const handled = new Set();
  let retriesThisTurn = 0;
  let leaveReason = "";
  // Server-decided exit: cut the model off first, play the PRE-GENERATED exit line (never model-generated), then hard stop.
  const exit = makeExitController({
    cancelModel: () => {
      try { dc.send(JSON.stringify({ type: "response.cancel" })); dc.send(JSON.stringify({ type: "output_audio_buffer.clear" })); } catch (_) {}
      pc.getSenders().forEach((snd) => snd.track && snd.track.stop());
    },
    muteRemote: () => { $("remote").muted = true; },
    showExitLine: () => say("patient", sess.exit_line, patient),          // the patient's last bubble
    playClip: () => new Promise((res) => {
      if (!sess.exit_audio) return browserSpeak(sess.exit_line, patient).then(res, res);
      const a = new Audio(sess.exit_audio);
      a.onended = res; a.onerror = res;
      a.play().catch(() => browserSpeak(sess.exit_line, patient).then(res, res));
    }),
    hardStop: () => {
      pc.getSenders().forEach((snd) => snd.track && snd.track.stop());
      try { dc.close(); } catch (_) {}
      stopAll();
      const note = `Patient left the consultation. ${leaveReason} Press Restart consultation for a new one.`;
      $("banner").textContent = note; $("banner").hidden = false;           // a system banner, not a patient bubble
      status(note);
      $("restart").focus();
    },
  });
  // Realtime function call -> our memory endpoint -> function_call_output + response.create (OpenAI Realtime docs: function calling).
  // Every final doctor transcript goes to the server. It alone decides mood and the walk-out; mood changes reach the
  // live session at once. On a walk-out: cancel the model's reply, speak the scripted exit line once, then hard stop.
  function heardByServer(text) {
    if (!text.trim() || exit.started) return;
    api("/api/patient/heard", { session_id: sess.session_id, text }).then((r) => r.json()).then((r) => {
      if (exit.started) return;
      if (r.mood) { $("mood").textContent = r.mood; $("rapport").textContent = r.rapport; }
      if (r.instructions) dc.send(JSON.stringify({ type: "session.update", session: { type: "realtime", instructions: r.instructions, audio: { output: { speed: r.speed } } } }));
      if (r.left) { leaveReason = r.reason; exit.trigger(); }
    }).catch(() => {});
  }
  async function askMemory(item) {
    let question = "";
    try { question = JSON.parse(item.arguments || "{}").question || ""; } catch (_) {}
    let out = { output: JSON.stringify({ unknown: true, guidance: "The lookup failed. Say only: 'Sorry, give me a second.' Do not describe any symptom, location or body part. Do not ask the doctor anything." }) };
    try { out = await (await api("/api/patient/memory", { session_id: sess.session_id, question })).json(); }
    catch (err) {
      status("Lost the consultation on the server (was it restarted?). Press Restart consultation, then Start live voice.");
      $("banner").textContent = "The server lost this consultation (restart?). Press Restart consultation."; $("banner").hidden = false;
    }
    dc.send(JSON.stringify({ type: "conversation.item.create", item: { type: "function_call_output", call_id: item.call_id, output: out.output } }));
    if (out.instructions) dc.send(JSON.stringify({ type: "session.update", session: { type: "realtime", instructions: out.instructions, audio: { output: { speed: out.speed } } } }));
    dc.send(JSON.stringify({ type: "response.create" }));
    if (out.facts) markFacts(out.facts);
    if (out.mood) { $("mood").textContent = out.mood; $("rapport").textContent = out.rapport; }
    if (out.left) { leaveReason = out.reason; exit.trigger(); }          // same single exit path as the transcript hook
    latency(Math.round(performance.now() - speechStopped), "to tool result");
  }
  dc.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    if (exit.started) return;          // once the exit starts, nothing else the model does is processed or heard
    switch (ev.type) {
      case "input_audio_buffer.speech_started": status("Listening…"); break;
      case "input_audio_buffer.speech_stopped": speechStopped = performance.now(); waiting = true; status("Patient thinking…"); break;
      case "output_audio_buffer.started": // first patient audio actually playing (WebRTC)
      case "response.output_audio.delta":
      case "response.audio.delta":
        if (waiting) { waiting = false; latency(Math.round(performance.now() - speechStopped), "voice→voice"); status("Patient speaking…"); }
        break;
      case "conversation.item.input_audio_transcription.completed":
        say("doctor", ev.transcript || "…", "you");
        heardByServer(ev.transcript || "");     // the server mood machine sees every doctor line, tool call or not
        break;
      case "response.output_audio_transcript.done":
      case "response.audio_transcript.done":
        say("patient", ev.transcript || "…", patient);
        // the server spends the opening line after the first utterance and flags verbatim repeats
        api("/api/patient/said", { session_id: sess.session_id, text: ev.transcript || "" }).then((r) => r.json()).then((r) => {
          if (r.repeat) status("The patient repeated himself (flagged).");
          if (r.critical) { state.critical = (state.critical || []).concat([{ phrase: r.critical, text: ev.transcript || "" }]); status(`CRITICAL: assistant-style phrase "${r.critical}" (logged).`); }
          if (r.instructions) dc.send(JSON.stringify({ type: "session.update", session: { type: "realtime", instructions: r.instructions } }));
        }).catch(() => {});
        break;
      case "response.done": {
        // dead-air guard: a failed (e.g. rate-limited) or empty response is asked for again, at most twice per turn
        const r = ev.response || {};
        const empty = r.status === "completed" && !(r.output || []).some((o) => o.type === "function_call" || (o.content || []).some((c) => c.transcript || c.text));
        if ((r.status === "failed" || empty) && retriesThisTurn < 2 && !exit.started) {
          retriesThisTurn++;
          status(r.status === "failed" ? "Rate limited, asking again…" : "No reply, asking again…");
          setTimeout(() => dc.send(JSON.stringify({ type: "response.create" })), 1500 * retriesThisTurn);
          break;
        }
        if (r.status === "completed") retriesThisTurn = 0;
        if (ev.response?.usage) tokens(ev.response.usage);
        // a cancelled response (barge-in) must not run its tool call again; each call_id runs once
        if (ev.response?.status === "completed")
          for (const item of ev.response?.output || [])
            if (item.type === "function_call" && !handled.has(item.call_id)) {
              handled.add(item.call_id);
              if (item.name === "ask_patient_memory" && !exit.started) askMemory(item);
            }
        break;
      }
      case "error": if (!/cancel/i.test(ev.error?.message || "")) status(`Error: ${ev.error?.message || "unknown"}`); break;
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
  status("Connected. Greet your patient.");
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
  if (state.rec) { state.rec.abort(); state.rec = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  busy(false);
  status("Stopped.");
}

async function save() {
  const r = await (await api("/api/log", { mode: state.mode === "idle" ? "session" : state.mode, ...sel(), history: state.history, latencies: state.latencies, facts: [...state.facts], critical: state.critical || [] })).json();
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
  $("restart").onclick = resetConsultation;
  $("patient").onchange = resetConsultation;   // switching patient starts everything fresh
  $("save").onclick = guard(save);
  $("textform").onsubmit = (e) => sendText(e).catch((err) => status(err.message));
}
init();
