// Consultation tree: the case fact ledger and the decision flowchart as ONE growing tree (Coach tab).
//
// Presentational only. Input is the per-turn state the page already keeps (flow nodes, unlocked fact ids, the patient's own
// wording per fact); nothing here talks to the engine. Leak safety by construction: a locked topic is only ever a neutral
// label plus a count, and an unlocked fact shows what the PATIENT SAID, never the case's internal value.
//
//   trunk  = topics (grey + lock until a fact in them is unlocked, then green with the question that opened it)
//   twigs  = turns that cost trust (amber/red by reason, greyed) or earned trust without opening a fact (green)
//   ghosts = the path abandoned by a Rewind, faded, hanging where the new branch starts
//   left   = the patient walked out: red twig "patient left", the whole tree frozen

const RED_WHY = ["judgement", "pressure"];
const EPS = 0.004;

export const shortQ = (q, n = 40) => {
  q = String(q || "").replace(/\s+/g, " ").trim();
  if (q.length <= n) return q;
  const cut = q.slice(0, n).replace(/\s+\S*$/, "");
  return (cut || q.slice(0, n)) + "…";
};

const sign = (d) => (d >= 0 ? "+" : "") + d.toFixed(2);

/** Pure model builder (tested in tests/case_tree.test.js). */
export function buildTreeModel({ facts = [], unlocked = new Set(), said = {}, flow = [], ghosts = [], leaks = [], trust = null, walkedOut = false }) {
  const groups = [];
  const byLabel = new Map();
  for (const f of facts) {
    let g = byLabel.get(f.topic);
    if (!g) { g = { key: f.topic, label: f.topic, ids: [], facts: [], branches: [] }; byLabel.set(f.topic, g); groups.push(g); }
    g.ids.push(f.id);
  }
  const groupOf = (id) => groups.find((g) => g.ids.includes(id));
  const start = [];                                   // twigs before anything was unlocked
  const seen = new Set();
  let cursor = null;
  let frozen = !!walkedOut;
  const twig = (t, ghost, idx, unlockedNow = false) => {
    const delta = t.delta || 0, why = (t.why || []).filter((w) => w !== "open question" || delta < -EPS);
    const q = shortQ(t.question);
    let tw = null;
    if (t.exit_action === "walkout") { tw = { kind: "left", label: "patient left", q, ghost }; if (!ghost) frozen = true; }
    else if (delta < -EPS) tw = { kind: why.some((w) => RED_WHY.includes(w)) ? "red" : "amber", label: `${why.join(", ") || "trust"}, trust ${sign(delta)}`, q, ghost };
    else if (delta > EPS && !ghost && !unlockedNow) tw = { kind: "up", label: `${why.join(", ") || "trust"}, trust ${sign(delta)}`, q, ghost };
    if (tw) { tw.key = `${ghost ? "g" : "t"}${idx}`; tw.warn = t.exit_action === "warn"; (cursor ? byLabel.get(cursor) : { branches: start }).branches.push(tw); }
  };
  const ghostAt = (i) => ghosts.filter((g) => g.afterTurn === i).forEach((g, gi) => g.turns.forEach((t, k) => twig(t, true, `${i}_${gi}_${k}`)));
  flow.forEach((t, i) => {
    ghostAt(i);
    const fresh = (t.facts || []).filter((id) => unlocked.has(id) && !seen.has(id));
    fresh.forEach((id) => {
      seen.add(id);
      const g = groupOf(id);
      if (g) { g.facts.push({ id, q: shortQ(t.question, 46), say: (said[id]?.text || "").slice(0, 150), leaked: leaks.includes(id) }); cursor = g.key; }
    });
    twig(t, false, i, fresh.length > 0);
  });
  ghostAt(flow.length);
  // facts unlocked but never matched to a flow node (e.g. restored state): still shown, without a question
  for (const id of unlocked) if (!seen.has(id)) { const g = groupOf(id); if (g) g.facts.push({ id, q: "", say: (said[id]?.text || "").slice(0, 150), leaked: leaks.includes(id) }); }
  for (const g of groups) { g.open = g.facts.length; g.total = g.ids.length; g.state = g.open ? "open" : "locked"; delete g.ids; }
  return { groups, start, frozen, header: { got: unlocked.size, total: facts.length, trust }, cursor };
}

/** DOM renderer: replaces the tree's children, marking what is new since the last render so it can animate in. */
export function renderTree(el, model) {
  const prev = el._prev || new Set();
  const now = new Set();
  const mk = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const isNew = (k) => { now.add(k); return !prev.has(k) && prev.size > 0; };

  const root = mk("div", "tree" + (model.frozen ? " frozen" : ""));
  const head = mk("div", "tree-head");
  head.append(mk("span", "", `Facts ${model.header.got}/${model.header.total}`),
    mk("span", "", model.header.trust != null ? `Trust ${Number(model.header.trust).toFixed(2)}` : "Trust –"));
  if (model.frozen) head.append(mk("span", "tree-left", "Patient left"));
  root.append(head);

  const addTwig = (parent, tw) => {
    const n = mk("div", `twig ${tw.kind}${tw.ghost ? " ghost" : ""}${isNew(tw.key) ? " grow" : ""}`);
    n.append(mk("div", "twig-label", (tw.ghost ? "↺ old path · " : "") + tw.label + (tw.warn ? " · ⚠ warning" : "")));
    if (tw.q) n.append(mk("div", "twig-q", tw.q));
    parent.append(n);
  };
  const trunk = mk("div", "trunk");
  model.start.forEach((tw) => addTwig(trunk, tw));
  for (const g of model.groups) {
    const gn = mk("div", `t-group ${g.state}${isNew("g:" + g.key + g.open) && g.open ? " grow" : ""}`);
    const h = mk("div", "t-head");
    h.append(mk("span", "t-dot", g.open ? "✓" : "🔒"), mk("b", "", g.label));
    if (g.total > 1) h.append(mk("span", "t-count", `${g.open}/${g.total}`));
    gn.append(h);
    for (const f of g.facts) {
      const fk = "f:" + f.id;
      const fn = mk("div", `t-fact${f.leaked ? " leaked" : ""}${isNew(fk) ? " grow" : ""}`);
      if (f.q) fn.append(mk("div", "t-q", "▸ " + f.q));
      if (f.say) fn.append(mk("div", "t-say", "“" + f.say + "”"));
      if (f.leaked) fn.append(mk("div", "t-leak", "said before it was earned"));
      gn.append(fn);
    }
    g.branches.forEach((tw) => addTwig(gn, tw));
    trunk.append(gn);
  }
  root.append(trunk);
  el._prev = now;
  el.replaceChildren(root);
}
