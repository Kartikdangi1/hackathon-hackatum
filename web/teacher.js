import { api, brand, duration, html, icon, renderTranscript } from "/static/product-shared.js";

const navigation = [
  ["/teacher", "Overview", "columns-2"],
  ["/teacher/cases", "Clinical cases", "stethoscope"],
  ["/avatar-studio", "Patient authoring", "scan-face"],
  ["/teacher/assignments", "Patient pools", "user-round"],
  ["/teacher/sessions", "Consultations", "message-square"],
  ["/teacher/simulation", "Simulation laboratory", "video"],
];
const catalogue = "/teacher/catalog";
const casePath = (id) => '/teacher/cases/' + encodeURIComponent(id);
const reviewPath = (id) => '/teacher/sessions/' + encodeURIComponent(id);
const poolPath = (id) => '/teacher/assignments?specialty=' + encodeURIComponent(id);
const plural = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
const option = (value, text, selected = false) =>
  `<option value="${html(value)}"${selected ? " selected" : ""}>${html(text)}</option>`;

function dateLabel(value) {
  if (value == null) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function label(value) {
  return value ? value.slice(0, 1).toUpperCase() + value.slice(1).replaceAll("_", " ") : "—";
}

function statusBadge(value, active = false) {
  return `<span class="teacher-status${active ? " teacher-status-active" : ""}">${html(value)}</span>`;
}

function setNotice(el, message, error = false) {
  el.textContent = message;
  el.classList.toggle("teacher-notice-error", error);
}

function educatorReturn() {
  const next = new URLSearchParams(location.search).get("next");
  if (!next || !next.startsWith("/") || next.startsWith("//")) return null;
  const url = new URL(next, location.origin);
  if (url.origin === location.origin && ["/teacher/simulation", "/avatar-studio"].includes(url.pathname)) {
    return url.pathname + url.search + url.hash;
  }
  return null;
}

function heading(title, copy, action = "") {
  return `<header class="teacher-page-heading">
    <div><h1>${html(title)}</h1><p>${html(copy)}</p></div>${action}
  </header>`;
}

function emptyState(title, copy, visual = "list") {
  return `<div class="teacher-empty">${icon(visual)}<h3>${html(title)}</h3><p>${html(copy)}</p></div>`;
}

function shell(root, path, authenticated) {
  const item = navigation.findLast(([href]) => path === href || (href !== "/teacher" && path.startsWith(href + "/")));
  root.innerHTML = `<div class="teacher-shell">
    <aside class="teacher-sidebar">
      <div class="teacher-brand">${brand()}<span>Educator workspace</span></div>
      ${authenticated ? `<nav aria-label="Educator navigation">${navigation.map(([href, title, visual]) =>
        `<a href="${href}"${item?.[0] === href ? ' aria-current="page"' : ""}>${icon(visual)}<span>${title}</span></a>`).join("")}</nav>` : ""}
      <div class="teacher-sidebar-footer"><a href="/">Public site ${icon("square-arrow-out-up-right")}</a>
      ${authenticated ? '<button id="educator-signout" type="button">Sign out</button>' : ""}</div>
    </aside>
    <div class="teacher-content">
      <header class="teacher-topbar"><span>Clinical simulation studio</span>${item?.[0] !== "/teacher" && item ? `<span class="teacher-crumb">${item[1]}</span>` : ""}</header>
      <main id="workspace-main" tabindex="-1" class="teacher-main" aria-busy="true"><p class="teacher-loading" role="status">Loading educator workspace…</p></main>
    </div>
  </div>`;
  root.querySelector("#educator-signout")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api("/auth", { method: "DELETE" });
      location.assign("/teacher");
    } catch {
      button.textContent = "Retry sign out";
      button.disabled = false;
    }
  });
  return root.querySelector("#workspace-main");
}

function signIn(main, path) {
  main.innerHTML = `<section class="teacher-login">
    <div class="teacher-login-intro"><h1>Clinical simulation studio.</h1>
      <p>Design the patients your students will meet.</p></div>
    <form class="teacher-login-form">
      <h2>Educator access</h2>
      <label for="educator-code">Educator access code</label>
      <input type="password" id="educator-code" name="code" autocomplete="current-password" required>
      <button class="button primary" type="submit">Enter studio ${icon("arrow-right")}</button>
      <p class="teacher-notice" role="status"></p>
    </form>
  </section>`;
  const form = main.querySelector("form");
  const field = form.elements.code;
  const button = form.querySelector("button");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    setNotice(form.querySelector(".teacher-notice"), "");
    try {
      await api("/auth", { method: "POST", body: { code: field.value } });
      location.replace(educatorReturn() || path + location.search);
    } catch (error) {
      setNotice(form.querySelector(".teacher-notice"), error.message, true);
      field.select();
      button.disabled = false;
    }
  });
}

function renderSessionTable(sessions, compact = false) {
  if (!sessions.length) return emptyState(
    "No consultations yet",
    "Records will appear here when students receive a patient assignment.",
    "message-square",
  );
  return `<div class="teacher-table-scroll" tabindex="0" role="region" aria-label="Consultation records">
    <table class="teacher-table">
      <thead><tr><th scope="col">Patient</th><th scope="col">Clinical case</th><th scope="col">Status</th>
      ${compact ? "" : '<th scope="col">Duration</th>'}<th scope="col">Created</th><th scope="col"><span class="teacher-sr">Open</span></th></tr></thead>
      <tbody>${sessions.map((session) => `<tr>
        <th scope="row"><a href="${reviewPath(session.id)}">${html(session.patient?.name || "Patient")}</a></th>
        <td><strong>${html(session.condition || session.case_title || "—")}</strong><small>${html(session.specialty || "")}</small></td>
        <td>${statusBadge(label(session.status), session.status === "active")}${session.visit === "results" ? "<small>Results visit</small>" : ""}</td>
        ${compact ? "" : `<td>${session.duration_seconds == null ? "—" : html(duration(session.duration_seconds))}</td>`}
        <td><time datetime="${html(session.created_at || "")}">${html(dateLabel(session.created_at))}</time></td>
        <td class="teacher-table-action"><a class="teacher-icon-link" href="${reviewPath(session.id)}" aria-label="Review consultation with ${html(session.patient?.name || "patient")}">${icon("arrow-right")}</a></td>
      </tr>`).join("")}</tbody>
    </table></div>`;
}

async function overview(main) {
  const [data, history] = await Promise.all([api(catalogue), api("/teacher/sessions")]);
  const active = data.pools.filter((pool) => pool.active);
  const activeCases = new Set(active.flatMap((pool) => pool.entries.map((entry) => entry.case_id)));
  const stats = [
    [activeCases.size, "Active clinical cases", "/teacher/cases", "stethoscope"],
    [data.specialties.length, "Available specialties", "/teacher/cases", "list"],
    [active.length, "Active patient pools", "/teacher/assignments", "user-round"],
    [history.sessions.length, "Consultation records", "/teacher/sessions", "message-square"],
  ];
  main.innerHTML = `<section class="teacher-welcome">
    <div class="teacher-welcome-ribbon" aria-hidden="true"><i></i><i></i></div>
    <div class="teacher-welcome-content"><h1>Clinical simulation studio.</h1><p>Design the patients your students will meet.</p>
    <a class="button primary" href="/teacher/assignments">Configure patient pool ${icon("arrow-right")}</a></div>
  </section>
  <section class="teacher-section" aria-labelledby="overview-activity">
    <h2 id="overview-activity">Workspace overview</h2>
    <div class="teacher-metrics">${stats.map(([count, title, href, visual]) => `<a href="${href}">
      ${icon(visual)}<strong>${count}</strong><span>${title}</span>${icon("arrow-right", "teacher-metric-arrow")}</a>`).join("")}</div>
  </section>
  <section class="teacher-section" aria-labelledby="overview-sessions">
    <div class="teacher-section-heading"><h2 id="overview-sessions">Recent consultations</h2><a href="/teacher/sessions">View all ${icon("arrow-right")}</a></div>
    <div class="teacher-panel">${renderSessionTable(history.sessions.slice(0, 5), true)}</div>
  </section>`;
}

function profileAvatarOptions(profile, avatarId) {
  return (profile?.avatars || []).map((entry) => option(entry.id, entry.label, entry.id === avatarId)).join("");
}

function chooseProfile(form, clinicalCase, personaId, avatarId) {
  const profile = clinicalCase.profiles.find((current) => current.id === personaId) || clinicalCase.profiles[0];
  form.elements.persona_id.innerHTML = clinicalCase.profiles.map((entry) => option(entry.id, entry.label, entry === profile)).join("");
  form.elements.avatar_id.innerHTML = profileAvatarOptions(profile, avatarId || profile?.default_avatar_id);
  form.elements.persona_id.addEventListener("change", () => {
    const selected = clinicalCase.profiles.find((entry) => entry.id === form.elements.persona_id.value);
    form.elements.avatar_id.innerHTML = profileAvatarOptions(selected, selected?.default_avatar_id);
  });
}

function configuration(form, caseId) {
  return { case_id: caseId, persona_id: form.elements.persona_id.value, avatar_id: form.elements.avatar_id.value };
}

function profileFields() {
  return `<div class="teacher-profile-fields">
    <label>Patient persona<select name="persona_id" required></select></label>
    <label>Avatar appearance<select name="avatar_id" required></select></label>
  </div>`;
}

function matchEntry(left, right) {
  return left.case_id === right.case_id && left.persona_id === right.persona_id && left.avatar_id === right.avatar_id;
}

function previewDialog(main) {
  main.insertAdjacentHTML("beforeend", `<dialog class="teacher-preview" aria-labelledby="teacher-preview-title">
    <div class="teacher-preview-header">
      <div><h2 id="teacher-preview-title">Patient preview</h2><p class="teacher-preview-profile"></p></div>
      <form method="dialog"><button type="submit" class="teacher-icon-link" aria-label="Close patient preview">${icon("x")}</button></form>
    </div>
    <div class="teacher-preview-stage"><div class="teacher-preview-mount"></div><p role="status"></p></div>
    <div class="teacher-preview-footer"><p class="teacher-preview-intro"></p><button class="button secondary" type="button" hidden>${icon("audio-lines")} Play introduction</button></div>
  </dialog>`);
  const dialog = main.querySelector(".teacher-preview");
  const mount = dialog.querySelector(".teacher-preview-mount");
  const heading = dialog.querySelector("#teacher-preview-title");
  const subtitle = dialog.querySelector(".teacher-preview-profile");
  const opening = dialog.querySelector(".teacher-preview-intro");
  const notice = dialog.querySelector('[role="status"]');
  const play = dialog.querySelector(".teacher-preview-footer button");
  let avatar;
  let run = 0;
  let utterance;
  const dispose = (instance) => {
    instance?.renderer3d?.destroy();
    instance?.destroy();
  };
  dialog.addEventListener("close", () => {
    run++;
    if (utterance) window.speechSynthesis.cancel();
    utterance = null;
    dispose(avatar);
    avatar = null;
    mount.replaceChildren();
  });
  play.addEventListener("click", () => {
    if (utterance) return;
    const speech = new SpeechSynthesisUtterance(opening.textContent);
    utterance = speech;
    const stop = () => {
      avatar?.setPhase("idle");
      utterance = null;
      play.disabled = false;
    };
    play.disabled = true;
    avatar?.notifySpeechSynthesis(speech, opening.textContent);
    speech.addEventListener("start", () => avatar?.setPhase("speaking"), { once: true });
    speech.addEventListener("end", stop, { once: true });
    speech.addEventListener("error", stop, { once: true });
    window.speechSynthesis.speak(speech);
  });
  return async (entry, caseTitle) => {
    const turn = ++run;
    heading.textContent = "Patient preview";
    subtitle.textContent = caseTitle;
    opening.textContent = "";
    play.hidden = true;
    play.disabled = false;
    setNotice(notice, "Loading patient…");
    dialog.showModal();
    const target = document.createElement("div");
    target.className = "teacher-preview-target";
    mount.replaceChildren(target);
    try {
      const [preview, { createPatientAvatar }] = await Promise.all([
        api("/teacher/preview", { method: "POST", body: entry }),
        import("/static/avatar-sdk.js"),
      ]);
      if (turn !== run) return;
      const spec = preview.avatar;
      heading.textContent = spec.identity.name || "Patient preview";
      opening.textContent = preview.opening_line || "";
      const instance = await createPatientAvatar(target, {
        identity: spec.identity,
        model3d: preview.avatar_id,
        initialState: spec.state,
        persona: spec.persona,
      });
      if (turn !== run) return dispose(instance);
      avatar = instance;
      target.dataset.renderer = avatar.engineMode;
      avatar.setPhase("idle");
      play.hidden = !("speechSynthesis" in window) || !preview.opening_line;
      setNotice(notice, "");
    } catch (error) {
      if (turn === run) setNotice(notice, error.message, true);
    }
  };
}

async function caseLibrary(main) {
  const [data, tableCore] = await Promise.all([api(catalogue), import("/static/vendor/tanstack/table-core.js")]);
  const specialtyName = new Map(data.specialties.map((item) => [item.id, item.name]));
  const pooled = new Set(data.pools.filter((pool) => pool.active).flatMap((pool) => pool.entries.map((entry) => entry.case_id)));
  const rows = data.cases.map((entry) => ({
    ...entry,
    specialty_name: specialtyName.get(entry.specialty_id) || "",
    availability: pooled.has(entry.id) ? "Active" : "Inactive",
  }));
  const { createTable, getCoreRowModel, getFilteredRowModel, getSortedRowModel, functionalUpdate } = tableCore;
  const columns = [
    { accessorKey: "title" },
    { accessorKey: "specialty_id", sortingFn: (a, b) => a.original.specialty_name.localeCompare(b.original.specialty_name), filterFn: "equalsString" },
    { accessorKey: "condition" },
    { accessorKey: "availability", filterFn: "equalsString" },
    { id: "search", accessorFn: (entry) => [entry.title, entry.condition, entry.specialty_name, ...entry.profiles.map((p) => p.label)].join(" ") },
  ];
  let state = { sorting: [], columnFilters: [], rowSelection: {} };
  const table = createTable({
    data: rows,
    columns,
    state,
    autoResetPageIndex: false,
    getRowId: (row) => row.id,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    onStateChange: (updater) => {
      state = functionalUpdate(updater, state);
      table.setOptions((options) => ({ ...options, state }));
    },
  });
  const sortable = (key, title) => `<th scope="col"><button class="teacher-sort" data-sort="${key}" type="button">${title} ${icon("chevron-down")}</button></th>`;

  main.innerHTML = `${heading("Clinical cases", "Browse clinical truth, patient personas, and compatible appearances.",
    '<a class="button primary" href="/avatar-studio#ledger">Open case ledger</a>')}
    <section class="teacher-panel" aria-label="Case library">
      <div class="teacher-filter-bar">
        <label class="teacher-search"><span>Search clinical cases</span><input name="search" type="search" placeholder="Search by case or condition"></label>
        <label><span id="case-specialty-label">Specialty</span><select aria-labelledby="case-specialty-label" name="specialty">${option("", "All specialties")}${data.specialties.map((item) => option(item.id, item.name)).join("")}</select></label>
        <label><span id="case-availability-label">Availability</span><select aria-labelledby="case-availability-label" name="availability">${option("", "All cases")}${option("Active", "Active")}${option("Inactive", "Inactive")}</select></label>
      </div>
      <div class="teacher-table-scroll" role="region" tabindex="0" aria-label="Clinical case table">
        <table class="teacher-table teacher-case-table">
          <thead><tr>${sortable("title", "Clinical case")}${sortable("specialty_id", "Specialty")}${sortable("condition", "Condition")}
            <th scope="col">Personas</th><th scope="col">Avatars</th>${sortable("availability", "Availability")}
            <th scope="col"><span class="teacher-sr">Actions</span></th>
          </tr></thead><tbody></tbody>
        </table>
      </div>
      <p class="teacher-table-count" aria-live="polite"></p>
    </section>`;
  const tbody = main.querySelector("tbody");
  const count = main.querySelector(".teacher-table-count");
  const preview = previewDialog(main);

  function paint() {
    const visible = table.getRowModel().rows;
    count.textContent = plural(visible.length, "case");
    tbody.innerHTML = visible.map((row) => {
      const entry = row.original;
      const avatarCount = new Set(entry.profiles.flatMap((profile) => profile.avatars.map((avatar) => avatar.id))).size;
      return `<tr${row.getIsSelected() ? ' class="teacher-row-selected"' : ""}>
        <th scope="row"><a href="${casePath(entry.id)}">${html(entry.title)}</a></th>
        <td>${html(entry.specialty_name)}</td><td>${html(entry.condition)}</td>
        <td>${entry.profiles.length}</td><td>${avatarCount}</td>
        <td>${statusBadge(entry.availability, entry.availability === "Active")}</td>
        <td class="teacher-table-action"><button class="teacher-table-preview" type="button" data-preview="${html(entry.id)}"${entry.profiles.length ? "" : " disabled"}>Preview</button></td>
      </tr>`;
    }).join("") || '<tr><td colspan="7"><p class="teacher-no-results">No cases match these filters.</p></td></tr>';
    for (const sort of main.querySelectorAll("[data-sort]")) {
      const direction = table.getColumn(sort.dataset.sort).getIsSorted();
      if (direction) sort.parentElement.setAttribute("aria-sort", direction === "asc" ? "ascending" : "descending");
      else sort.parentElement.removeAttribute("aria-sort");
    }
  }
  for (const [name, column, event] of [
    ["search", "search", "input"], ["specialty", "specialty_id", "change"], ["availability", "availability", "change"],
  ]) {
    main.querySelector(`[name="${name}"]`).addEventListener(event, ({ target }) => {
      table.getColumn(column).setFilterValue(target.value.trim() || undefined);
      paint();
    });
  }
  for (const button of main.querySelectorAll("[data-sort]")) {
    button.addEventListener("click", (event) => {
      table.getColumn(button.dataset.sort).getToggleSortingHandler()(event);
      paint();
    });
  }
  tbody.addEventListener("click", ({ target }) => {
    const button = target.closest("[data-preview]");
    if (!button) return;
    const row = table.getRow(button.dataset.preview);
    const entry = row.original;
    const profile = entry.profiles[0];
    table.setRowSelection({ [entry.id]: true });
    tbody.querySelector(".teacher-row-selected")?.classList.remove("teacher-row-selected");
    button.closest("tr").classList.add("teacher-row-selected");
    preview({ case_id: entry.id, persona_id: profile.id, avatar_id: profile.default_avatar_id }, entry.condition);
  });
  paint();
}

function caseFacts(facts) {
  return `<dl class="teacher-facts">${facts.map((fact) =>
    `<div><dt>${html(label(fact.topic))}<span>Tier ${html(fact.tier)}</span></dt><dd>${html(fact.value)}</dd></div>`
  ).join("")}</dl>`;
}

async function caseDetail(main, id) {
  const data = await api(catalogue);
  const entry = data.cases.find((current) => current.id === id);
  if (!entry) throw new Error("This clinical case could not be found.");
  const specialty = data.specialties.find((current) => current.id === entry.specialty_id);
  let pool = data.pools.find((current) => current.specialty_id === entry.specialty_id);
  const previewButton = `<button class="button secondary" type="button" data-preview>${icon("play")} Preview patient</button>`;
  main.innerHTML = `<a class="teacher-back" href="/teacher/cases">${icon("arrow-right")} Clinical cases</a>
    ${heading(entry.title, [specialty?.name, entry.condition].filter(Boolean).join(" · "),
      `<a class="button secondary" href="/avatar-studio?case=${encodeURIComponent(entry.id)}#ledger">Open case ledger</a>`)}
    <div class="teacher-detail-grid">
      <section class="teacher-panel teacher-padded">
        <h2>Case information</h2>
        <p class="teacher-case-description">${html(entry.description)}</p>
        ${entry.diagnosis ? `<dl class="teacher-diagnosis"><dt>Underlying diagnosis</dt><dd>${html(entry.diagnosis)}</dd></dl>` : ""}
        <h3>Clinical facts</h3>
        ${caseFacts(entry.facts || [])}
      </section>
      <section class="teacher-panel teacher-padded teacher-configure">
        <h2>Patient configuration</h2>
        <p>Choose a persona and compatible appearance for this case.</p>
        ${entry.results_available ? '<p class="teacher-muted">A Results visit is available for this case.</p>' : ""}
        ${entry.profiles.length && pool ? `<form>
          ${profileFields()}
          <div class="teacher-form-actions">${previewButton}<button class="button primary" type="submit">Add to patient pool ${icon("arrow-right")}</button></div>
          <p class="teacher-notice" role="status"></p>
        </form>` : `<p>Create a patient profile to make this case assignable.</p>
          <a class="teacher-inline-link" href="/avatar-studio?case=${encodeURIComponent(entry.id)}">Create a patient profile ${icon("arrow-right")}</a>`}
        <a class="teacher-inline-link" href="${poolPath(entry.specialty_id)}">Manage specialty pool ${icon("arrow-right")}</a>
        <div class="teacher-configure-note">
          <h3>Patient behaviour</h3>
          <p>Expression and disclosure respond to the selected persona and the course of the interview. The clinical case stays fixed.</p>
        </div>
      </section>
    </div>`;
  const form = main.querySelector(".teacher-configure form");
  if (!form) return;
  const existing = pool.entries.find((item) => item.case_id === id);
  chooseProfile(form, entry, existing?.persona_id, existing?.avatar_id);
  const preview = previewDialog(main);
  form.querySelector("[data-preview]").addEventListener("click", () => preview(configuration(form, id), entry.condition));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const config = configuration(form, id);
    const notice = form.querySelector(".teacher-notice");
    if (pool.entries.some((item) => matchEntry(item, config))) {
      setNotice(notice, "This configuration is already in the patient pool.");
      return;
    }
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const { active, reveal_diagnosis, results_visit, entries } = pool;
      pool = await api("/teacher/pools/" + encodeURIComponent(pool.specialty_id), {
        method: "PUT", body: { active, reveal_diagnosis, results_visit, entries: [...entries, config] },
      });
      setNotice(notice, pool.active ? "Configuration added to the active pool." : "Configuration saved in the inactive pool.");
    } catch (error) {
      setNotice(notice, error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
}

async function patientPools(main) {
  const data = await api(catalogue);
  const casesById = new Map(data.cases.map((entry) => [entry.id, entry]));
  const poolById = new Map(data.pools.map((pool) => [pool.specialty_id, pool]));
  let specialty = new URLSearchParams(location.search).get("specialty");
  if (!poolById.has(specialty)) specialty = data.specialties[0]?.id;
  if (!specialty) {
    main.innerHTML = `${heading("Patient pools", "Choose what students can be assigned in each specialty.")}
      <div class="teacher-panel">${emptyState("No available specialties", "A specialty needs at least one compatible clinical case.")}</div>`;
    return;
  }
  const drafts = new Map();
  const getDraft = () => {
    if (!drafts.has(specialty)) drafts.set(specialty, structuredClone(poolById.get(specialty)));
    return drafts.get(specialty);
  };
  let saving = false;

  main.innerHTML = `${heading("Patient pools", "Choose what students can be assigned in each specialty.")}
    <div class="teacher-pool-toolbar teacher-panel">
      <label><span id="pool-specialty-label">Medical specialty</span><select id="pool-specialty" aria-labelledby="pool-specialty-label">${data.specialties.map((current) => option(current.id, current.name, current.id === specialty)).join("")}</select></label>
      <p>Pool changes apply to new student assignments. Consultations already assigned retain their patient.</p>
    </div>
    <div class="teacher-pool-grid">
      <section class="teacher-panel teacher-padded teacher-pool-cases">
        <h2>Available clinical cases</h2>
        <label><span id="pool-condition-label">Medical condition</span><select id="pool-condition" aria-labelledby="pool-condition-label"></select></label>
        <div id="pool-cases"></div>
      </section>
      <section class="teacher-panel teacher-padded teacher-pool-selection">
        <div class="teacher-section-heading"><h2>Selected patient pool</h2><span id="pool-count"></span></div>
        <div id="pool-entries"></div>
        <form id="pool-settings">
          <label class="teacher-check"><input type="checkbox" name="active" aria-labelledby="pool-active-label" aria-describedby="pool-active-help"><span><strong id="pool-active-label">Accept student assignments</strong><small id="pool-active-help">Make this pool available when students choose the specialty.</small></span></label>
          <label class="teacher-check"><input type="checkbox" name="reveal_diagnosis" aria-labelledby="pool-reveal-label" aria-describedby="pool-reveal-help"><span><strong id="pool-reveal-label">Reveal diagnosis after completion</strong><small id="pool-reveal-help">Show the underlying condition in the student’s review.</small></span></label>
          <label class="teacher-check"><input type="checkbox" name="results_visit" aria-labelledby="pool-results-label" aria-describedby="pool-results-help"><span><strong id="pool-results-label">Allow follow-up Results visits</strong><small id="pool-results-help">Offer a structured conversation to explain results when the assigned case supports one.</small></span></label>
          <button type="submit" class="button primary">Save pool ${icon("check")}</button>
          <p class="teacher-notice" role="status"></p>
        </form>
      </section>
    </div>`;
  const cases = main.querySelector("#pool-cases");
  const entries = main.querySelector("#pool-entries");
  const condition = main.querySelector("#pool-condition");
  const specialtySelect = main.querySelector("#pool-specialty");
  const form = main.querySelector("#pool-settings");
  const notice = form.querySelector(".teacher-notice");
  const save = form.querySelector('[type="submit"]');
  const openPreview = previewDialog(main);

  const specialtyCases = () => data.cases.filter((entry) => entry.specialty_id === specialty);
  const isDirty = (id) => drafts.has(id) && JSON.stringify(drafts.get(id)) !== JSON.stringify(poolById.get(id));
  window.addEventListener("beforeunload", (event) => {
    if (![...drafts.keys()].some(isDirty)) return;
    event.preventDefault();
    event.returnValue = true;
  });

  function paintCases() {
    const selectedCondition = condition.value;
    const visible = specialtyCases().filter((entry) => !selectedCondition || entry.condition === selectedCondition);
    cases.innerHTML = visible.map((entry) => {
      const count = getDraft().entries.filter((item) => item.case_id === entry.id).length;
      return `<details class="teacher-pool-case" data-case-id="${html(entry.id)}">
        <summary>${icon("chevron-down")}<span><strong>${html(entry.condition)}</strong><small>${html(entry.title)}</small></span>${statusBadge(count ? plural(count, "profile") : "Available", count > 0)}</summary>
        ${entry.profiles.length ? `<form class="teacher-pool-add">
          ${profileFields()}
          <div class="teacher-form-actions"><button class="button secondary" type="button" data-preview>Preview</button>
            <button class="button primary" type="submit">Add configuration</button></div>
          <p class="teacher-notice" role="status"></p>
        </form>` : '<p class="teacher-pool-unavailable">No compatible patient profiles.</p>'}
      </details>`;
    }).join("") || emptyState("No cases for this specialty", "Select another specialty.");
    for (const detail of cases.querySelectorAll("[data-case-id]")) {
      const candidateForm = detail.querySelector("form");
      if (!candidateForm) continue;
      const entry = casesById.get(detail.dataset.caseId);
      candidateForm.querySelector('[type="submit"]').disabled = saving;
      chooseProfile(candidateForm, entry);
      candidateForm.querySelector("[data-preview]").addEventListener("click", () => {
        openPreview(configuration(candidateForm, entry.id), entry.condition);
      });
      candidateForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (saving) return;
        const selected = configuration(candidateForm, entry.id);
        const candidateNotice = candidateForm.querySelector(".teacher-notice");
        if (getDraft().entries.some((item) => matchEntry(item, selected))) {
          setNotice(candidateNotice, "This configuration is already selected.");
          return;
        }
        getDraft().entries.push(selected);
        paintEntries();
        setNotice(candidateNotice, "Configuration added. Save the pool to apply it.");
      });
    }
  }

  function paintEntries() {
    const existing = getDraft().entries;
    main.querySelector("#pool-count").textContent = plural(existing.length, "configuration");
    entries.innerHTML = existing.map((entry, index) => {
      const clinicalCase = casesById.get(entry.case_id);
      const profile = clinicalCase?.profiles.find((current) => current.id === entry.persona_id);
      const model = profile?.avatars.find((current) => current.id === entry.avatar_id);
      return `<div class="teacher-pool-entry">
        <div><strong>${html(clinicalCase?.condition || entry.case_id)}</strong><small>${html([profile?.label || entry.persona_id, model?.label || entry.avatar_id].join(" · "))}</small></div>
        <button class="teacher-icon-link" type="button" data-preview-entry="${index}" aria-label="Preview ${html(profile?.label || "patient")}">${icon("play")}</button>
        <button class="teacher-icon-link" type="button" data-remove-entry="${index}" aria-label="Remove ${html(profile?.label || "configuration")}">${icon("x")}</button>
      </div>`;
    }).join("") || '<p class="teacher-pool-empty">Select a case and add a patient configuration.</p>';
    for (const detail of cases.querySelectorAll("[data-case-id]")) {
      const count = existing.filter((entry) => entry.case_id === detail.dataset.caseId).length;
      const current = detail.querySelector(".teacher-status");
      current.textContent = count ? plural(count, "profile") : "Available";
      current.classList.toggle("teacher-status-active", count > 0);
    }
    save.disabled = saving;
    form.elements.results_visit.disabled = saving || !form.elements.reveal_diagnosis.checked;
  }

  function changeSpecialty() {
    condition.innerHTML = option("", "All conditions") + [...new Set(specialtyCases().map((item) => item.condition))].map((current) => option(current, current)).join("");
    form.elements.active.checked = getDraft().active;
    form.elements.reveal_diagnosis.checked = getDraft().reveal_diagnosis;
    form.elements.results_visit.checked = getDraft().results_visit;
    setNotice(notice, isDirty(specialty) ? "You have unsaved changes to this pool." : "");
    paintCases();
    paintEntries();
  }
  specialtySelect.addEventListener("change", () => {
    specialty = specialtySelect.value;
    history.replaceState(null, "", poolPath(specialty));
    changeSpecialty();
  });
  condition.addEventListener("change", paintCases);
  entries.addEventListener("click", ({ target }) => {
    const preview = target.closest("[data-preview-entry]");
    if (preview) {
      const entry = getDraft().entries[Number(preview.dataset.previewEntry)];
      openPreview(entry, casesById.get(entry.case_id)?.condition || "");
      return;
    }
    const remove = target.closest("[data-remove-entry]");
    if (!remove || saving) return;
    const index = Number(remove.dataset.removeEntry);
    getDraft().entries.splice(index, 1);
    paintEntries();
    const buttons = entries.querySelectorAll("[data-remove-entry]");
    (buttons[Math.min(index, buttons.length - 1)] || form.elements.active).focus();
    setNotice(notice, "Configuration removed. Save the pool to apply it.");
  });
  form.addEventListener("change", ({ target }) => {
    if (!target.matches('input[type="checkbox"]')) return;
    getDraft()[target.name] = target.checked;
    if (target.name === "reveal_diagnosis" && !target.checked) {
      getDraft().results_visit = false;
      form.elements.results_visit.checked = false;
    }
    form.elements.results_visit.disabled = !form.elements.reveal_diagnosis.checked;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const draft = getDraft();
    const { active, reveal_diagnosis, results_visit, entries: selected } = draft;
    if (active && !selected.length) {
      setNotice(notice, "Add at least one configuration before activating this pool.", true);
      return;
    }
    setNotice(notice, "Saving pool…");
    saving = true;
    specialtySelect.disabled = true;
    form.elements.active.disabled = true;
    form.elements.reveal_diagnosis.disabled = true;
    cases.querySelectorAll('[type="submit"]').forEach((button) => { button.disabled = true; });
    paintEntries();
    try {
      const result = await api("/teacher/pools/" + encodeURIComponent(specialty), {
        method: "PUT", body: { active, reveal_diagnosis, results_visit, entries: selected },
      });
      poolById.set(specialty, result);
      drafts.set(specialty, structuredClone(result));
      setNotice(notice, result.active ? "Pool saved. New student assignments can draw from it." : "Pool saved as inactive.");
    } catch (error) {
      setNotice(notice, error.message, true);
    } finally {
      saving = false;
      specialtySelect.disabled = false;
      form.elements.active.disabled = false;
      form.elements.reveal_diagnosis.disabled = false;
      cases.querySelectorAll('[type="submit"]').forEach((button) => { button.disabled = false; });
      paintEntries();
    }
  });
  changeSpecialty();
}

async function consultations(main) {
  const data = await api("/teacher/sessions");
  main.innerHTML = `${heading("Consultations", "Review recorded interviews, patient responses, and student reflections.")}
    <section class="teacher-panel" aria-label="Consultations">
      <div class="teacher-filter-bar">
        <label class="teacher-search">Search consultations<input type="search" placeholder="Search by patient or clinical case"></label>
        <label>Status<select>${option("", "All statuses")}${option("assigned", "Assigned")}${option("active", "Active")}${option("completed", "Completed")}</select></label>
      </div>
      <div id="consultation-results"></div>
      <p class="teacher-table-count" aria-live="polite"></p>
    </section>`;
  const input = main.querySelector('[type="search"]');
  const select = main.querySelector("select");
  const results = main.querySelector("#consultation-results");
  const count = main.querySelector(".teacher-table-count");
  function filter() {
    const query = input.value.trim().toLowerCase();
    const visible = data.sessions.filter((session) => {
      const text = [session.patient?.name, session.condition, session.case_title, session.specialty].filter(Boolean).join(" ").toLowerCase();
      return (!select.value || session.status === select.value) && text.includes(query);
    });
    results.innerHTML = !visible.length && data.sessions.length
      ? emptyState("No matching consultations", "Try a different search or status.")
      : renderSessionTable(visible);
    count.textContent = plural(visible.length, "consultation");
  }
  input.addEventListener("input", filter);
  select.addEventListener("change", filter);
  filter();
}

function observationList(session, facts) {
  const turnsById = new Map(session.transcript.map((turn) => [turn.id, turn]));
  const factsById = new Map(facts.map((fact) => [fact.id, fact.topic]));
  if (!session.observations?.length) return '<p class="teacher-muted">No patient observations were recorded.</p>';
  return `<ol class="teacher-observations">${session.observations.map((event) => {
    const turn = turnsById.get(event.message_id);
    const eventTime = dateLabel(turn?.timestamp);
    const disclosed = (event.disclosed_fact_ids || []).map((id) => factsById.get(id) || label(id));
    return `<li>
      <div><strong>${html(label(event.emotion) === "—" ? "Patient response" : label(event.emotion))}</strong>
      ${eventTime === "—" ? "" : `<time datetime="${html(turn.timestamp)}">${html(eventTime)}</time>`}</div>
      ${Number.isFinite(event.trust) ? `<p>Simulation trust ${event.trust.toFixed(2)}</p>` : ""}
      ${Number.isFinite(event.response_time_ms) ? `<p>Response time ${Math.round(event.response_time_ms)} ms</p>` : ""}
      ${disclosed.length ? `<p>Disclosed ${html(disclosed.join(", "))}</p>` : ""}
    </li>`;
  }).join("")}</ol>`;
}

function debriefDetails({ post_visit: outcome, spikes }) {
  if (spikes) {
    return `<p>${html(spikes.headline)}</p><p><strong>${html(spikes.total)} / ${html(spikes.max)}</strong> · ${html(spikes.source)} rubric</p>
      <ol class="teacher-observations">${spikes.steps.map(step => `<li><strong>${html(step.name)} · ${html(step.score)}/2</strong>
        ${step.evidence ? `<blockquote>${html(step.evidence)}</blockquote>` : ""}
        ${step.tip ? `<p>${html(step.tip)}</p>` : ""}</li>`).join("")}</ol>`;
  }
  if (outcome) {
    return `<p><strong>${html(outcome.grade)}</strong></p><p>${html(outcome.headline)}</p>
      <ul class="teacher-observations">${outcome.outcomes.map(item => `<li><strong>${html(item.task)} · ${html(label(item.status))}</strong>
        <p>${html(item.detail)}</p></li>`).join("")}</ul>`;
  }
  return '<p class="teacher-muted">No debrief is available for this consultation.</p>';
}

async function sessionReview(main, id) {
  const [session, data] = await Promise.all([api(reviewPath(id)), api(catalogue)]);
  const clinicalCase = data.cases.find((item) => item.id === session.case_id);
  const profile = clinicalCase?.profiles.find((item) => item.id === session.persona_id);
  const appearance = profile?.avatars.find((item) => item.id === session.avatar_id);
  main.innerHTML = `<a class="teacher-back" href="/teacher/sessions">${icon("arrow-right")} Consultations</a>
    ${heading(session.patient?.name || "Consultation", [session.specialty, session.condition].filter(Boolean).join(" · "), statusBadge(label(session.status), session.status === "active"))}
    <div class="teacher-detail-grid teacher-review-grid">
      <section class="teacher-panel teacher-padded">
        <h2>Conversation transcript</h2>
        ${session.transcript.length ? renderTranscript(session.transcript) : emptyState("No conversation recorded", "The transcript will appear after the interview starts.", "message-square")}
      </section>
      <div class="teacher-review-aside">
        <section class="teacher-panel teacher-padded">
          <h2>Consultation details</h2>
          <dl class="teacher-review-details">
            <div><dt>Clinical case</dt><dd>${html(session.case_title || "—")}</dd></div>
            ${session.diagnosis ? `<div><dt>Underlying diagnosis</dt><dd>${html(session.diagnosis)}</dd></div>` : ""}
            <div><dt>Assigned patient persona</dt><dd>${html(profile?.label || label(session.persona_id))}</dd></div>
            <div><dt>Avatar appearance</dt><dd>${html(appearance?.label || label(session.avatar_id))}</dd></div>
            <div><dt>Created</dt><dd>${html(dateLabel(session.created_at))}</dd></div>
            <div><dt>Duration</dt><dd>${session.duration_seconds == null ? "—" : html(duration(session.duration_seconds))}</dd></div>
            <div><dt>Visit</dt><dd>${session.visit === "results" ? "Results visit" : "History-taking"}</dd></div>
            ${session.completion_reason ? `<div><dt>Outcome</dt><dd>${session.completion_reason === "walkout" ? "Patient left" :
              session.completion_reason === "goodbye" ? "Conversation closed" : "Consultation ended"}</dd></div>` : ""}
            ${session.case_hash ? `<div><dt>Case version</dt><dd><code>${html(session.case_hash)}</code></dd></div>` : ""}
          </dl>
        </section>
        <section class="teacher-panel teacher-padded">
          <h2>Student reflection</h2>
          <h3>Clinical notes</h3><p class="teacher-review-text">${html(session.notes || "No clinical notes recorded.")}</p>
          <h3>Clinical impression</h3><p class="teacher-review-text">${html(session.impression || "No clinical impression recorded.")}</p>
        </section>
        <section class="teacher-panel teacher-padded">
          <h2>Patient behaviour and disclosures</h2>
          ${observationList(session, clinicalCase?.facts || [])}
        </section>
        ${session.status === "completed" && session.transcript.some(turn => turn.role === "doctor") ? `<section class="teacher-panel teacher-padded">
          <h2>${session.visit === "results" ? "SPIKES debrief" : "Post-visit outcome"}</h2>
          <button class="button secondary" type="button" id="teacher-debrief">Load debrief</button>
          <div id="teacher-debrief-result" class="teacher-debrief-result" aria-live="polite"></div>
        </section>` : ""}
        <section class="teacher-panel teacher-padded">
          <h2>Educator feedback</h2>
          ${session.status === "completed" ? `<form id="teacher-feedback">
            <label for="feedback-text">Feedback for the student</label>
            <textarea rows="4" id="feedback-text" name="feedback" maxlength="4000">${html(session.feedback || "")}</textarea>
            <button class="button primary" type="submit">Save feedback</button>
            <p class="teacher-notice" role="status"></p>
          </form>` : '<p class="teacher-muted">Feedback can be added after the consultation ends.</p>'}
        </section>
      </div>
    </div>`;
  main.querySelector("#teacher-debrief")?.addEventListener("click", async ({ currentTarget: button }) => {
    const result = main.querySelector("#teacher-debrief-result");
    button.disabled = true;
    try {
      result.innerHTML = debriefDetails(await api(reviewPath(id) + "/debrief"));
      button.hidden = true;
    } catch (error) {
      result.textContent = error.message;
      button.disabled = false;
    }
  });
  const form = main.querySelector("#teacher-feedback");
  if (!form) return;
  const notice = form.querySelector(".teacher-notice");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await api(reviewPath(id) + "/feedback", { method: "PATCH", body: { feedback: form.elements.feedback.value } });
      setNotice(notice, "Feedback saved.");
    } catch (error) {
      setNotice(notice, error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

export async function renderTeacher(root, path) {
  let authenticated = false;
  let main = shell(root, path, authenticated);
  try {
    authenticated = (await api("/auth")).educator;
    if (!authenticated) {
      signIn(main, path);
      return;
    }
    const next = educatorReturn();
    if (path === "/teacher" && next) {
      location.replace(next);
      return;
    }
    main = shell(root, path, authenticated);
    if (path === "/teacher") await overview(main);
    else if (path === "/teacher/cases") await caseLibrary(main);
    else if (path === "/teacher/assignments") await patientPools(main);
    else if (path === "/teacher/sessions") await consultations(main);
    else {
      const match = path.match(/^\/teacher\/(cases|sessions)\/([^/]+)$/);
      if (!match) throw new Error("This educator page could not be found.");
      const [, route, rawId] = match;
      await (route === "cases" ? caseDetail : sessionReview)(main, decodeURIComponent(rawId));
    }
  } catch (error) {
    if (error.status === 401 || error.status === 403) {
      main = shell(root, path, false);
      signIn(main, path);
    } else {
      main.innerHTML = `${heading("Unable to load this page", error.message)}
        <a class="button secondary" href="/teacher">Educator overview ${icon("arrow-right")}</a>`;
    }
  } finally {
    main.removeAttribute("aria-busy");
  }
}
