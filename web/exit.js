// Server-decided exit: cut the model off FIRST, then play the pre-generated exit line, then hard stop.
// The model never generates the exit. Pure logic so it can be tested in node.
function makeExitController({ cancelModel, muteRemote, showExitLine, playClip, hardStop, timer = setTimeout, capMs = 12000 }) {
  let started = false, done = false;
  const finish = () => { if (!done) { done = true; hardStop(); } };
  return {
    trigger() {
      if (started) return false;
      started = true;
      cancelModel();        // cancel any in-progress or pending model response, clear its output audio, mic off
      muteRemote();         // nothing the model still streams is heard
      showExitLine();       // the exit line is the patient's last bubble
      timer(finish, capMs); // a missing 'ended' event can never leave the consultation open
      let p;
      try { p = playClip(); } catch (_) { finish(); return true; }
      Promise.resolve(p).then(finish, finish);
      return true;
    },
    get started() { return started; },
    get done() { return done; },
  };
}
if (typeof module !== "undefined") module.exports = { makeExitController };
