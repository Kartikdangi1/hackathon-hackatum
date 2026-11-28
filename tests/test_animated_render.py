"""Pure-numpy parts of the tuned renderer (no Core ML, no model weights)."""
import pytest

np = pytest.importorskip("numpy")
from vip.animated.render import FastAvatar, blend_motion  # noqa: E402


def tone(sec, amp=0.3):
    t = np.arange(int(16000 * sec))
    return (amp * np.sin(t * 0.3)).astype(np.float32)


def test_pause_weights_close_the_mouth_only_in_real_pauses():
    wav = np.concatenate([tone(1.0), np.zeros(int(16000 * 0.8), np.float32), tone(1.0)])
    n = int(len(wav) / 640)
    w = FastAvatar.pause_weights(wav, n)
    assert w[:20].max() < 0.05 and w[-20:].max() < 0.05          # speaking: untouched
    assert w[25 + 8:25 + 14].min() > 0.9                        # the middle of the 0.8 s pause: fully closed
    short = np.concatenate([tone(1.0), np.zeros(int(16000 * 0.06), np.float32), tone(1.0)])   # a stop consonant, not a pause
    assert FastAvatar.pause_weights(short, int(len(short) / 640)).max() < 0.05


def test_blend_motion_interpolates_numeric_arrays_only():
    a = {"exp": np.zeros((1, 63), np.float32), "pitch": np.zeros((1, 66), np.float32), "tag": "x"}
    b = {"exp": np.ones((1, 63), np.float32), "pitch": np.ones((1, 66), np.float32), "tag": "y"}
    m = blend_motion(a, b, 0.25)
    assert np.allclose(m["exp"], 0.25) and m["tag"] == "x"
