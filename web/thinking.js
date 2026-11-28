// The avatar while he thinks (THINK -> CHECK -> SPEAK, vip/mind.py). Uses only the existing avatar SDK:
// gaze (clock.saccadeTarget), blink (clock.blinkStart), breath/sigh (triggerGesture), expressions (setExpression with
// EXPRESSION_PROTOTYPES mixes), micro-expressions, FACS overrides, phase badge. No new assets.
//
//   start()            the moment the doctor stops: generic thinking, before any model output
//   feeling(words)     as soon as "feeling" arrives: blend into a matching expression
//   release()          right before the first audio: gaze returns to the doctor
//   cancel()           the doctor speaks again while he thinks: back to attentive listening
//
// Persona flavour comes from the persona's own vector (anxiety, bluff, humour, verbosity), not from per-person rules.
// Nothing loops identically: timings and intensities are jittered and scale with how long the pause really is.

const rnd = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// words in "feeling" -> a family (used only to choose a face, never to decide what he says)
export const FAMILIES = [
  ["offended", /offend|angry|anger|annoy|insult|irritat|fed up|furious|cross|resent|indignan|disrespect|shut down|insulted|hostile/i],
  ["shocked", /shock|scare|afraid|frighten|alarm|panic|terrif|hit me|cold|stunned|dread|fear|startl/i],
  ["relieved", /relie|reassur|eased|better now|lighter|calmer/i],
  ["embarrassed", /embarrass|asham|awkward|sheepish|humiliat|exposed/i],
  ["sad", /sad|tear|upset|hurt|low|heavy|down|grief|lonely/i],
  ["unsure", /unsure|not sure|puzzl|confus|wonder|recall|remember|trying to|think|uncertain|hesitan|wary|cautious|guarded/i],
];
export function familyOf(feeling = "") {
  for (const [name, re] of FAMILIES) if (re.test(feeling)) return name;
  return "unsure";
}

export class Thinking {
  constructor(avatar, persona = {}, log = null) {
    this.av = avatar;
    this.p = { anxiety: 0.3, bluff: 0.4, humour: 0.4, verbosity: 0.4, ...persona };
    this.timers = [];
    this.t0 = 0;
    this.active = false;
    this.family = null;
    this.log = log || ((e) => { (window.__thinkingLog ||= []).push({ t: Math.round(performance.now()), ...e }); });
    // flavour from the vector: restless (anxious), contained (low verbosity + dry), composed (calm, polite)
    this.flavour = this.p.anxiety >= 0.6 ? "restless" : (this.p.bluff >= 0.6 && this.p.verbosity <= 0.35) ? "contained" : "composed";
  }

  _clock() { return this.av?.clock; }
  _at(ms, fn) { this.timers.push(setTimeout(() => { if (this.active) fn(); }, ms)); }
  _clear() { this.timers.forEach(clearTimeout); this.timers = []; }
  _gaze(x, y, hold = 900) {
    const c = this._clock(); if (!c) return;
    c.saccadeTarget = [clamp(x, -0.68, 0.68), clamp(y, -0.5, 0.5)];
    c.nextSaccadeAt = performance.now() + hold;
    this.log({ ev: "gaze", x: +x.toFixed(2), y: +y.toFixed(2) });
  }
  _blink(slow = false) {
    const c = this._clock(); if (!c) return;
    c.blinkStart = performance.now();
    this.log({ ev: slow ? "slow_blink" : "blink" });
    if (slow) this._at(160, () => { c.blinkStart = performance.now(); });          // a held, doubled blink reads slower
  }
  _breath(kind) { this.av?.triggerGesture?.("sigh"); this.log({ ev: kind }); }
  _expr(mix, intensity = 0.8, name = "") {
    this.av?.setExpression?.(mix, { intensity: clamp(intensity + rnd(-0.08, 0.08), 0.3, 1.4), impulses: false });
    this.log({ ev: "expression", mix: name || JSON.stringify(mix) });
  }

  start() {
    this._clear();
    this.active = true; this.t0 = performance.now(); this.family = null;
    this.av?.setPhase?.("thinking");
    // generic start, before any model output: gaze breaks away (up/side to recall), a small breath in, a slower blink
    const side = Math.random() < 0.5 ? -1 : 1;
    this._gaze(side * rnd(0.22, 0.36), rnd(0.08, 0.2), 700);
    this._breath("inhale");
    this._blink(this.flavour !== "restless");
    if (this.flavour === "restless") {                                       // Walter: quick eye movements, faster blinks
      this._at(260, () => this._gaze(-side * rnd(0.18, 0.3), rnd(-0.05, 0.12), 300));
      this._at(520, () => this._blink(false));
    }
    // a long pause grows into the full sequence (a short pause was only a glance)
    this._at(900, () => this._fuller());
  }

  feeling(words = "") {
    if (!this.active) return;
    const fam = familyOf(words);
    this.family = fam;
    const lag = performance.now() - this.t0;
    this.log({ ev: "feeling", words, family: fam, after_ms: Math.round(lag) });
    const flav = this.flavour;
    switch (fam) {
      case "shocked":                                                         // a brief freeze, eyes drop, swallow, lips press
        this._clock() && (this._clock().nextBlinkAt = performance.now() + 900);
        this._gaze(rnd(-0.1, 0.1), -rnd(0.18, 0.3), 1100);
        this._expr({ surprised: 0.5, anxious: 0.4 }, 0.8, "surprised+anxious");
        this._at(500, () => { this._expr({ guarded: 0.5, anxious: 0.3 }, 0.7, "guarded (lips press)"); this.av?.flashMicroExpression?.("suppressed_worry", 0.7, 360); this.log({ ev: "swallow" }); });
        break;
      case "offended":                                                        // brows lower, head pulls back, jaw tightens
        this._gaze(rnd(-0.06, 0.06), rnd(-0.04, 0.04), 1200);
        this._expr({ frustrated: 0.75, guarded: 0.3 }, 0.9, "frustrated+guarded (brows down, jaw)");
        this.av?.setFacsOverride?.({ pitch: 2.5, au23: 0.45, au17: 0.3 }); this.log({ ev: "head_back_jaw" });
        break;
      case "relieved":
        this._expr({ relieved: 0.8, attentive: 0.2 }, 0.8, "relieved");
        this._breath("exhale");
        break;
      case "embarrassed":                                                     // look down and away, faint flush
        this._gaze(-rnd(0.25, 0.38), -rnd(0.18, 0.28), 1400);
        this._expr({ ashamed: 0.7 }, 0.8, "ashamed (flush)");
        break;
      case "sad":
        this._gaze(-rnd(0.05, 0.15), -rnd(0.15, 0.25), 1300);
        this._expr({ tearful: 0.4, vulnerable: 0.4 }, 0.7, "tearful+vulnerable");
        break;
      default:                                                                // unsure / recalling: eyes up and to the side, a frown, a small tilt
        this._gaze((Math.random() < 0.5 ? -1 : 1) * rnd(0.22, 0.34), rnd(0.1, 0.22), 1000);
        this._expr({ puzzled: 0.55, thinking: 0.35 }, 0.7, "puzzled+thinking");
        this.av?.setFacsOverride?.({ roll: rnd(3, 6) }); this.log({ ev: "head_tilt" });
    }
    // persona flavour on top
    if (flav === "contained") this._at(rnd(350, 600), () => { this._gaze(-rnd(0.05, 0.14), -rnd(0.12, 0.2), 900); this._breath("slow_breath_out"); });   // Thomas
    if (flav === "restless" && fam !== "relieved") this._at(rnd(250, 450), () => { this._expr({ anxious: 0.5 }, 0.75, "anxious (lip bite)"); this._blink(false); });          // Walter
    if (flav === "composed") this._at(rnd(300, 500), () => { this.av?.setFacsOverride?.({ au12: 0.22, au6: 0 }); this.log({ ev: "polite_smile_no_eyes" }); this._gaze(-rnd(0.18, 0.26), rnd(0, 0.08), 800); }); // Grete
  }

  _fuller() {
    if (!this.active) return;
    this.log({ ev: "long_pause" });
    this._blink(true);
    if (this.family === null) this._expr({ thinking: 0.5 }, 0.6, "thinking");
    this._at(rnd(500, 800), () => this._gaze(rnd(-0.2, 0.2), rnd(-0.1, 0.15), 800));
  }

  release() {                                                                 // right before the first audio: back to the doctor
    if (!this.active) return;
    this.active = false; this._clear();
    this.av?.setFacsOverride?.(null);
    this._gaze(rnd(-0.04, 0.04), rnd(-0.03, 0.03), 1600);
    this.log({ ev: "release_to_doctor", after_ms: Math.round(performance.now() - this.t0) });
  }

  cancel() {                                                                  // the doctor spoke again: attentive, a small nod
    this.active = false; this._clear();
    this.av?.setFacsOverride?.(null);
    this.av?.setPhase?.("listening");
    this._gaze(rnd(-0.04, 0.04), 0, 1400);
    this.av?.setExpression?.("attentive", { impulses: false });
    this.log({ ev: "cancel_to_listening" });
  }
}
