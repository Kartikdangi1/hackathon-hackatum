// node tests/case_tree.test.mjs  -- the consultation tree model (web/case-tree.js): leak safety, growth, twigs, rewind, walk-out.
import assert from "node:assert/strict";
import { buildTreeModel, shortQ } from "../web/case-tree.js";

const facts = [
  { id: "cc", topic: "presenting complaint" }, { id: "rad", topic: "where the pain goes" },
  { id: "smk", topic: "smoking" }, { id: "fam", topic: "hidden worry" }, { id: "m1", topic: "medication" }, { id: "m2", topic: "medication" },
];
const base = { facts, said: {}, leaks: [], trust: 0.5 };
const SECRET = "20/day for 30 years";

// 1. locked = neutral label + count only; nothing from `said` or any value can appear
let m = buildTreeModel({ ...base, unlocked: new Set(), flow: [], said: { smk: { text: SECRET } } });
assert.equal(m.groups.length, 5);
assert.ok(m.groups.every((g) => g.state === "locked" && g.facts.length === 0));
assert.ok(!JSON.stringify(m).includes(SECRET), "locked topics must never carry wording");
assert.equal(m.groups.find((g) => g.label === "medication").total, 2);

// 2. a turn that unlocks a fact: group opens with the question and the patient's own wording
const flow1 = [{ question: "Do you smoke at all, or have you ever?", delta: 0.03, why: ["open question"], facts: ["smk"] }];
m = buildTreeModel({ ...base, unlocked: new Set(["smk"]), flow: flow1, said: { smk: { text: "A few a day, I suppose." } } });
const g = m.groups.find((x) => x.label === "smoking");
assert.equal(g.state, "open");
assert.equal(g.facts[0].say, "A few a day, I suppose.");
assert.match(g.facts[0].q, /^Do you smoke/);
assert.equal(m.cursor, "smoking");
assert.deepEqual(m.header, { got: 1, total: 6, trust: 0.5 });

// 3. trust-dropping turns split off a twig at the current trunk point: amber for jargon, red for judgement
const flow2 = [...flow1,
  { question: "Any dyspnoea or orthopnoea?", delta: -0.05, why: ["jargon"], facts: [] },
  { question: "You should have stopped years ago", delta: -0.08, why: ["judgement"], facts: [] }];
m = buildTreeModel({ ...base, unlocked: new Set(["smk"]), flow: flow2 });
const tw = m.groups.find((x) => x.label === "smoking").branches;
assert.equal(tw.length, 2);
assert.equal(tw[0].kind, "amber"); assert.equal(tw[0].label, "jargon, trust -0.05");
assert.equal(tw[1].kind, "red");

// 4. a trust gain without an unlock is a green twig; an unlock-only turn adds no twig
m = buildTreeModel({ ...base, unlocked: new Set(), flow: [{ question: "That sounds scary", delta: 0.06, why: ["empathy"], facts: [] }] });
assert.equal(m.start[0].kind, "up"); assert.equal(m.start[0].label, "empathy, trust +0.06");

// 5. rewind: the abandoned turns hang as faded ghosts where the new branch starts
m = buildTreeModel({ ...base, unlocked: new Set(["smk"]), flow: flow1,
  ghosts: [{ afterTurn: 1, turns: [{ question: "Why didn't you quit?", delta: -0.08, why: ["judgement"], facts: [] }] }] });
const gh = m.groups.find((x) => x.label === "smoking").branches;
assert.equal(gh.length, 1); assert.equal(gh[0].ghost, true); assert.equal(m.frozen, false);

// 6. walk-out: red "patient left" twig and the whole tree frozen
m = buildTreeModel({ ...base, unlocked: new Set(["smk"]), flow: [...flow1, { question: "Idiot", delta: -0.2, why: ["judgement"], facts: [], exit_action: "walkout" }] });
assert.equal(m.frozen, true);
assert.equal(m.groups.find((x) => x.label === "smoking").branches.at(-1).kind, "left");

// 7. leaks are flagged on the fact, and fresh facts never duplicate
m = buildTreeModel({ ...base, unlocked: new Set(["smk"]), leaks: ["smk"], flow: [...flow1, ...flow1] });
assert.equal(m.groups.find((x) => x.label === "smoking").facts.length, 1);
assert.equal(m.groups.find((x) => x.label === "smoking").facts[0].leaked, true);

assert.equal(shortQ("a ".repeat(60)).endsWith("…"), true);
console.log("case_tree: all checks passed");
