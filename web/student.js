import { api, brand, duration, html, icon, renderTranscript } from "/static/product-shared.js";

const labels = { assigned: "Ready to begin", active: "In progress", completed: "Completed" };
const specialtyIcons = {
  cardiology: "activity", respiratory: "audio-lines", neurology: "brain",
  gastroenterology: "stethoscope", endocrinology: "clipboard-list",
};

function studentHeader(selected) {
  return `<header class="student-header">${brand()}
    <nav class="student-nav" aria-label="Student navigation">
      <a href="/student" ${selected === "overview" ? 'aria-current="page"' : ""}>Overview</a>
      <a href="/student/specialties" ${selected === "specialties" ? 'aria-current="page"' : ""}>New consultation</a>
      <a href="/student#my-consultations">My consultations</a>
    </nav>
  </header>`;
}

function sessionPath(session) {
  const route = session.status === "completed" ? "review" : "consultation";
  return `/student/${route}/${encodeURIComponent(session.id)}`;
}

function specialtyGrid(specialties, current) {
  if (current) return `<div class="empty-state"><h2>Continue your consultation</h2>
    <p>Continue with your assigned patient before choosing another specialty.</p>
    <a class="button primary" href="${sessionPath(current)}">Continue consultation ${icon("arrow-right")}</a></div>`;
  if (!specialties.length) return '<p class="empty-state">There are no active patient pools. Check again after your educator updates the selection.</p>';
  return `<div class="specialty-grid">${specialties.map(specialty => `
    <button class="specialty-option" type="button" data-specialty="${html(specialty.id)}">
      ${icon(specialtyIcons[specialty.id] || "stethoscope")}
      <strong>${html(specialty.name)}</strong><span>${html(specialty.description)}</span>${icon("arrow-right")}
    </button>`).join("")}</div><p class="product-error" id="assignment-error" role="alert" hidden></p>`;
}

function studentHistory(sessions) {
  if (!sessions.length) return '<p class="empty-state">Your consultations will appear here.</p>';
  return `<ul class="history-list">${sessions.map(session => `<li><a href="${sessionPath(session)}">
    <span><strong>${html(session.specialty)}${session.visit === "results" ? " · Results visit" : ""}</strong><small>${html(session.patient.name)} · ${new Date(session.created_at).toLocaleDateString()}</small></span>
    <span class="status-chip">${labels[session.status]}</span>${icon("arrow-right")}
  </a></li>`).join("")}</ul>`;
}

async function renderOverview(root, selected) {
  const { sessions } = await api("/student/sessions");
  const { specialties } = await api("/student/specialties");
  const current = sessions.find(session => session.status !== "completed");
  const heading = selected === "overview"
    ? `<section class="banner-welcome">
         <span class="eyebrow">Student workspace</span><h1>Learn through conversation.</h1>
         <p>Choose a medical specialty and discover your patient’s story.</p>
         <a class="button primary" href="${current ? sessionPath(current) : "/student/specialties"}">${current ? "Continue consultation" : "Start a consultation"} ${icon("arrow-right")}</a>
       </section>`
    : `<div class="page-heading"><h1>Choose a specialty</h1><p>We’ll assign you an available patient. Begin with an open question and see where the conversation takes you.</p></div>`;
  root.innerHTML = `${studentHeader(selected)}
    <main id="workspace-main" class="student-main">${heading}
      <section class="${selected === "overview" ? "student-section" : ""}" aria-label="Available specialties">
        ${selected === "overview" ? '<div class="section-heading"><h2>Medical specialties</h2></div>' : ""}
        ${specialtyGrid(specialties, current)}
      </section>
      ${selected === "overview" ? `<section class="student-section" id="my-consultations">
        <div class="section-heading"><h2>My consultations</h2></div>${studentHistory(sessions)}</section>` : ""}
    </main>`;
  for (const button of root.querySelectorAll("[data-specialty]")) {
    button.onclick = async () => {
      const buttons = root.querySelectorAll("[data-specialty]");
      buttons.forEach(option => { option.disabled = true; });
      try {
        const session = await api("/student/sessions", { method: "POST", body: { specialty_id: button.dataset.specialty } });
        location.assign(sessionPath(session));
      } catch (error) {
        const message = root.querySelector("#assignment-error");
        message.textContent = error.message;
        message.hidden = false;
        buttons.forEach(option => { option.disabled = false; });
      }
    };
  }
  if (location.hash === "#my-consultations") root.querySelector("#my-consultations")?.scrollIntoView();
}

function debriefMarkup({ post_visit: outcome, spikes }) {
  if (spikes) return `<h3>SPIKES feedback</h3><p>${html(spikes.headline)}</p>
    <p>${html(spikes.total)} out of ${html(spikes.max)}</p>
    <ul>${spikes.steps.map(step => `<li><strong>${html(step.name)}</strong> · ${html(step.score)}/2
      ${step.evidence ? `<blockquote>${html(step.evidence)}</blockquote>` : ""}
      ${step.tip ? `<p>${html(step.tip)}</p>` : ""}</li>`).join("")}</ul>`;
  return `<h3>${html(outcome.grade)}</h3><p>${html(outcome.headline)}</p>
    <ul>${outcome.outcomes.map(item => `<li><strong>${html(item.task)}</strong> · ${html(item.status)}
      <p>${html(item.detail)}</p></li>`).join("")}</ul>`;
}

function saveDownload(data, type, filename) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function renderReview(root, session, endpoint) {
  const items = [
    ["Clinical notes", session.notes],
    ["Clinical impression", session.impression],
    ["Educator feedback", session.feedback],
    ["Case diagnosis", session.diagnosis],
  ].filter(([, value]) => value);
  const visitName = session.visit === "results" ? "Results visit" : "Consultation";
  const heading = session.completion_reason === "walkout" ? "The patient ended the visit early" : `${visitName} complete`;
  root.innerHTML = `${studentHeader()}
    <main id="workspace-main" class="student-main">
      <section class="banner-welcome"><h1>${heading}</h1>
        <p>${html(session.specialty)} · ${html(session.patient.name)}${session.duration_seconds == null ? "" : ` · ${duration(session.duration_seconds)}`}</p>
      </section>
      <div class="student-review">
        <section class="case-panel review-transcript"><div class="section-heading"><h2>Conversation transcript</h2></div>
          ${renderTranscript(session.transcript)}
        </section>
        ${items.length || session.can_review ? `<aside class="review-notes">${items.map(([name, value]) => `<section class="case-panel">
          <div class="section-heading"><h2>${name}</h2></div><p>${html(value)}</p>
        </section>`).join("")}
        ${session.can_debrief ? `<section class="case-panel">
          <div class="section-heading"><h2>${session.visit === "results" ? "Breaking bad news" : "After the visit"}</h2></div>
          <button class="button secondary" id="student-debrief" type="button">Open debrief</button>
          <div id="student-debrief-result" aria-live="polite"></div>
        </section>` : ""}
        ${session.can_review ? `<section class="case-panel">
          <div class="section-heading"><h2>Download documentation</h2></div>
          <div class="review-actions">
            <button class="button secondary" type="button" data-export="sbar">SBAR note</button>
            <button class="button secondary" type="button" data-export="soap">SOAP note</button>
            <button class="button secondary" type="button" data-export="fhir">FHIR history</button>
          </div>
        </section>` : ""}</aside>` : ""}
      </div>
      <div class="review-actions">
        ${session.can_follow_up ? `<button class="button primary" id="student-follow-up" type="button">${session.follow_up_id ? "Open results visit" : "Start results visit"} ${icon("arrow-right")}</button>` : ""}
        <a class="button ${session.can_follow_up ? "secondary" : "primary"}" href="/student/specialties">Begin another consultation</a>
        <a class="button secondary" href="/student">Return to overview</a></div>
      <p id="review-status" role="status"></p>
    </main>`;
  const status = root.querySelector("#review-status");
  const handle = (button, action) => {
    if (!button) return;
    button.onclick = async () => {
      button.disabled = true;
      status.textContent = "";
      try {
        await action();
      } catch (error) {
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
  };
  handle(root.querySelector("#student-follow-up"), async () => {
    const results = await api(`${endpoint}/follow-up`, { method: "POST" });
    location.assign(sessionPath(results));
  });
  const debriefButton = root.querySelector("#student-debrief");
  handle(debriefButton, async () => {
    const result = await api(`${endpoint}/debrief`);
    root.querySelector("#student-debrief-result").innerHTML = debriefMarkup(result);
    debriefButton.hidden = true;
  });
  for (const button of root.querySelectorAll("[data-export]")) {
    handle(button, async () => {
      const format = button.dataset.export;
      if (format === "fhir") {
        const bundle = await api(`${endpoint}/fhir`);
        saveDownload(JSON.stringify(bundle, null, 2), "application/fhir+json", "consultation_history.fhir.json");
      } else {
        const note = await api(`${endpoint}/clinical-note?format=${format}`);
        saveDownload(note.markdown, "text/markdown", note.filename);
      }
    });
  }
}

function resultsBrief(brief, open = false) {
  if (!brief) return "";
  return `<details class="student-notes" ${open ? "open" : ""}><summary>Test results and plan</summary>
    <dl class="results-brief"><dt>Tests</dt><dd>${html(brief.tests)}</dd>
      <dt>Results to explain</dt><dd>${html(brief.result)}</dd>
      <dt>Proposed next steps</dt><dd>${html(brief.plan)}</dd></dl>
  </details>`;
}

function preVisitChart(chart) {
  if (!chart || !Object.keys(chart).length) return "";
  const lists = [
    ["Earlier diagnoses", chart.prior_diagnoses], ["Medications on file", chart.medications_on_file],
    ["Prior tests", chart.past_labs], ["Previous visits", chart.previous_visits],
  ].filter(([, entries]) => entries?.length);
  return `<details class="student-notes student-chart"><summary>Pre-visit chart</summary>
    <div class="student-chart-grid">
      ${chart.triage_note ? `<section><h3>Triage note</h3><p>${html(chart.triage_note)}</p></section>` : ""}
      ${chart.vitals ? `<section><h3>Vital signs</h3><dl>${Object.entries(chart.vitals)
        .map(([key, value]) => `<div><dt>${html(key)}</dt><dd>${html(value)}</dd></div>`).join("")}</dl></section>` : ""}
      ${chart.allergies ? `<section><h3>Allergies</h3><p>${html(chart.allergies)}</p></section>` : ""}
      ${lists.map(([label, entries]) =>
        `<section><h3>${label}</h3><ul>${entries.map(entry => `<li>${html(entry)}</li>`).join("")}</ul></section>`).join("")}
    </div>
  </details>`;
}

function consultationMarkup(session) {
  return `${studentHeader()}
    <main id="workspace-main" class="student-case">
      <header class="case-header"><div><p class="eyebrow">${html(session.specialty)}</p><h1>${session.visit === "results" ? "Results visit" : "Patient consultation"}</h1></div>
        <div class="case-status"><span id="student-phase" class="status-chip" aria-live="polite">${labels[session.status]}</span><time id="student-clock" hidden>0:00</time></div>
      </header>
      <div class="case-layout">
        <section class="case-panel" aria-labelledby="patient-stage-title">
          <header class="case-panel-header"><h2 id="patient-stage-title">Patient view</h2><span id="avatar-load">Loading 3D patient…</span></header>
          <div class="patient-frame"><div id="student-avatar" class="student-avatar"></div><strong class="patient-name">${html(session.patient.name)}, ${html(session.patient.age)}</strong></div>
          <div class="student-dock" id="student-dock" hidden>
            <span class="signal-bars" id="student-audio-signal" aria-label="Patient audio activity">${"<i></i>".repeat(7)}</span>
            <div class="student-dock-actions">
              <button id="student-mic" class="button secondary" type="button" aria-pressed="false">${icon("mic")} <span>Start microphone</span></button>
              <button id="student-end" class="button danger" type="button">${icon("phone-off")} End consultation</button>
              <a id="student-review-link" class="button primary" href="/student/review/${encodeURIComponent(session.id)}" hidden>Review consultation</a>
            </div>
          </div>
          <p id="student-status" class="student-status" role="status"></p>
        </section>
        <section id="student-prep" class="case-panel prep-panel">
          <h2>${session.visit === "results" ? "Welcome back," : "Meet"} ${html(session.patient.name)}.</h2><p>${html(session.context)}</p>
          ${resultsBrief(session.results_brief, true)}
          <button id="student-start" class="button primary" type="button">${session.visit === "results" ? "Begin results visit" : "Begin consultation"} ${icon("arrow-right")}</button>
        </section>
        <section class="case-panel student-transcript" id="student-conversation" aria-labelledby="student-transcript-title" hidden>
          <header class="case-panel-header"><h2 id="student-transcript-title">Conversation transcript</h2><span id="student-turns"></span></header>
          ${resultsBrief(session.results_brief)}
          <div class="transcript-scroll" id="student-log" role="log" aria-live="polite" aria-label="Conversation transcript" tabindex="0"></div>
          <button id="student-jump" class="button secondary jump-latest" type="button" hidden>Jump to latest ${icon("arrow-down")}</button>
          <form class="student-composer" id="student-composer">
            <input id="student-question" type="text" aria-label="Type what you want to say" placeholder="Type what you want to say…" autocomplete="off" maxlength="2000" required>
            <button id="student-send" class="button primary" type="submit">Send ${icon("arrow-up")}</button>
            <label><input id="student-speak" type="checkbox" checked> Speak reply</label>
          </form>
        </section>
      </div>
      ${preVisitChart(session.chart)}
      <details id="student-notes" class="student-notes" hidden>
        <summary>Clinical notes</summary>
        <form id="notes-form">
          <label for="notes-input">Observations</label><textarea id="notes-input" maxlength="8000">${html(session.notes)}</textarea>
          <label for="impression-input">Clinical impression</label><textarea id="impression-input" maxlength="4000">${html(session.impression)}</textarea>
          <button class="button secondary" type="submit">Save notes</button><span id="notes-status" role="status"></span>
        </form>
      </details>
      <dialog id="student-end-dialog" aria-labelledby="student-end-heading">
        <h2 id="student-end-heading">End this consultation?</h2><p>Your transcript and clinical notes will be saved for review.</p>
        <form class="dialog-actions" method="dialog"><button class="button secondary" value="cancel">Keep interviewing</button>
          <button class="button danger" value="finish">End consultation</button></form>
      </dialog>
    </main>`;
}

async function mountConsultation(root, session, endpoint) {
  root.innerHTML = consultationMarkup(session);
  const $ = id => root.querySelector(`#${id}`);
  const mic = $("student-mic");
  const log = $("student-log");
  const jump = $("student-jump");
  const status = $("student-status");
  const question = $("student-question");
  const finishDialog = $("student-end-dialog");
  const recognitionType = window.SpeechRecognition || window.webkitSpeechRecognition;
  const recognition = recognitionType ? new recognitionType() : null;
  const audio = new Audio();
  let avatar;
  let listening = false;
  let micRequested = false;
  let recognizing = false;
  let pending = false;
  let partial = null;
  let activeTurn = null;
  let replyEndedAt = null;
  let speechDetectedAt = null;
  let rendered = 0;
  let speechCleanup;
  let notesDirty = false;
  let notesPending = false;
  let cleanup = false;
  let scrollToLatest = true;

  const updateStatus = (message, error = false) => {
    status.textContent = message;
    status.classList.toggle("product-error", error);
  };

  function notes() {
    return { notes: $("notes-input").value, impression: $("impression-input").value };
  }

  function follow(force = false) {
    if (force || scrollToLatest) {
      log.scrollTop = log.scrollHeight;
      jump.hidden = true;
    } else {
      jump.hidden = false;
    }
  }

  log.addEventListener("scroll", () => {
    scrollToLatest = log.scrollHeight - log.scrollTop - log.clientHeight < 48;
    jump.hidden = scrollToLatest;
  }, { passive: true });
  jump.onclick = () => {
    scrollToLatest = true;
    log.focus({ preventScroll: true });
    follow(true);
  };

  function renderTurns() {
    if (session.transcript.length > rendered) {
      const added = session.transcript.slice(rendered);
      if (partial && added[0].role === "doctor") {
        const row = document.createElement("template");
        row.innerHTML = renderTranscript([added.shift()]).trim();
        const final = row.content.firstElementChild;
        partial.className = final.className;
        partial.replaceChildren(...final.childNodes);
        partial = null;
      }
      if (added.length) log.insertAdjacentHTML("beforeend", renderTranscript(added));
      rendered = session.transcript.length;
    }
    partial?.remove();
    partial = null;
    if (rendered === 0 && !log.childElementCount) {
      log.innerHTML = `<p class="empty-state">${session.visit === "results" ? "Ask what your patient already knows." : "Start with an open question."}</p>`;
    } else if (rendered > 0) {
      log.querySelector(".empty-state")?.remove();
    }
    $("student-turns").textContent = `${rendered} ${rendered === 1 ? "turn" : "turns"}`;
    follow();
  }

  function renderPartial(text, final = false) {
    if (!text) {
      partial?.remove();
      partial = null;
      return;
    }
    if (!partial) {
      partial = document.createElement("article");
      partial.className = "transcript-turn doctor-turn partial";
      partial.innerHTML = '<div class="turn-head"><strong>Doctor</strong><small></small></div><p></p>';
      log.append(partial);
    }
    partial.querySelector("p").textContent = text;
    partial.querySelector("small").textContent = final ? "Sending" : "Transcribing";
    follow();
  }

  function updateMic() {
    mic.disabled = !recognition || session.status !== "active";
    mic.setAttribute("aria-pressed", String(micRequested));
    mic.querySelector("span").textContent = !recognition ? "Microphone unavailable" : micRequested ? "Stop microphone" : "Start microphone";
  }

  function phase(value, label) {
    avatar?.setPhase(value);
    $("student-phase").textContent = label;
  }

  function startRecognition() {
    if (!recognition || !micRequested || session.status !== "active" || pending || recognizing || cleanup || finishDialog.open) return;
    try {
      recognizing = true;
      recognition.start();
    } catch (error) {
      recognizing = false;
      micRequested = false;
      updateMic();
      updateStatus(error.message, true);
    }
  }

  function stopRecognition() {
    if (recognizing) recognition.abort();
    listening = false;
  }

  async function speak(turn) {
    if (!$("student-speak").checked || !turn || cleanup) return;
    if (session.voice_available) {
      try {
        const response = await fetch(`/api/anamnesis${endpoint}/audio/${encodeURIComponent(turn.id)}`);
        if (cleanup) return;
        if (response.ok && response.status !== 204) {
          const blob = await response.blob();
          if (cleanup) return;
          if (blob.size) {
            const url = URL.createObjectURL(blob);
            const played = await new Promise(resolve => {
              speechCleanup = () => resolve(false);
              audio.src = url;
              avatar?.connectAudioElement(audio);
              avatar?.resetSpeechText();
              avatar?.endSpeechText(turn.text);
              audio.onplaying = () => phase("speaking", "Patient speaking");
              audio.onended = () => resolve(true);
              audio.onerror = () => resolve(false);
              audio.play().catch(() => resolve(false));
            });
            audio.pause();
            audio.removeAttribute("src");
            avatar?.resetSpeechText();
            URL.revokeObjectURL(url);
            speechCleanup = null;
            if (played || cleanup) return;
          }
        }
      } catch {
        // Use Chrome's synthesis when audio is unavailable.
      }
    }

    if (!("speechSynthesis" in window) || cleanup) return;
    await new Promise(resolve => {
      const utterance = new SpeechSynthesisUtterance(turn.text);
      utterance.lang = "en-US";
      utterance.rate = .93;
      const voices = speechSynthesis.getVoices();
      const voice = voices.find(candidate => candidate.lang === "en-US" &&
        (session.avatar.identity.gender === "female" ? /Samantha|Zira/.test(candidate.name) : /Alex|Daniel|David/.test(candidate.name)));
      if (voice) utterance.voice = voice;
      avatar?.notifySpeechSynthesis(utterance, turn.text);
      utterance.addEventListener("start", () => phase("speaking", "Patient speaking"));
      utterance.addEventListener("end", resolve, { once: true });
      utterance.addEventListener("error", resolve, { once: true });
      speechCleanup = resolve;
      speechSynthesis.speak(utterance);
    });
    speechCleanup = null;
  }

  function controls() {
    const completed = session.status === "completed";
    $("student-send").disabled = pending || completed;
    $("student-end").disabled = pending || notesPending || completed;
    $("student-start").disabled = pending;
    question.disabled = completed;
    $("student-review-link").hidden = !completed;
    updateMic();
  }

  async function sendTurn(text, startedAt = performance.now()) {
    text = text.trim();
    if (!text || pending || session.status !== "active") return;
    pending = true;
    controls();
    renderPartial(text, true);
    stopRecognition();
    phase("listening", "Patient listening");
    updateStatus("");
    const turn = activeTurn?.text === text ? activeTurn : {
      text, turn_id: crypto.randomUUID(),
      reply_gap_ms: replyEndedAt == null ? null : Math.min(300000, Math.max(0, Math.round(startedAt - replyEndedAt))),
    };
    activeTurn = turn;
    const unsaved = notesDirty ? notes() : undefined;
    try {
      session = await api(`${endpoint}/turn`, { method: "POST", body: { ...turn, notes: unsaved } });
      activeTurn = null;
      renderTurns();
      avatar?.applyServerSpec(session.avatar.state);
      if (session.avatar.state.nonverbal?.phase === "speaking") avatar?.setPhase("idle");
      await speak(session.transcript.at(-1));
      replyEndedAt = performance.now();
      if (session.status === "completed" && !cleanup) {
        micRequested = false;
        if (notesDirty && Object.keys(notes()).some(key => notes()[key].trim() !== session[key])) {
          await api(`${endpoint}/notes`, { method: "PATCH", body: notes() });
        }
        notesDirty = false;
        location.assign(sessionPath(session));
      }
    } catch (error) {
      renderPartial("");
      if (session.status === "active") question.value = text;
      updateStatus(error.message, true);
    } finally {
      pending = false;
      controls();
      phase("idle", session.status === "completed" ? labels.completed : micRequested ? "Microphone on" : "In progress");
      startRecognition();
    }
  }

  if (recognition) {
    recognition.lang = "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onstart = () => {
      listening = true;
      speechDetectedAt = null;
      phase("listening", "Listening");
      updateStatus("");
    };
    recognition.onspeechstart = () => { speechDetectedAt = performance.now(); };
    recognition.onresult = event => {
      if (!listening || pending) return;
      let interim = "";
      let final = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        if (event.results[i].isFinal) final += ` ${event.results[i][0].transcript}`;
        else interim += ` ${event.results[i][0].transcript}`;
      }
      if (final.trim()) sendTurn(final, speechDetectedAt ?? performance.now());
      else renderPartial(interim.trim());
    };
    recognition.onerror = event => {
      if (event.error === "aborted" || event.error === "no-speech") return;
      micRequested = false;
      renderPartial("");
      updateMic();
      const message = {
        "not-allowed": "Microphone permission was denied. Allow access in Chrome or type a question.",
        "service-not-allowed": "Chrome speech recognition is unavailable. You can continue by typing.",
        "audio-capture": "Chrome could not find a microphone. You can continue by typing.",
        "network": "Chrome could not reach its speech recognition service. You can continue by typing.",
      }[event.error];
      updateStatus(message || "Speech recognition stopped. You can continue by typing.", true);
      phase("idle", "In progress");
    };
    recognition.onend = () => {
      recognizing = false;
      listening = false;
      if (!pending) {
        renderPartial("");
        startRecognition();
      }
    };
  }

  mic.onclick = () => {
    micRequested = !micRequested;
    updateMic();
    if (micRequested) startRecognition();
    else {
      stopRecognition();
      if (!pending) phase("idle", "In progress");
    }
  };
  updateMic();

  $("student-composer").onsubmit = event => {
    event.preventDefault();
    if (pending) return;
    const text = question.value;
    question.value = "";
    sendTurn(text);
  };

  function showActive() {
    $("student-prep").hidden = true;
    for (const id of ["student-dock", "student-conversation", "student-notes", "student-clock"]) $(id).hidden = false;
    phase("idle", "In progress");
    controls();
    renderTurns();
  }

  $("student-start").onclick = async () => {
    pending = true;
    controls();
    try {
      session = await api(`${endpoint}/start`, { method: "POST" });
      showActive();
      await speak(session.transcript[0]);
      replyEndedAt = performance.now();
    } catch (error) {
      updateStatus(error.message, true);
    } finally {
      phase("idle", labels[session.status]);
      pending = false;
      controls();
      startRecognition();
    }
  };

  $("notes-form").oninput = () => { notesDirty = true; };
  $("notes-form").onsubmit = async event => {
    event.preventDefault();
    if (notesPending) return;
    notesPending = true;
    controls();
    const saved = notes();
    try {
      await api(`${endpoint}/notes`, { method: "PATCH", body: saved });
      notesDirty = Object.keys(saved).some(key => notes()[key] !== saved[key]);
      $("notes-status").textContent = notesDirty ? "New changes are unsaved." : "Notes saved.";
    } catch (error) {
      $("notes-status").textContent = error.message;
    } finally {
      notesPending = false;
      controls();
    }
  };

  $("student-end").onclick = () => {
    stopRecognition();
    finishDialog.returnValue = "";
    finishDialog.showModal();
  };
  finishDialog.onclose = async () => {
    if (finishDialog.returnValue !== "finish") {
      startRecognition();
      return;
    }
    pending = true;
    controls();
    try {
      const completed = await api(`${endpoint}/finish`, { method: "POST", body: notes() });
      notesDirty = false;
      location.assign(sessionPath(completed));
    } catch (error) {
      pending = false;
      controls();
      updateStatus(error.message, true);
      startRecognition();
    }
  };

  if (session.status === "active") showActive();
  const displayClock = () => {
    if (!session.started_at) return;
    $("student-clock").textContent = duration(Math.max(0, Math.floor((Date.now() - Date.parse(session.started_at)) / 1000)));
  };
  displayClock();
  const timer = setInterval(displayClock, 1000);
  const bars = [...$("student-audio-signal").children];
  const signal = setInterval(() => {
    const analyser = avatar?.audio?.analyser;
    if (!analyser || audio.paused) {
      bars.forEach(bar => { bar.style.height = "4px"; });
      return;
    }
    const levels = avatar.audio.freqBuf;
    analyser.getByteFrequencyData(levels);
    bars.forEach((bar, index) => { bar.style.height = `${4 + levels[index * 7] / 255 * 17}px`; });
  }, 75);

  window.addEventListener("beforeunload", event => {
    if (notesDirty) {
      event.preventDefault();
      event.returnValue = true;
    }
  });
  window.addEventListener("pagehide", event => {
    audio.pause();
    window.speechSynthesis?.cancel();
    speechCleanup?.();
    micRequested = false;
    stopRecognition();
    if (event.persisted) {
      updateMic();
      if (session.status === "active") phase("idle", "In progress");
      return;
    }
    cleanup = true;
    clearInterval(timer);
    clearInterval(signal);
    avatar?.destroy();
  });
  window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload();
  });

  try {
    const { createPatientAvatar } = await import("/static/avatar-sdk.js");
    if (cleanup) return;
    const spec = session.avatar;
    avatar = await createPatientAvatar($("student-avatar"), {
      identity: spec.identity, model3d: spec.identity.avatar_model, initialState: spec.state,
    });
    if (cleanup) {
      avatar.destroy();
      return;
    }
    $("avatar-load").textContent = avatar.engineMode === "3d" && avatar.renderer3d ? "3D patient" : "Patient rendering fallback";
    avatar.setPhase(listening ? "listening" : "idle");
  } catch {
    $("avatar-load").textContent = "3D view unavailable";
  }
}

export async function renderStudent(root, path) {
  if (path === "/student" || path === "/student/specialties") {
    await renderOverview(root, path.endsWith("/specialties") ? "specialties" : "overview");
    return;
  }
  const route = /^\/student\/(consultation|review)\/([\w-]+)$/.exec(path);
  if (!route) throw new Error("Consultation not found.");
  const endpoint = `/student/sessions/${route[2]}`;
  const session = await api(endpoint);
  if (path !== sessionPath(session)) {
    location.replace(sessionPath(session));
    return;
  }
  if (session.status === "completed") renderReview(root, session, endpoint);
  else await mountConsultation(root, session, endpoint);
}
