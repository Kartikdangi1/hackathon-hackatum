// Presenter spotlight tour for the student screen.
// F8 = next section, Shift+F8 = previous; F8 after the last section ends the tour, opens the patient chart
// and starts the video call.
// F8 types nothing and has no browser default (only while DevTools is paused), so it never interferes
// with the app. Order: patient video -> patient dropdown (opened) -> Nadia -> Emma -> patient chart -> doctor coach -> trust vector.
(() => {
  const STEPS = [
    { title: "Live patient video", sub: "3D avatar, real-time voice and lip-sync",
      target: () => document.querySelector("#avatar-card .avatar-stage-wrap") || document.getElementById("avatar-card"),
      zoom: 1.03 },
    { title: "Patient scenarios", sub: "Every available persona and case, one click away",
      target: () => document.getElementById("patient")?.closest(".field"), zoom: 1.03, dropdown: true },
    { title: "Another patient", sub: "Same engine, a different person",
      target: () => document.getElementById("patient")?.closest(".field"), zoom: 1.03, switchTo: "sceptical" },
    { title: "Switching to Emma", sub: "Same engine, a different person",
      target: () => document.getElementById("patient")?.closest(".field"), zoom: 1.03, switchTo: "overwhelmed", finalSwitch: true },
    { title: "Patient chart", sub: "Pre-visit record, like a real hospital chart",
      target: () => document.querySelector(".companion-card"), tab: "pane-ehr", zoom: 1.02 },
    { title: "Doctor coach", sub: "Locked secrets: each right question unlocks one",
      target: () => document.querySelector(".companion-card"), tab: "pane-coach", zoom: 1.02 },
    { title: "Patient trust vector", sub: "Rapport, safety and clarity, live on every question",
      target: () => document.querySelector(".trust-hud"), zoom: 1.0 },   // its card clips any scale-up
  ];

  const css = `
  .vip-spot { position: fixed; z-index: 9000; pointer-events: none; border-radius: 16px;
    box-shadow: 0 0 0 200vmax rgba(14, 24, 20, 0.80), 0 0 0 2px rgba(183, 222, 203, 0.95), 0 0 38px 6px rgba(120, 180, 155, 0.40);
    transition: top .55s cubic-bezier(.2,.8,.2,1), left .55s cubic-bezier(.2,.8,.2,1),
                width .55s cubic-bezier(.2,.8,.2,1), height .55s cubic-bezier(.2,.8,.2,1), opacity .35s ease; opacity: 0; }
  .vip-spot.on { opacity: 1; }
  .vip-spot::after { content: ""; position: absolute; inset: -6px; border-radius: 20px; border: 2px solid rgba(183,222,203,.55);
    animation: vipPulse 1.8s ease-out infinite; }
  @keyframes vipPulse { 0% { opacity: .9; transform: scale(1); } 100% { opacity: 0; transform: scale(1.06); } }
  .vip-cap { position: fixed; z-index: 9002; pointer-events: none; padding: 10px 16px; border-radius: 12px;
    background: rgba(24, 48, 40, 0.94); border: 1px solid rgba(183,222,203,.55); color: #f4fbf7;
    font: 600 15px/1.3 system-ui, sans-serif; box-shadow: 0 8px 30px rgba(0,0,0,.45);
    transition: top .55s cubic-bezier(.2,.8,.2,1), left .55s cubic-bezier(.2,.8,.2,1), opacity .35s ease; opacity: 0; }
  .vip-cap.on { opacity: 1; }
  .vip-cap small { display: block; font-weight: 400; font-size: 12.5px; color: #bfe0d0; margin-top: 2px; }
  .vip-cap .step { color: #b7decb; margin-right: 8px; }
  .vip-zoom { transition: transform .45s cubic-bezier(.2,.8,.2,1) !important; position: relative; z-index: 8999; }
  .vip-list { position: fixed; z-index: 9001; min-width: 260px; max-height: 46vh; overflow: auto; padding: 6px;
    background: rgba(255, 252, 250, 0.99); border: 1px solid rgba(35,77,64,.35); border-radius: 12px;
    box-shadow: 0 12px 34px rgba(0,0,0,.5); font: 14px/1.35 system-ui, sans-serif; opacity: 0; transform: translateY(-6px);
    transition: opacity .3s ease, transform .3s ease; }
  .vip-list.on { opacity: 1; transform: none; }
  .vip-list button { display: block; width: 100%; text-align: left; padding: 8px 12px; margin: 0; border: 0;
    border-radius: 8px; background: transparent; color: #202824; cursor: pointer; font: inherit; }
  .vip-list button:hover, .vip-list button.sel { background: #e5ede2; color: #234d40; font-weight: 600; }`;
  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  let i = -1, spot, cap, list, zoomed, token = 0;   // token: delayed steps of an old step never fire

  function el(cls) {
    const d = document.createElement("div");
    d.className = cls;
    document.body.appendChild(d);
    return d;
  }

  function closeList() {
    if (list) { list.remove(); list = null; }
  }

  function openList(sel) {
    closeList();
    list = el("vip-list");
    for (const o of sel.options) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = o.textContent;
      if (o.value === sel.value) b.classList.add("sel");
      b.onclick = () => {                       // a real selection: the app reacts as if picked normally
        sel.value = o.value;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        [...list.children].forEach((x) => x.classList.toggle("sel", x === b));
      };
      list.appendChild(b);
    }
    const r = sel.getBoundingClientRect();
    list.style.left = `${r.left}px`;
    list.style.top = `${r.bottom + 6}px`;
    list.style.minWidth = `${Math.max(260, r.width)}px`;
    requestAnimationFrame(() => list && list.classList.add("on"));
  }

  function unzoom() {
    if (zoomed) { zoomed.style.transform = ""; const z = zoomed; setTimeout(() => z.classList.remove("vip-zoom"), 460); zoomed = null; }
  }

  let lastPlace = null;                         // re-run on scroll: smooth scrolling moves the target after we measured
  function place(step, target, extra = null) {
    lastPlace = [step, target, extra];
    const pad = 10;
    let r = target.getBoundingClientRect();
    let top = r.top - pad, left = r.left - pad, right = r.right + pad, bottom = r.bottom + pad;
    if (extra) {                                 // e.g. the video after a patient switch
      const er = extra.getBoundingClientRect();
      top = Math.min(top, er.top - pad); left = Math.min(left, er.left - pad);
      right = Math.max(right, er.right + pad); bottom = Math.max(bottom, er.bottom + pad);
    }
    if (list) {                                  // the opened list is part of the highlighted area
      const lr = list.getBoundingClientRect();
      left = Math.min(left, lr.left - pad); right = Math.max(right, lr.right + pad); bottom = Math.max(bottom, lr.bottom + pad);
    }
    Object.assign(spot.style, { top: `${top}px`, left: `${left}px`, width: `${right - left}px`, height: `${bottom - top}px` });
    cap.innerHTML = `<span class="step">${i + 1}/${STEPS.length}</span>${step._cap || `${step.title}<small>${step.sub}</small>`}`;
    const capH = 58, below = bottom + 12 + capH < innerHeight;
    cap.style.left = `${Math.max(12, Math.min(left, innerWidth - 360))}px`;
    cap.style.top = `${below ? bottom + 12 : Math.max(12, top - capH - 12)}px`;
  }

  function show(n) {
    const step = STEPS[n];
    const target = step.target();
    if (!target) return;
    const my = ++token;
    lastPlace = null;                            // a scroll before the first place() must not redraw the old step
    step._cap = null;
    const later = (fn, ms) => setTimeout(() => { if (my === token) fn(); }, ms);
    unzoom();
    closeList();
    if (step.tab) document.querySelector(`.tab-btn[data-tab="${step.tab}"]`)?.click();
    if (!spot) { spot = el("vip-spot"); cap = el("vip-cap"); }
    target.scrollIntoView({ block: "center", behavior: "smooth" });
    target.classList.add("vip-zoom");
    requestAnimationFrame(() => { target.style.transform = `scale(${step.zoom || 1})`; });
    zoomed = target;
    if (step.dropdown) later(() => openList(document.getElementById("patient")), 250);
    if (step.switchTo) {
      // Live switch: for each stop (Nadia, then Emma) open the list, highlight the patient, select it, then move
      // the spotlight to the video so the audience sees that person's face and voice load.
      const sel = document.getElementById("patient");
      const stageEl = () => document.querySelector("#avatar-card .avatar-stage-wrap") || document.getElementById("avatar-card");
      const idxOf = (v) => [...sel.options].findIndex((o) => o.value === v);
      const capFor = (v, final) => {
        const o = sel.options[idxOf(v)];
        const m = /^([^,(]+)[,(]\s*(\d+)/.exec(o?.textContent || "");
        const who = m ? `${m[1].trim()}, ${m[2]}` : (o?.textContent || v);
        return final ? `Switched to ${who.split(" ")[0]}<small>New persona, voice and face, same engine</small>`
                     : `${who}<small>Every patient is a different person</small>`;
      };
      const stops = [step.switchTo].filter((v) => v && idxOf(v) >= 0);
      const STOP = 3800;                           // ms per pass-by stop: select, then ~2.5 s on the new face
      const hover = (idx) => {
        const b = list?.children[idx];
        if (!b) return;
        [...list.children].forEach((x) => x.classList.toggle("sel", x === b));
        b.scrollIntoView({ block: "nearest", behavior: "smooth" });
      };
      stops.forEach((v, k) => {
        const t = k * STOP, idx = idxOf(v), final = !!step.finalSwitch;
        later(() => {                              // back to the dropdown with the list open
          step._cap = null;
          if (zoomed && zoomed !== target) { unzoom(); target.classList.add("vip-zoom"); target.style.transform = `scale(${step.zoom || 1})`; zoomed = target; }
          if (!list) openList(sel);
          place(step, target);
        }, t + 10);
        later(() => hover(idx), t + 350);
        later(() => { if (sel.value !== v) list?.children[idx]?.click(); }, t + 900);
        later(() => {
          closeList();
          unzoom();
          const video = stageEl();
          video.classList.add("vip-zoom");
          video.style.transform = "scale(1.03)";
          zoomed = video;
          step._cap = capFor(v, final);
          place(step, video);
        }, t + 1500);
        later(() => place(step, stageEl()), t + 2300);
      });
      requestAnimationFrame(() => { spot.classList.add("on"); cap.classList.add("on"); });
      return;
    }
    // measure after scroll + zoom settle, then follow any late layout change
    const settle = () => place(step, target);
    later(settle, 60);
    later(settle, 480);
    later(settle, 700);
    later(settle, 1200);
    requestAnimationFrame(() => { spot.classList.add("on"); cap.classList.add("on"); });
  }

  function end() {
    token++;
    unzoom();
    closeList();
    if (spot) { spot.classList.remove("on"); cap.classList.remove("on"); }
    const s = spot, c = cap;
    setTimeout(() => { s?.remove(); c?.remove(); }, 380);
    spot = cap = null;
    i = -1;
    lastPlace = null;
  }

  // Final F8: close the tour, leave only the patient chart open on the right and start the video call.
  function finale() {
    end();
    document.querySelector('.tab-btn[data-tab="pane-ehr"]')?.click();
    const live = document.getElementById("live");
    if (live && /start/i.test(live.textContent)) setTimeout(() => live.click(), 400);
  }

  window.addEventListener("keydown", (e) => {
    if (e.key !== "F8") return;
    e.preventDefault();
    e.stopPropagation();
    if (e.shiftKey) {
      if (i <= 0) return end();
      i -= 1;
    } else {
      if (i >= STEPS.length - 1) return finale();
      i += 1;
    }
    show(i);
  }, true);

  window.addEventListener("resize", () => { if (i >= 0 && lastPlace) place(...lastPlace); });
  window.addEventListener("scroll", () => { if (i >= 0 && spot && lastPlace) place(...lastPlace); }, true);
  window.vipTour = { next: () => window.dispatchEvent(new KeyboardEvent("keydown", { key: "F8" })), end };
})();
