"""Warp-network worker process (CPU), so the GPU decoder of the previous batch can run in parallel in the parent.

Core ML predict holds the GIL, so a thread cannot overlap two predicts; a second process can. Protocol: pickle frames on
stdin/stdout. ("init", f_s) once; then ("warp", kp_s, kp_d) -> ("feat", array); None quits."""
import pickle
import sys

import numpy as np


def main(units: str) -> None:
    from ampixa_talkinghead import weights
    from ampixa_talkinghead.renderers import _CoreMLModel
    sin, sout = sys.stdin.buffer, sys.stdout.buffer
    warp = _CoreMLModel(weights.path("coreml/warp.mlpackage"), units)
    f_s = None
    pickle.dump(("ready", units), sout, protocol=pickle.HIGHEST_PROTOCOL)
    sout.flush()
    while True:
        try:
            msg = pickle.load(sin)
        except EOFError:
            return
        if msg is None:
            return
        if msg[0] == "init":
            f_s = msg[1]
            continue
        _, kp_s, kp_d = msg
        feeds = [{"f_s": f_s, "kp_s": kp_s[i:i + 1], "kp_d": kp_d[i:i + 1]} for i in range(len(kp_s))]
        feats = warp.predict(feeds)
        out = np.concatenate([next(iter(f.values())) for f in feats], 0)
        pickle.dump(("feat", out), sout, protocol=pickle.HIGHEST_PROTOCOL)
        sout.flush()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "CPU_ONLY")
