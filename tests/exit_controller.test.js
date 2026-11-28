const assert = require("assert");
const { makeExitController } = require("../web/exit.js");
const flush = () => new Promise((r) => setImmediate(r));
(async () => {
  // 1) order: cancel and mute BEFORE anything is played; hard stop only after the clip ended
  let log = [], resolveClip;
  let c = makeExitController({ cancelModel: () => log.push("cancel"), muteRemote: () => log.push("mute"), showExitLine: () => log.push("bubble"),
    playClip: () => { log.push("play"); return new Promise((r) => (resolveClip = r)); }, hardStop: () => log.push("stop"), timer: () => {} });
  assert.ok(c.trigger()); await flush();
  assert.deepStrictEqual(log, ["cancel", "mute", "bubble", "play"]);
  resolveClip(); await flush(); assert.deepStrictEqual(log, ["cancel", "mute", "bubble", "play", "stop"]); assert.ok(c.done);
  // 2) a second trigger does nothing; the stop fires once
  assert.strictEqual(c.trigger(), false); await flush(); assert.strictEqual(log.filter((x) => x === "stop").length, 1);
  // 3) a clip that fails to play still ends the consultation (never stuck open)
  log = []; c = makeExitController({ cancelModel() {}, muteRemote() {}, showExitLine() {}, playClip: () => Promise.reject(new Error("blocked")), hardStop: () => log.push("stop"), timer: () => {} });
  c.trigger(); await flush(); assert.deepStrictEqual(log, ["stop"]);
  // 4) a clip whose 'ended' never comes is cut by the cap
  log = []; let capFn; c = makeExitController({ cancelModel() {}, muteRemote() {}, showExitLine() {}, playClip: () => new Promise(() => {}), hardStop: () => log.push("stop"), timer: (fn) => (capFn = fn) });
  c.trigger(); await flush(); assert.deepStrictEqual(log, []); capFn(); assert.deepStrictEqual(log, ["stop"]);
  // 5) a synchronous throw in playClip also stops
  log = []; c = makeExitController({ cancelModel() {}, muteRemote() {}, showExitLine() {}, playClip: () => { throw new Error("x"); }, hardStop: () => log.push("stop"), timer: () => {} });
  c.trigger(); assert.deepStrictEqual(log, ["stop"]);
  console.log("exit controller: ok");
})();
