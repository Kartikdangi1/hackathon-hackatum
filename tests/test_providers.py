"""Text-provider switch (VIP_TEXT_PROVIDER): presets, keyless Ollama, JSON-mode fallback.

Runs offline against a tiny local stand-in for an OpenAI-compatible /chat/completions endpoint.
"""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from vip import llm

ENV = ("VIP_FAKE", "OPENAI_API_KEY", "VIP_TEXT_PROVIDER", "VIP_TEXT_API_KEY",
       "VIP_TEXT_BASE_URL", "VIP_TEXT_MODEL")


@pytest.fixture
def env(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


@pytest.fixture
def stub():
    """OpenAI-compatible stub. Rejects JSON mode with 400 when ``reject_json`` is set."""
    seen: list[dict] = []
    opts = {"reject_json": False, "reply": '{"speech": "Just a bit of tightness.", "fact_ids": ["cc_tight"]}'}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
            if opts["reject_json"] and "response_format" in body:
                self.send_response(400); self.end_headers(); return
            out = json.dumps({"choices": [{"message": {"content": opts["reply"]}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    yield {"url": f"http://127.0.0.1:{srv.server_port}/v1", "seen": seen, "opts": opts}
    srv.shutdown()


def test_presets_and_overrides(env):
    env.setenv("VIP_TEXT_PROVIDER", "groq")
    env.setenv("VIP_TEXT_API_KEY", "k")
    cfg = llm.text_cfg()
    assert cfg["base"] == "https://api.groq.com/openai/v1" and cfg["model"] and cfg["key"] == "k"
    env.setenv("VIP_TEXT_MODEL", "my-model")
    env.setenv("VIP_TEXT_BASE_URL", "http://x/v1/")
    assert llm.text_cfg()["model"] == "my-model" and llm.text_cfg()["base"] == "http://x/v1"
    env.delenv("VIP_TEXT_MODEL")
    env.setenv("VIP_TEXT_PROVIDER", "custom")
    with pytest.raises(ValueError):
        llm.text_cfg()                      # custom needs a model too
    env.setenv("VIP_TEXT_MODEL", "acme-chat")
    assert llm.text_cfg()["base"] == "http://x/v1"
    env.setenv("VIP_TEXT_PROVIDER", "nope")
    with pytest.raises(ValueError):
        llm.text_cfg()


def test_text_and_voice_backends_are_independent(env):
    assert llm.text_fake() and llm.fake()                      # nothing set: all offline
    env.setenv("VIP_TEXT_PROVIDER", "ollama")
    assert not llm.text_fake() and llm.fake()                  # Ollama needs no key; no OpenAI voice
    env.setenv("VIP_TEXT_PROVIDER", "gemini")
    assert llm.text_fake()                                     # keyed provider without a key
    env.setenv("OPENAI_API_KEY", "sk-test")
    assert not llm.fake() and llm.text_fake()                  # OpenAI key does not leak to gemini
    env.setenv("VIP_TEXT_PROVIDER", "openai")
    assert not llm.text_fake() and llm.text_cfg()["key"] == "sk-test"


def test_chat_goes_to_the_chosen_provider(env, stub):
    env.setenv("VIP_TEXT_PROVIDER", "groq")
    env.setenv("VIP_TEXT_API_KEY", "gsk-test")
    env.setenv("VIP_TEXT_BASE_URL", stub["url"])
    out = asyncio.run(llm.chat_json("sys", [{"role": "user", "content": "hi"}]))
    assert out == {"speech": "Just a bit of tightness.", "fact_ids": ["cc_tight"]}
    req = stub["seen"][0]
    assert req["path"] == "/v1/chat/completions" and req["auth"] == "Bearer gsk-test"
    assert req["body"]["model"] == llm.PROVIDERS["groq"][1]
    assert req["body"]["max_tokens"] == llm.MAX_REPLY_TOKENS          # cost cap is sent


def test_json_mode_rejected_falls_back_to_plain_and_parses_fences(env, stub):
    env.setenv("VIP_TEXT_PROVIDER", "ollama")
    env.setenv("VIP_TEXT_BASE_URL", stub["url"])
    stub["opts"]["reject_json"] = True
    stub["opts"]["reply"] = 'Sure:\n```json\n{"speech": "Monday.", "fact_ids": ["onset"]}\n```'
    out = asyncio.run(llm.chat_json("sys", [{"role": "user", "content": "when?"}]))
    assert out == {"speech": "Monday.", "fact_ids": ["onset"]}
    assert len(stub["seen"]) == 2 and "response_format" not in stub["seen"][1]["body"]


def test_parse_json_reply_falls_back_to_plain_speech():
    assert llm.parse_json_reply("I'd rather not say.") == {"speech": "I'd rather not say.", "fact_ids": []}


def test_openai_gets_max_completion_tokens(env, stub):
    env.setenv("OPENAI_API_KEY", "sk-test")
    env.setenv("VIP_TEXT_BASE_URL", stub["url"])
    asyncio.run(llm.chat_json("sys", [{"role": "user", "content": "hi"}], max_tokens=100))
    body = stub["seen"][0]["body"]
    assert body["max_completion_tokens"] == 100 and "max_tokens" not in body
