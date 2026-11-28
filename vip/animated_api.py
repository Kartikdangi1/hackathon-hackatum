"""Animated patient: WebSocket turn loop (mounted by vip/server.py).

  GET  /api/animated/status               which patients have a portrait, load state, idle loops, last clip timings
  GET  /api/animated/idle/<dir>/<n>.mp4   cached idle (listening/thinking) loops
  WS   /ws/animated                       one consultation: {type: say|cancel|reset|hello}

Single source of truth: the reply text, facts, trust and mood all come from `engine_api.engine_patient_turn` (the same
persona engine the text mode uses). This module only adds speech synthesis, an expression plan and pixels. Nothing here
writes or changes a patient line.

Wire format (server -> client): JSON events, plus binary messages
  b"A" + u16 turn + u16 phrase + wav bytes            the exact audio the student hears (also what drives the lips)
  b"F" + u16 turn + u16 phrase + u16 frame + jpeg     one video frame (25 fps timeline)
"""

from __future__ import annotations

import asyncio
import json
import struct
import threading
import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from vip import engine_api, prompts
from vip.animated import expression, tts
from vip.animated.service import CACHE, ROOT, SERVICE, available, portraits

router = APIRouter()
METRICS = ROOT / "logs" / "animated_metrics.jsonl"


@router.get("/api/animated/status")
async def status() -> dict:
    ps = portraits()
    return {"available": available() or SERVICE.avatar_factory is not None, "state": SERVICE.state, "error": SERVICE.error,
            "step": SERVICE.step, "setup_s": round(SERVICE.setup_s, 2), "last_clip": SERVICE.last_clip,
            "patients": {pid: {"label": v["label"], "portrait": f"/assets/personas/{v['dir']}/{v['portrait'].name}",
                               "idle": SERVICE.idle_urls(pid)} for pid, v in ps.items()}}


@router.get("/api/animated/idle/{d}/{name}.mp4")
async def idle_clip(d: str, name: str) -> FileResponse:
    p = CACHE / "idle" / d / f"{name}.mp4"
    if name not in expression.IDLE_CLIPS or "/" in d or ".." in d or not p.exists():
        raise HTTPException(404, "idle clip not rendered yet")
    return FileResponse(p, media_type="video/mp4", headers={"Cache-Control": "no-store"})


class Session:
    def __init__(self) -> None:
        self.tracker = expression.Tracker()
        self.cancel = threading.Event()
        self.task: asyncio.Task | None = None
        self.turn_id = 0

    def stop_current(self) -> None:
        self.cancel.set()
        if self.task and not self.task.done():
            self.task.cancel()


async def _send_json(ws: WebSocket, **kw) -> None:
    await ws.send_text(json.dumps(kw))


async def run_turn(ws: WebSocket, sess: Session, msg: dict, tid: int, cancel: threading.Event) -> None:
    t0 = time.perf_counter()
    patient = msg.get("patient", "anxious")
    case = msg.get("case", "chest_pain")
    M: dict = {"turn": tid}
    try:
        persona = prompts.persona("patients", patient)
        # 1) the persona engine: the only author of what the patient says and knows
        req = engine_api.TextTurn(case=case, patient=patient, history=msg.get("history", []), state=msg.get("state", {}))
        out = await engine_api.engine_patient_turn(req)
        M["engine_ms"] = round((time.perf_counter() - t0) * 1000)
        speech = (out.get("speech") or "").strip()
        av = out.get("avatar") or {}
        mood = (out.get("mood") or {}).get("name") if isinstance(out.get("mood"), dict) else None
        weights = sess.tracker.update(av.get("emotion_weights"), mood)
        phrases = expression.split_phrases(speech)
        est = max(1.5, len(speech.split()) / 2.6)
        plan = expression.plan(weights, est)
        await _send_json(ws, type="turn", id=tid, speech=speech, state=out.get("state"), fact_ids=out.get("fact_ids", []),
                         mood=out.get("mood"), trust=out.get("trust"), left=out.get("left", False), avatar=av,
                         plan=plan.public(), phrases=phrases, engine_ms=M["engine_ms"], problems=out.get("problems", []))
        if not phrases:
            await _send_json(ws, type="done", id=tid, metrics=M)
            return
        # 2) speech for every phrase in parallel (the first one is short on purpose), rendering strictly in order
        loop = asyncio.get_running_loop()
        synths = [asyncio.create_task(tts.synth(p, persona["voice"], persona.get("tts_instructions", ""), plan.voice_hint))
                  for p in phrases]
        have_video = SERVICE.state != "error"
        patient_ready = None
        if have_video and patient in portraits():
            try:
                patient_ready = await SERVICE.load(patient)
            except Exception as e:                                           # noqa: BLE001
                have_video = False
                await _send_json(ws, type="fallback", id=tid, reason=f"{type(e).__name__}: {e}")
        else:
            have_video = False
        phrase_metrics = []
        for k, task in enumerate(synths):
            wav, src = await task
            if k == 0:
                M["tts_first_ms"] = round((time.perf_counter() - t0) * 1000 - M["engine_ms"])
                M["tts_source"] = src
            x, sr = tts.wav_to_float(wav)
            x16 = tts.resample16k(x, sr)
            n_frames = int(-(-len(x16) * 25 // 16000))
            await _send_json(ws, type="phrase", id=tid, idx=k, text=phrases[k], dur=round(len(x) / sr, 3), n_frames=n_frames,
                             emotion=plan.emotion, intensity=round(plan.intensity, 2), video=have_video)
            await ws.send_bytes(b"A" + struct.pack(">HH", tid & 0xFFFF, k) + wav)
            if k == 0:
                M["audio_sent_ms"] = round((time.perf_counter() - t0) * 1000)
            if not have_video:
                continue
            q: asyncio.Queue = asyncio.Queue()
            gest = list(plan.gestures) if k == 0 else []
            gest += SERVICE.prosody_gestures(x16) if k == 0 else []

            def emit(i: int, jpg: bytes, _q=q, _k=k):
                loop.call_soon_threadsafe(_q.put_nowait, (_k, i, jpg))

            def work(_q=q, _x16=x16, _gest=gest):
                try:
                    return SERVICE.render_phrase(patient, _x16, plan, _gest, cancel, emit)
                finally:
                    loop.call_soon_threadsafe(_q.put_nowait, None)

            fut = loop.run_in_executor(SERVICE.pool, work)
            first = True
            while (item := await q.get()) is not None:
                _, i, jpg = item
                if first and k == 0:
                    M["first_frame_ms"] = round((time.perf_counter() - t0) * 1000)
                    first = False
                await ws.send_bytes(b"F" + struct.pack(">HHH", tid & 0xFFFF, k, i) + jpg)
            try:
                phrase_metrics.append(await fut)
            except Exception as e:                                           # noqa: BLE001 - audio already sent: degrade
                have_video = False
                await _send_json(ws, type="fallback", id=tid, reason=f"{type(e).__name__}: {e}")
        M["phrases"] = phrase_metrics
        M["total_ms"] = round((time.perf_counter() - t0) * 1000)
        await _send_json(ws, type="done", id=tid, metrics=M)
        _log(M, patient)
    except asyncio.CancelledError:
        raise
    except WebSocketDisconnect:
        return
    except Exception as e:                                                   # noqa: BLE001
        try:
            await _send_json(ws, type="error", id=tid, message=f"{type(e).__name__}: {e}")
        except Exception:                                                    # noqa: BLE001
            pass


def _log(m: dict, patient: str) -> None:
    try:
        METRICS.parent.mkdir(exist_ok=True)
        with METRICS.open("a") as f:
            f.write(json.dumps({"t": time.time(), "patient": patient, **m}) + "\n")
    except OSError:
        pass


@router.websocket("/ws/animated")
async def ws_animated(ws: WebSocket) -> None:
    await ws.accept()
    sess = Session()
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "hello":
                patient = msg.get("patient", "anxious")
                await _send_json(ws, type="status", **(await status()))
                if patient in portraits() and available():
                    # warm everything now, not on the first sentence: models, then the idle loops (neutral first)
                    async def warm(p=patient):
                        try:
                            await SERVICE.load(p)
                            await SERVICE.ensure_idle(p, ["neutral"])
                            await _send_json(ws, type="status", **(await status()))
                            await SERVICE.ensure_idle(p)
                            await _send_json(ws, type="status", **(await status()))
                        except Exception as e:                               # noqa: BLE001
                            await _send_json(ws, type="status", **(await status()))
                    asyncio.create_task(warm())
            elif kind == "say":
                sess.stop_current()
                sess.turn_id += 1
                sess.cancel = threading.Event()
                sess.task = asyncio.create_task(run_turn(ws, sess, msg, sess.turn_id, sess.cancel))
            elif kind == "cancel":
                sess.stop_current()
                await _send_json(ws, type="cancelled", id=sess.turn_id)
            elif kind == "reset":
                sess.stop_current()
                sess.tracker.reset()
    except WebSocketDisconnect:
        pass
    finally:
        sess.stop_current()
