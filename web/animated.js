// Animated photoreal patient: video-call stage (idle loop + frames streamed from the server) driven by the audio clock.
//
// The server (vip/animated_api.py) sends, per phrase, the exact WAV the student hears and JPEG frames rendered from that
// same audio. Here the audio is played through WebAudio and the frame shown is chosen from the audio clock
// (frame = floor((audioTime - phraseStart) * 25)), so video can only lag, never drift: a frame that has not arrived
// yet is replaced by the last one that has, and a phrase only starts once enough frames are buffered for the render
// rate we measured (so a slow machine pays a visible start delay instead of a frozen mouth).
//
// Nothing here writes patient text: replies, facts, trust and mood come from the persona engine over the socket.

const FPS = 25;
const $ = (id) => document.getElementById(id);

export function createAnimatedStage({ api, hooks }) {
  const stage = $("anim-stage"), canvas = $("anim-canvas"), idle = $("anim-idle"), still = $("anim-still");
  const g = canvas.getContext("2d");
  let ws = null, ctx = null, patient = null, active = false, status = null, idleUrls = {}, curIdle = "";
  let turnId = 0, turn = null, phase = "idle", renderRate = 22, lastFrameAt = 0, rafId = 0;
  let rec = null, micOn = false, voiceBarge = false, micHold = false, lastSpeechEnd = 0, interimEl = $("anim-interim");
  const stats = { stalls: 0, frames: 0, held: 0 };

  const setPhase = (p) => {
    phase = p;
    stage.dataset.phase = p;
    const label = { idle: "Ready", listening: "Listening…", thinking: "Thinking…", speaking: "Speaking", connecting: "Connecting…", loading: "Loading models…" }[p] || p;
    $("anim-state").textContent = label;
    hooks.phase?.(p);
  };

  // ---------- idle loop ----------
  function showIdle(name) {
    const url = idleUrls[name] || idleUrls.neutral;
    if (!url) return;
    if (curIdle === url) { idle.play?.().catch(() => {}); return; }
    curIdle = url;
    idle.src = url;
    idle.play?.().catch(() => {});
    idle.style.opacity = 1;
  }

  // ---------- socket ----------
  function connect() {
    return new Promise((resolve, reject) => {
      const base = (window.VIP_API || location.origin).replace(/^http/, "ws");
      ws = new WebSocket(base + "/ws/animated");
      ws.binaryType = "arraybuffer";
      ws.onopen = () => { ws.send(JSON.stringify({ type: "hello", patient })); resolve(); };
      ws.onerror = () => reject(new Error("animated socket failed"));
      ws.onclose = () => { if (active) hooks.status?.("Animated patient connection closed."); };
      ws.onmessage = (e) => (typeof e.data === "string" ? onJson(JSON.parse(e.data)) : onBinary(e.data));
    });
  }

  function onJson(m) {
    if (m.type === "status") {
      status = m;
      idleUrls = m.patients?.[patient]?.idle || {};
      if (m.state === "loading") setPhase("loading");
      if (Object.keys(idleUrls).length && phase !== "speaking") showIdle(m.patients?.[patient]?.idle?.[turn?.plan?.idle] ? turn.plan.idle : "neutral");
      if (m.state === "ready" && phase === "loading") setPhase(micOn ? "listening" : "idle");
      if (m.state === "error") hooks.status?.(`Animation unavailable (${m.error}); audio only.`);
    } else if (!turn || m.id !== turnId) {
      return;                                                               // late event of a cancelled turn
    } else if (m.type === "turn") {
      turn.ev = m; turn.plan = m.plan; turn.tTurn = performance.now();
      hooks.onTurn?.(m);
      showIdle(m.plan?.idle);
    } else if (m.type === "phrase") {
      turn.phrases[m.idx] = { ...m, frames: [], buf: null, received: 0, startAt: null, bitmapsPending: 0 };
      turn.video = m.video;
    } else if (m.type === "done") {
      turn.done = true; turn.metrics = m.metrics;
    } else if (m.type === "fallback" || m.type === "error") {
      hooks.status?.(m.type === "error" ? `Animated patient error: ${m.message}` : `Face animation failed (${m.reason}); continuing with audio only.`);
      if (turn) turn.video = false;
      if (m.type === "error" && turn && !turn.phrases.length) { turn.done = true; setPhase(micOn ? "listening" : "idle"); }
    }
  }

  function onBinary(buf) {
    const v = new DataView(buf), kind = String.fromCharCode(v.getUint8(0)), tid = v.getUint16(1);
    if (!turn || (tid !== (turnId & 0xffff))) return;                      // late data of a cancelled turn
    const k = v.getUint16(3);
    const ph = turn.phrases[k];
    if (!ph) return;
    if (kind === "A") {
      ctx.decodeAudioData(buf.slice(5)).then((b) => { ph.buf = b; });
    } else {
      const i = v.getUint16(5);
      ph.received++;
      const now = performance.now();
      ph.tFirst = ph.tFirst || now; ph.tLast = now;
      if (ph.received === ph.n_frames && now - ph.tFirst > 800) {           // whole-phrase rate (frames arrive in bursts of 3)
        renderRate = 0.5 * renderRate + 0.5 * Math.min(40, (ph.n_frames - 1) / ((now - ph.tFirst) / 1000));
      }
      createImageBitmap(new Blob([buf.slice(7)], { type: "image/jpeg" })).then((bm) => { ph.frames[i] = bm; ph.ready = (ph.ready || 0) + 1; });
    }
  }

  // ---------- playback scheduler (audio clock is the master) ----------
  function ready(ph) {
    if (!ph.buf) return false;
    if (!turn.video) return true;                                           // audio-only fallback
    const need = Math.max(3, Math.min(ph.n_frames, Math.ceil(ph.n_frames - ph.dur * renderRate * 0.9)));
    return (ph.ready || 0) >= need;
  }

  function loop() {
    rafId = requestAnimationFrame(loop);
    if (!turn || !ctx) return;
    const now = ctx.currentTime;
    // start the next phrase when the previous one ends (or the first when ready)
    for (let k = 0; k < turn.phrases.length; k++) {
      const ph = turn.phrases[k];
      if (!ph || ph.startAt != null) continue;
      const prev = turn.phrases[k - 1];
      if (k > 0 && (!prev || prev.startAt == null)) break;
      if (!ready(ph)) break;
      const prevEnd = prev ? prev.startAt + prev.dur : 0;
      ph.startAt = Math.max(now + 0.04, prevEnd);
      const src = ctx.createBufferSource();
      src.buffer = ph.buf; src.connect(ctx.destination); src.start(ph.startAt);
      ph.src = src;
      if (k === 0) {
        turn.tAudible = performance.now() + (ph.startAt - now) * 1000;
        hooks.onSpeechStart?.(turn);
        setPhase("speaking");
        canvas.style.opacity = 1;
      } else if (prev && ph.startAt > prevEnd + 0.12) { stats.stalls++; turn.stalls = (turn.stalls || 0) + 1; }
      break;
    }
    // draw the frame for the audio time
    const cur = [...turn.phrases].reverse().find((p) => p && p.startAt != null && now >= p.startAt - 0.001 && now < p.startAt + p.dur + 0.02);
    if (cur && turn.video) {
      const want = Math.min(cur.n_frames - 1, Math.floor((now - cur.startAt) * FPS));
      let i = want;
      while (i > 0 && !cur.frames[i]) i--;
      if (cur.frames[i]) {
        g.drawImage(cur.frames[i], 0, 0, canvas.width, canvas.height);
        stats.frames++; if (i < want) { stats.held++; turn.held = (turn.held || 0) + 1; }
        if (!turn.tFrame) { turn.tFrame = performance.now(); }
      }
    }
    // the turn is over when the last phrase has finished
    const last = turn.phrases[turn.phrases.length - 1];
    if (turn.done && last && last.startAt != null && now > last.startAt + last.dur + 0.05 && phase === "speaking") { finishTurn(); return; }
    if (turn.done && !turn.phrases.length && phase !== "speaking") turn = null;
  }

  function finishTurn() {
    const t = turn;
    canvas.style.opacity = 0;                                               // reveal the idle loop (CSS fades it)
    hooks.onTurnEnd?.(t);
    turn = null;
    if (t?.ev?.left) { hooks.onLeft?.(t.ev.mood); return; }
    setPhase(micOn ? "listening" : "idle");
    resumeMic(500);
  }

  // ---------- say / interrupt ----------
  function say(history, state, extra = {}) {
    if (!ws || ws.readyState !== 1) { hooks.status?.("Animated patient is not connected."); return; }
    stopAudio();
    turnId++;
    turn = { id: turnId, phrases: [], video: true, done: false, tSent: performance.now(), speechEnd: lastSpeechEnd || performance.now() };
    lastFrameAt = 0;
    setPhase("thinking");
    pauseMic();
    ws.send(JSON.stringify({ type: "say", patient, case: hooks.caseOf(patient), history, state, ...extra }));
  }

  function stopAudio() {
    if (!turn) return;
    for (const p of turn.phrases) { try { p?.src?.stop(); } catch {} p?.frames?.forEach?.((b) => b?.close?.()); }
  }

  function interrupt() {
    if (!turn && phase !== "speaking" && phase !== "thinking") return;
    stopAudio();
    ws?.readyState === 1 && ws.send(JSON.stringify({ type: "cancel" }));
    const t = turn; turn = null;
    canvas.style.opacity = 0;
    hooks.onInterrupted?.(t);
    setPhase(micOn ? "listening" : "idle");
    resumeMic(0);
  }

  // ---------- microphone: browser speech recognition ----------
  function startMic() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { hooks.status?.("Voice needs Chrome or Edge (Web Speech API). Type below instead."); return false; }
    micOn = true;
    rec = new SR();
    rec.lang = "en-US"; rec.interimResults = true; rec.continuous = true;
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i], t = r[0].transcript.trim();
        if (r.isFinal) { if (t) { lastSpeechEnd = performance.now(); interimEl.textContent = ""; hooks.onHeard?.(t); } }
        else interim += " " + t;
      }
      interim = interim.trim();
      interimEl.textContent = interim ? `🎙 ${interim}` : "";
      if (interim && voiceBarge && (phase === "speaking" || phase === "thinking")) interrupt();   // headphones mode
    };
    rec.onerror = (e) => { if (e.error === "not-allowed") { hooks.status?.("Microphone blocked: allow it in the address bar, or type below."); micOn = false; } };
    rec.onend = () => { if (micOn && active && !micHold) try { rec.start(); } catch {} };
    try { rec.start(); } catch {}
    return true;
  }
  // While the patient speaks the mic is paused, otherwise the speakers would be transcribed as the doctor.
  function pauseMic() { if (!rec || voiceBarge) return; micHold = true; try { rec.abort(); } catch {} interimEl.textContent = ""; }
  function resumeMic(delay) {
    if (!rec || voiceBarge) return;
    setTimeout(() => { micHold = false; if (micOn && active && !turn) try { rec.start(); } catch {} }, delay);
  }
  function stopMic() { micOn = false; try { rec?.abort(); } catch {} rec = null; interimEl.textContent = ""; }

  // ---------- lifecycle ----------
  async function start(patientId, { mic = true, headphones = false } = {}) {
    patient = patientId; active = true; voiceBarge = headphones;
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    await ctx.resume();
    window.VIP_PAUSE_3D = true;                                              // the 3D avatar shares the GPU with the renderer
    $("anim-panel").hidden = false;
    document.body.classList.add("anim-on");
    still.src = status?.patients?.[patient]?.portrait || `/assets/personas/patient_001/portrait.png`;
    setPhase("connecting");
    await connect();
    cancelAnimationFrame(rafId); loop();
    setPhase("loading");
    if (mic) startMic() && setPhase("listening");
  }

  function reset() { ws?.readyState === 1 && ws.send(JSON.stringify({ type: "reset" })); }

  function stop() {
    active = false;
    stopMic(); stopAudio();
    cancelAnimationFrame(rafId);
    try { ws?.close(); } catch {}
    ws = null; turn = null;
    window.VIP_PAUSE_3D = false;
    $("anim-panel").hidden = true;
    document.body.classList.remove("anim-on");
    canvas.style.opacity = 0;
    idle.pause?.();
    setPhase("idle");
  }

  return { start, stop, say, interrupt, reset, stats, isActive: () => active, setMicMode: (h) => { voiceBarge = h; },
           get phase() { return phase; }, get renderRate() { return renderRate; } };
}
