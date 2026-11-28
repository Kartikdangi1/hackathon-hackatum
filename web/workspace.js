import Split from "./vendor/split/split.es.js";

const $ = (id) => document.getElementById(id);
const iconSource = "/static/vendor/lucide/sprite.svg#";
const timestamp = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });
const phaseText = {
  idle: "Ready",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Patient speaking",
  interrupted: "Interrupted",
};
const splitDefaults = { balanced: 56, patient: 68, transcript: 40 };

function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", iconSource + name);
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function setupPanels() {
  const shell = $("workspace");
  const pair = $("workspace-pair");
  const railMedia = matchMedia("(max-width: 860px)");
  const railOpen = { setup: true, observations: true };
  const buttons = [...document.querySelectorAll("[data-layout]")];
  const widths = { ...splitDefaults };
  const paneMin = [298, 289];
  const gutterSize = 14;
  let split, handle;
  let layout = "balanced";

  function setRail(name, open) {
    railOpen[name] = open;
    shell.classList.toggle(`hide-${name}`, !open);
    $(`${name}-toggle`).setAttribute("aria-expanded", String(open));
    $(name).inert = !open;
  }
  function responsiveRails() {
    for (const name of Object.keys(railOpen)) setRail(name, !railMedia.matches);
  }
  responsiveRails();
  railMedia.addEventListener("change", responsiveRails);
  for (const name of Object.keys(railOpen)) {
    $(`${name}-toggle`).addEventListener("click", () => {
      const open = !railOpen[name];
      if (railMedia.matches && open) setRail(name === "setup" ? "observations" : "setup", false);
      setRail(name, open);
    });
  }
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !railMedia.matches || document.querySelector("dialog[open]")) return;
    for (const name of Object.keys(railOpen)) {
      if (!railOpen[name]) continue;
      setRail(name, false);
      $(`${name}-toggle`).focus();
    }
  });

  function limits() {
    const [left, right] = paneMin.map((width) => (width + gutterSize / 2) * 100 / pair.clientWidth);
    return [Math.ceil(left), Math.floor(100 - right)];
  }
  function updateHandle([size]) {
    if (!handle) return;
    const [min, max] = limits();
    handle.setAttribute("aria-valuemin", min);
    handle.setAttribute("aria-valuemax", max);
    handle.setAttribute("aria-valuenow", Math.min(max, Math.max(min, Math.round(size))));
    handle.setAttribute("aria-valuetext", `Patient view ${Math.round(size)} percent`);
  }
  function gutter() {
    handle = document.createElement("div");
    handle.className = "gutter";
    handle.tabIndex = 0;
    handle.setAttribute("role", "separator");
    handle.setAttribute("aria-orientation", "vertical");
    handle.setAttribute("aria-label", "Resize patient and conversation");
    handle.setAttribute("aria-controls", "avatar-card");
    handle.append(icon("grip-vertical"));
    handle.addEventListener("keydown", (event) => {
      const [min, max] = limits();
      const [size] = split.getSizes();
      const step = { ArrowLeft: -3, ArrowRight: 3 }[event.key];
      if (step == null && !["Home", "End", "Enter"].includes(event.key)) return;
      event.preventDefault();
      const target = { Home: min, End: max, Enter: splitDefaults[layout] }[event.key] ?? size + step;
      const next = Math.max(min, Math.min(max, target));
      split.setSizes([next, 100 - next]);
      widths[layout] = next;
      updateHandle([next]);
    });
    return handle;
  }
  function reflow() {
    const stacked = layout === "stacked" || pair.clientWidth < 735;
    pair.classList.toggle("force-stacked", stacked);
    if (stacked && split) {
      split.destroy();
      split = handle = null;
    }
    if (!stacked && !split) {
      pair.classList.add("is-split");
      const [min, max] = limits();
      const size = Math.max(min, Math.min(max, widths[layout]));
      split = Split([$("avatar-card"), $("conversation")], {
        sizes: [size, 100 - size],
        minSize: paneMin,
        gutterSize,
        gutter,
        onDrag: updateHandle,
        onDragEnd: (sizes) => {
          widths[layout] = sizes[0];
          updateHandle(sizes);
        },
      });
    }
    pair.classList.toggle("is-split", Boolean(split));
    if (split) {
      const [size] = split.getSizes();
      const [min, max] = limits();
      const target = Math.max(min, Math.min(max, widths[layout]));
      if (size < min || size > max) split.setSizes([target, 100 - target]);
      updateHandle(split.getSizes());
    }
  }
  for (const button of buttons) {
    button.addEventListener("click", () => {
      layout = button.dataset.layout;
      for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
      pair.dataset.layout = layout;
      if (split) {
        split.destroy();
        split = handle = null;
      }
      reflow();
    });
  }
  const resize = new ResizeObserver(reflow);
  resize.observe(pair);
  reflow();
  return () => {
    if (railMedia.matches) setRail("setup", false);
    setRail("observations", true);
  };
}

function setupTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const scroller = document.querySelector(".inspector-body");
  const offsets = new Map();
  let current = tabs.find((tab) => tab.getAttribute("aria-selected") === "true");
  function select(selected) {
    if (selected === current) return;
    offsets.set(current, scroller.scrollTop);
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      $(tab.getAttribute("aria-controls")).hidden = !active;
    }
    current = selected;
    scroller.scrollTop = offsets.get(selected) || 0;
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => select(tab));
    tab.addEventListener("keydown", (event) => {
      const next = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      }[event.key];
      if (next == null) return;
      event.preventDefault();
      select(tabs[next]);
      tabs[next].focus();
    });
  });
  return (id) => select($(id));
}

function setupTranscript() {
  const container = $("transcript");
  const jump = $("jump-latest");
  const drafts = new Map();
  const finals = new Map();
  let count = 0;
  let follow = true;
  let viewWidth = container.clientWidth;
  let viewHeight = container.clientHeight;

  function nearBottom() {
    return container.scrollHeight - container.scrollTop - container.clientHeight <= 52;
  }
  function updateScroll() {
    if (follow) container.scrollTop = container.scrollHeight;
    jump.hidden = follow || nearBottom();
  }
  container.addEventListener("scroll", () => {
    if (viewWidth !== container.clientWidth || viewHeight !== container.clientHeight) return;
    follow = nearBottom();
    jump.hidden = follow;
  }, { passive: true });
  new ResizeObserver(() => {
    viewWidth = container.clientWidth;
    viewHeight = container.clientHeight;
    updateScroll();
  }).observe(container);
  jump.addEventListener("click", () => {
    follow = true;
    container.focus({ preventScroll: true });
    updateScroll();
  });

  function row(role, name, text, t, partial, rewind) {
    const el = document.createElement("article");
    el.className = `msg ${role}${partial ? " partial" : ""}`;
    if (partial) el.setAttribute("aria-hidden", "true");
    const marker = document.createElement("span");
    marker.className = "msg-marker";
    marker.setAttribute("aria-hidden", "true");
    marker.textContent = role === "doctor" ? "Dr" : name.slice(0, 1).toUpperCase();

    const content = document.createElement("div");
    const meta = document.createElement("div");
    meta.className = "msg-meta";
    const speaker = document.createElement("strong");
    speaker.textContent = name;
    const info = document.createElement("span");
    info.className = "msg-state";
    info.textContent = partial ? "Transcribing…" : "";
    info.hidden = !partial;
    const clock = document.createElement("time");
    clock.dateTime = new Date(t).toISOString();
    clock.textContent = timestamp.format(t);
    meta.append(speaker, info, clock);
    if (rewind) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "rewind-btn";
      button.textContent = "Rewind";
      button.setAttribute("aria-label", "Rewind consultation to before this question");
      button.addEventListener("click", rewind);
      meta.append(button);
    }
    const body = document.createElement("p");
    body.className = "msg-body";
    body.textContent = text;
    content.append(meta, body);
    el.append(marker, content);
    return { el, body, info, role, t };
  }
  function updateEmpty() {
    $("conversation-empty").hidden = count > 0 || drafts.size > 0;
    $("turn-count").textContent = `${count} ${count === 1 ? "turn" : "turns"}`;
    updateScroll();
  }
  return {
    partial(role, key, delta, name) {
      if (!key || !delta) return;
      const id = `${role}:${key}`;
      if (finals.has(id)) return;
      const existing = drafts.get(id);
      if (existing) {
        existing.body.textContent += delta;
      } else {
        const draft = row(role, name, delta, Date.now(), true);
        drafts.set(id, draft);
        container.append(draft.el);
      }
      updateEmpty();
    },
    final({ role, text, t }, name, key, rewind) {
      const id = key ? `${role}:${key}` : null;
      if (id && finals.has(id)) return;
      const existing = drafts.get(id);
      const turn = row(role, name, text, existing?.t || t, false, rewind);
      if (existing) {
        existing.el.replaceWith(turn.el);
        drafts.delete(id);
      } else {
        container.append(turn.el);
      }
      if (id) finals.set(id, turn);
      count++;
      updateEmpty();
    },
    discard(role, key, { interrupted = false } = {}) {
      for (const [id, draft] of drafts) {
        if (role && draft.role !== role || key && id !== `${role}:${key}`) continue;
        draft.el.remove();
        drafts.delete(id);
      }
      const final = key && finals.get(`${role}:${key}`);
      if (interrupted && final) {
        final.info.textContent = "Interrupted";
        final.info.hidden = false;
        final.info.dataset.interrupted = "";
      }
      updateEmpty();
    },
    resetEventIds() {
      finals.clear();
    },
    clear() {
      container.replaceChildren();
      drafts.clear();
      finals.clear();
      count = 0;
      follow = true;
      updateEmpty();
    },
  };
}

function setupSignal(getSignal) {
  const bars = [...$("signal-meter").children];
  let analyser, bins;
  let phase = "idle";
  let frame = 0;
  let lastMeasure = 0;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");

  function paint(levels = []) {
    bars.forEach((bar, index) => bar.style.setProperty("--signal-height", `${4 + Math.round(17 * (levels[index] || 0))}px`));
  }
  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (reduce.matches || document.hidden || now - lastMeasure < 68) return;
    lastMeasure = now;
    const { mic, patient } = getSignal();
    if (phase === "listening") {
      // The existing input meter exposes RMS, so every bar shows the same measured envelope.
      paint(bars.map(() => Math.min(1, Math.max(0, (mic || 0) * 6 - .05))));
    } else if (patient) {
      if (analyser !== patient) {
        analyser = patient;
        bins = new Uint8Array(analyser.frequencyBinCount);
      }
      analyser.getByteFrequencyData(bins);
      // Read seven frequency bands from the existing patient analyser without creating a new audio graph.
      paint(bars.map((_, index) => {
        const start = 2 + index * 7;
        let total = 0;
        for (let i = start; i < start + 7; i++) total += bins[i] || 0;
        return Math.min(1, total / (7 * 220));
      }));
    } else {
      paint();
    }
  }
  reduce.addEventListener("change", () => { if (reduce.matches) paint(); });
  return (next) => {
    if (next === phase) return;
    phase = next;
    $("signal-label").textContent = { listening: "Listening", speaking: "Patient audio", thinking: "Thinking", interrupted: "Interrupted" }[next] || "Audio idle";
    if (frame) cancelAnimationFrame(frame);
    frame = next === "listening" || next === "speaking" ? requestAnimationFrame(tick) : 0;
    if (!frame) paint();
  };
}

const restartFields = ["patient", "doctor", "doctor_name", "visit", "turnmode", "avatar-model", "vad", "silence", "threshold", "filter", "gateDb", "mic", "speak"];

export function createWorkspace({ signals }) {
  const showInspector = setupPanels();
  const selectTab = setupTabs();
  const transcript = setupTranscript();
  const signal = setupSignal(signals);
  const modeOptions = [...document.querySelectorAll('[name="consultation-mode"]')];
  const settings = [...document.querySelectorAll("[data-session-setting]")];
  const dialog = $("restart-dialog");
  let mode = "idle";
  let active = false;
  let textActive = false;
  let textPending = false;
  let patientLocked = false;
  let ready = false;
  let started = 0;
  let interval = null;
  let problem = false;
  let connecting = false;
  let canDebrief = false;

  function selectedMode() {
    return modeOptions.find((option) => option.checked)?.value || "live";
  }
  function updateControls() {
    $("live").hidden = active || selectedMode() !== "live";
    $("auto").hidden = active || selectedMode() !== "auto";
    $("stop").hidden = !active;
    $("live").disabled = $("auto").disabled = !ready || textPending || active;
    $("stop").disabled = !active;
    $("textin").disabled = !ready || (active && mode === "auto");
    $("textform").querySelector('button[type="submit"]').disabled = $("textin").disabled || textPending;
    $("restart").disabled = !ready || textPending;
    $("save").disabled = !ready;
    $("btn-finish-debrief").hidden = !canDebrief;
    $("btn-finish-debrief").disabled = !canDebrief || textPending;
    for (const el of modeOptions) el.disabled = active;
    for (const el of settings) {
      el.disabled = active || (el.id === "patient" && patientLocked) || textPending;
    }
    $("patient-lock-note").hidden = !patientLocked;
  }
  for (const el of modeOptions) el.addEventListener("change", updateControls);
  updateControls();

  function sessionLabel() {
    const code = problem ? "error" : connecting ? "connecting" : active ? mode : textActive ? "text" : ready ? "ready" : "initializing";
    const label = { error: "Needs attention", connecting: "Connecting", live: "Live interview", auto: "Auto demo", text: "Text interview", ready: "Ready", initializing: "Initializing" }[code];
    $("session-pill").dataset.state = code;
    $("session-label").textContent = label;
    $("connection-status").textContent = label;
  }
  function renderClock() {
    const seconds = Math.floor((performance.now() - started) / 1000);
    const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
    $("elapsed").textContent = `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
  }
  function startClock() {
    if (interval) clearInterval(interval);
    started = performance.now();
    $("elapsed").hidden = false;
    renderClock();
    interval = setInterval(renderClock, 1000);
  }

  $("restart").addEventListener("click", () => {
    dialog.returnValue = "";
    dialog.showModal();
  });

  return {
    ready(config) {
      ready = true;
      $("voice-provider").textContent = config.openai_voice ? "OpenAI Realtime" : "Browser speech";
      $("text-provider").textContent = config.fake ? "Offline stubs" : [config.text_provider, config.text_model].filter(Boolean).join(" / ");
      $("banner").hidden = !config.fake && config.openai_voice;
      $("banner").textContent = config.fake ? "Offline · placeholder replies" : "Browser speech";
      $("banner").title = config.fake ? "Patient and doctor replies use local stubs." : "Using built-in speech recognition and synthesis.";
      updateControls();
      sessionLabel();
    },
    status(message, error = false) {
      problem = error;
      connecting = active && /^Requesting|^Mic:.*Connecting/.test(message);
      $("status").textContent = message;
      $("status").parentElement.dataset.error = String(problem);
      sessionLabel();
    },
    phase(next) {
      $("stage-state").textContent = phaseText[next] || phaseText.idle;
      signal(next);
    },
    busy(on, nextMode) {
      active = on;
      mode = nextMode || "idle";
      connecting = on && mode === "live";
      if (on) {
        problem = false;
        textActive = false;
        transcript.resetEventIds();
        startClock();
      } else {
        textActive = false;
        transcript.discard();
        clearInterval(interval);
        interval = null;
      }
      updateControls();
      sessionLabel();
    },
    textStarted() {
      if (active || textActive) return;
      textActive = true;
      this.status("");
      startClock();
      sessionLabel();
    },
    textPending(on) {
      textPending = on;
      updateControls();
    },
    lockPatient() {
      if (patientLocked) return;
      patientLocked = true;
      updateControls();
    },
    debriefAvailable(available) {
      canDebrief = available;
      updateControls();
    },
    showObservation(tab) {
      showInspector();
      selectTab(tab);
    },
    selectMode(value) {
      for (const option of modeOptions) option.checked = option.value === value;
      updateControls();
    },
    reset() {
      patientLocked = false;
      textActive = false;
      canDebrief = false;
      clearInterval(interval);
      interval = null;
      $("elapsed").hidden = true;
      updateControls();
      sessionLabel();
    },
    patientCase(id, view) {
      $("scenario-name").textContent = { chest_pain: "Chest discomfort", heart_failure: "Breathlessness" }[id] ||
        view?.title || "Clinical consultation";
    },
    disclosures(count) {
      $("disclosure-count").textContent = count;
      $("disclosures-empty").hidden = count > 0;
    },
    transcript,
    onRestart(reset) {
      dialog.addEventListener("close", async () => {
        if (dialog.returnValue !== "restart") return;
        const values = Object.fromEntries(restartFields.map((id) => [id, id === "speak" ? $(id).checked : $(id).value]));
        try { sessionStorage.setItem("vip-restart", JSON.stringify({ values, mode: selectedMode() })); } catch {}
        await reset();
        location.reload();
      });
    },
    restoreSettings() {
      let saved;
      try {
        saved = JSON.parse(sessionStorage.getItem("vip-restart"));
        sessionStorage.removeItem("vip-restart");
      } catch {}
      if (!saved) return false;
      for (const id of restartFields) {
        const value = saved.values[id];
        if (id === "speak") $(id).checked = Boolean(value);
        else if (value != null) $(id).value = value;
      }
      for (const el of modeOptions) el.checked = el.value === saved.mode;
      return true;
    },
  };
}
