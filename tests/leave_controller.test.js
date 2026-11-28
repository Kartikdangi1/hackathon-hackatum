const assert = require("assert");
const { makeLeaveController } = require("../web/leave.js");
function rig() {
  const timers = []; let stops = 0;
  const c = makeLeaveController({ hardStop: () => stops++, timer: (fn, ms) => timers.push({ fn, ms }) });
  return { c, stops: () => stops, fire: (ms) => timers.filter((t) => t.ms === ms).forEach((t) => t.fn()) };
}
// 1) model walked out itself while its exit line is still playing: stop only when the audio ends
let r = rig(); r.c.audio("output_audio_buffer.started"); r.c.leave(false);
assert.strictEqual(r.stops(), 0); r.c.audio("output_audio_buffer.stopped"); assert.strictEqual(r.stops(), 1);
// 2) exit line already finished when end_consultation arrives: stop after a short settle, not before
r = rig(); r.c.leave(false); assert.strictEqual(r.stops(), 0); r.fire(1200); assert.strictEqual(r.stops(), 1);
// 3) server-decided walk-out: earlier audio ending must NOT stop; the exit line's audio ending does
r = rig(); r.c.audio("output_audio_buffer.started"); r.c.leave(true);
r.c.audio("output_audio_buffer.stopped"); assert.strictEqual(r.stops(), 0, "old audio ended, exit line not yet spoken");
r.c.audio("output_audio_buffer.started"); r.c.audio("output_audio_buffer.stopped"); assert.strictEqual(r.stops(), 1);
// 4) a missing audio event can never keep him talking: the cap stops it
r = rig(); r.c.leave(true); r.fire(10000); assert.strictEqual(r.stops(), 1);
// 5) the stop fires exactly once, and the controller reports done
r.fire(10000); r.c.audio("output_audio_buffer.stopped"); assert.strictEqual(r.stops(), 1); assert.ok(r.c.done);
console.log("leave controller: ok");
