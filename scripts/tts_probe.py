"""
Qwen TTS connection probe: tries endpoint x model x (with/without instructions),
prints every server event and the close code/reason, so we see WHY it drops.

  export DASHSCOPE_API_KEY="..."
  export QWEN_WORKSPACE_ID="..."      # from Model Studio (workspace dropdown / settings), optional
  python tts_probe.py
"""
import asyncio, base64, json, os, uuid
import websockets

KEY = os.environ["DASHSCOPE_API_KEY"]
WS_ID = os.getenv("QWEN_WORKSPACE_ID", "")
VOICE = os.getenv("QWEN_VOICE", "Cherry")  # Cherry appears in all official examples

URLS = ["wss://dashscope-intl.aliyuncs.com/api-ws/v1/realtime"]
if WS_ID:
    URLS.insert(0, f"wss://{WS_ID}.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/realtime")
MODELS = ["qwen3-tts-flash-realtime", "qwen3-tts-instruct-flash-realtime"]


async def ev(ws, e):
    await ws.send(json.dumps({"event_id": f"event_{uuid.uuid4().hex}", **e}))


async def probe(url, model, with_instr, minimal=False):
    tag = f"{url.split('//')[1].split('/')[0]} | {model} | instr={with_instr} | minimal={minimal}"
    headers = {"Authorization": f"Bearer {KEY}"}
    if WS_ID:
        headers["X-DashScope-WorkSpace"] = WS_ID
    audio_bytes = 0
    try:
        async with websockets.connect(f"{url}?model={model}", additional_headers=headers,
                                      max_size=None, open_timeout=10) as ws:
            async def reader():
                nonlocal audio_bytes
                async for raw in ws:
                    e = json.loads(raw)
                    t = e.get("type")
                    if t == "response.audio.delta":
                        audio_bytes += len(base64.b64decode(e["delta"]))
                    else:
                        print(f"    <- RAW: {raw[:600]}")   # full message, whatever its format
                    if t in ("session.finished", "error") or t is None:
                        return
            r = asyncio.create_task(reader())
            await asyncio.sleep(0.5)  # let session.created arrive
            if minimal:   # only what the official sample sends, no language_type
                session = {"mode": "server_commit", "voice": VOICE,
                           "response_format": "pcm", "sample_rate": 24000}
            else:
                session = {"mode": "server_commit", "voice": VOICE, "response_format": "pcm",
                           "sample_rate": 24000, "language_type": "English"}
            if with_instr:
                session["instructions"] = "Nervous middle-aged man, hesitant, slightly shaky voice."
            await ev(ws, {"type": "session.update", "session": session})
            await ev(ws, {"type": "input_text_buffer.append", "text": "Honestly, it's probably nothing."})
            await ev(ws, {"type": "input_text_buffer.commit"})
            await ev(ws, {"type": "session.finish"})
            await asyncio.wait_for(r, 15)
        result = f"OK, audio={audio_bytes} bytes" if audio_bytes else "connected but NO audio"
    except websockets.exceptions.ConnectionClosed as e:
        result = f"CLOSED code={e.rcvd.code if e.rcvd else None} reason={e.rcvd.reason if e.rcvd else None} audio={audio_bytes}"
    except Exception as e:
        result = f"FAILED {type(e).__name__}: {e}"
    print(f"==> {tag}: {result}\n")


async def main():
    print(f"websockets version: {websockets.__version__}\n")
    url = URLS[0]
    await probe(url, "qwen3-tts-flash-realtime", False, minimal=True)
    await probe(url, "qwen3-tts-flash-realtime", False)
    await probe(url, "qwen3-tts-instruct-flash-realtime", False, minimal=True)
    await probe(url, "qwen3-tts-instruct-flash-realtime", True)

asyncio.run(main())
