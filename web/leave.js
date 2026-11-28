// Hard stop for a walk-out: the connection closes only after the exit line's audio has finished playing,
// with a cap so a missing event can never leave the patient talking. Pure logic, tested in node.
function makeLeaveController({ hardStop, timer = setTimeout, capMs = 10000, settleMs = 1200 }) {
  let leaving = false, playing = false, expectExit = false, heardExit = false, done = false;
  const finish = () => { if (!done) { done = true; hardStop(); } };
  return {
    // expectExitLine: true when we are about to ask the model to speak the exit line (server-decided walk-out);
    // false when the exit line has already been spoken (not used now: only the server ends a consultation).
    leave(expectExitLine) {
      if (leaving) return;
      leaving = true; expectExit = !!expectExitLine;
      timer(finish, capMs);
      if (!expectExit && !playing) timer(finish, settleMs);
    },
    audio(type) {
      if (type === "output_audio_buffer.started") { playing = true; if (leaving && expectExit) heardExit = true; }
      if (type === "output_audio_buffer.stopped") { playing = false; if (leaving && (!expectExit || heardExit)) finish(); }
    },
    get leaving() { return leaving; },
    get done() { return done; },
  };
}
if (typeof module !== "undefined") module.exports = { makeLeaveController };
