"""Reusable asynchronous structured text provider using the existing VIP configuration."""

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Protocol

import httpx

from vip.llm import KEYLESS, text_cfg


class InferenceError(RuntimeError):
    """The provider failed to supply a usable completion."""


@dataclass(frozen=True)
class Completion:
    data: dict
    generation_ms: float
    first_token_ms: float | None


class Provider(Protocol):
    model: str

    async def complete(
        self, system: str, messages: list[dict[str, str]], *, model: str | None = None,
        seed: int | None = None, max_tokens: int = 120, schema: dict | None = None,
    ) -> Completion: ...


class ChatProvider:
    def __init__(self, client: httpx.AsyncClient, *, model: str | None = None):
        config = text_cfg()
        if not config["key"] and config["provider"] not in KEYLESS:
            raise InferenceError("No text API credential configured. Use --offline for the deterministic demo.")
        self.client = client
        self.model = model or config["model"]
        self._openai = config["provider"] == "openai"
        self._url = config["base"] + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {config['key']}"} if config["key"] else {}

    async def complete(
        self, system: str, messages: list[dict[str, str]], *, model: str | None = None,
        seed: int | None = None, max_tokens: int = 120, schema: dict | None = None,
    ) -> Completion:
        body = {
            "model": model or self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "stream": True,
            "max_completion_tokens" if self._openai else "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if schema and self._openai:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "interview", "strict": True, "schema": schema},
            }
        if seed is not None and self._openai:
            body["seed"] = seed
        start = perf_counter()
        first = None
        chunks = []
        try:
            async with self.client.stream("POST", self._url, headers=self._headers, json=body) as reply:
                reply.raise_for_status()
                async for line in reply.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    event = json.loads(payload)
                    if event.get("error"):
                        raise InferenceError("Text provider reported a streaming error.")
                    choices = event.get("choices", [])
                    if not choices:
                        continue
                    content = choices[0].get("delta", {}).get("content")
                    if isinstance(content, str) and content:
                        if first is None:
                            first = (perf_counter() - start) * 1000
                        chunks.append(content)
            data = json.loads("".join(chunks))
            if not isinstance(data, dict):
                raise ValueError("expected an object")
        except httpx.HTTPStatusError as exc:
            raise InferenceError(f"Text provider returned HTTP {exc.response.status_code}.") from None
        except (httpx.HTTPError, ValueError, AttributeError, TypeError, KeyError, IndexError):
            raise InferenceError("Text provider failed or returned invalid structured output.") from None
        return Completion(data, (perf_counter() - start) * 1000, first)
