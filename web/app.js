// VIP v0 client: live voice over WebRTC (realtime model), auto demo (AI doctor <-> AI patient), text fallback.
const $ = (id) => document.getElementById(id);
const REALTIME_CALLS = "https://api.openai.com/v1/realtime/calls"; // GA WebRTC endpoint
const state = { history: [], latencies: [], facts: new Set(), mode: "idle", pc: null, stop: false, cfg: null };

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
function busy(on, mode) {
  state.mode = on ? mode : "idle";
  $("live").disabled = $("auto").disabled = on;
  $("stop").disabled = !on;
}
const sel = () => ({ patient: $("patient").value, doctor: $("doctor").value });

async function speak(text, kind, persona) {
  const r = await api("/api/tts", { text, kind, persona });
  const blob = await r.blob();
  if (!blob.size) return; // offline mode
  const audio = new Audio(URL.createObjectURL(blob));
  await new Promise((res) => { audio.onended = res; audio.onerror = res; audio.play().catch(res); });
}

// ---------- live voice: browser <-> realtime model over WebRTC ----------
async function startLive() {
  busy(true, "live");
  status("Requesting session…");
  const { patient } = sel();
  const sess = await (await api("/api/realtime/session", {
    patient, vad: $("vad").value, silence_ms: +$("silence").value,
  })).json();
  if (sess.secret.fake) { status("Offline mode: live voice needs OPENAI_API_KEY. Use the text box."); busy(false); return; }
  const pc = new RTCPeerConnection();
  state.pc = pc;
  pc.ontrack = (e) => { $("remote").srcObject = e.streams[0]; };
  const mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  const dc = pc.createDataChannel("oai-events");
  let speechStopped = 0, waiting = false;
  dc.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    switch (ev.type) {
      case "input_audio_buffer.speech_started": status("Listening…"); break;
      case "input_audio_buffer.speech_stopped": speechStopped = performance.now(); waiting = true; status("Patient thinking…"); break;
      case "output_audio_buffer.started": // first patient audio actually playing (WebRTC)
      case "response.output_audio.delta":
      case "response.audio.delta":
        if (waiting) { waiting = false; latency(Math.round(performance.now() - speechStopped), "voice→voice"); status("Patient speaking…"); }
        break;
      case "conversation.item.input_audio_transcription.completed": say("doctor", ev.transcript || "…", "you"); break;
      case "response.output_audio_transcript.done":
      case "response.audio_transcript.done":
        say("patient", ev.transcript || "…", patient);
        api("/api/tag_facts", { text: ev.transcript || "" }).then((r) => r.json()).then((r) => markFacts(r.fact_ids)).catch(() => {});
        break;
      case "error": status(`Error: ${ev.error?.message || "unknown"}`); break;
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
  if (state.pc) { state.pc.getSenders().forEach((s) => s.track && s.track.stop()); state.pc.close(); state.pc = null; }
  busy(false);
  status("Stopped.");
}

async function save() {
  const r = await (await api("/api/log", { mode: state.mode === "idle" ? "session" : state.mode, ...sel(), history: state.history, latencies: state.latencies, facts: [...state.facts] })).json();
  status(`Saved logs/${r.saved}`);
}

async function init() {
  const cfg = await (await api("/api/config")).json();
  state.cfg = cfg;
  $("banner").hidden = !cfg.fake;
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
