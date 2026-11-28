"""Run the pinned PatientsWithPersonality checkout through VIP's text backend."""

import asyncio
import importlib
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from copy import copy, deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import httpx

from vip.llm import KEYLESS, MAX_REPLY_TOKENS, text_cfg

from .provider import InferenceError


PWP_REVISION = "28fbac313ea95425c336462d5da9572cb4738bff"


@lru_cache(maxsize=1)
def _load_pwp(root: Path):
    module_file = root / "patient_simulator" / "patients" / "pwp.py"
    if not module_file.is_file():
        raise InferenceError("The external PWP checkout was not found at the configured path.")
    try:
        revision = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise InferenceError("Could not verify the external PWP checkout revision.") from None
    if revision != PWP_REVISION:
        raise InferenceError(f"The PWP checkout must be at revision {PWP_REVISION}.")
    sys.path.insert(0, str(root))
    try:
        module = importlib.import_module("patient_simulator.patients.pwp")
    except ImportError as exc:
        raise InferenceError(f"An external PWP import failed: {exc}") from None
    finally:
        sys.path.remove(str(root))
    if Path(module.__file__).resolve() != module_file.resolve():
        raise InferenceError("The loaded PWP module does not belong to the configured checkout.")
    return module


class PWPClient:
    """Translate upstream's plain and structured calls to OpenAI-compatible streaming."""

    def __init__(self, client: httpx.AsyncClient, *, model: str | None = None, seed: int | None = None):
        config = text_cfg()
        if not config["key"] and config["provider"] not in KEYLESS:
            raise InferenceError("No text API credential configured for PWP.")
        self.model = model or config["model"]
        self._client = client
        self._provider = config["provider"]
        self._url = config["base"] + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {config['key']}"} if config["key"] else {}
        self._seed = seed

    async def generate_response(
        self, prompt, system_instruction=None, outlines_class=None, sampling_kwargs=None,
    ) -> dict:
        messages = [{"role": "user", "content": prompt}] if isinstance(prompt, str) else list(prompt)
        if system_instruction:
            messages.insert(0, {"role": "system", "content": system_instruction})
        sampling = dict(sampling_kwargs or {})
        token_key = "max_completion_tokens" if self._provider == "openai" else "max_tokens"
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            token_key: sampling.pop("max_tokens", MAX_REPLY_TOKENS),
            **sampling,
        }
        if self._seed is not None and self._provider in {"openai", "openrouter", "ollama"}:
            body["seed"] = self._seed
        if outlines_class is not None:
            schema = outlines_class.model_json_schema()
            schema["additionalProperties"] = False
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": outlines_class.__name__, "strict": True, "schema": schema},
            }

        start = perf_counter()
        first = None
        chunks = []
        try:
            async with self._client.stream("POST", self._url, headers=self._headers, json=body) as reply:
                reply.raise_for_status()
                async for line in reply.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    event = json.loads(payload)
                    if event.get("error"):
                        raise InferenceError("The PWP text provider reported a streaming error.")
                    choices = event.get("choices")
                    if choices and (content := choices[0].get("delta", {}).get("content")):
                        if first is None:
                            first = (perf_counter() - start) * 1000
                        chunks.append(content)
            response = "".join(chunks)
            if not response.strip():
                raise InferenceError("The PWP text provider returned an empty completion.")
            if outlines_class is not None:
                response = outlines_class.model_validate_json(response)
        except httpx.HTTPStatusError as exc:
            raise InferenceError(f"The PWP text provider returned HTTP {exc.response.status_code}.") from None
        except (httpx.HTTPError, ValueError, AttributeError, TypeError, KeyError, IndexError):
            raise InferenceError("The PWP text provider failed or returned an invalid completion.") from None
        return {"response": response, "first_token_ms": first}


@dataclass(frozen=True)
class RuntimeCall:
    phase: str
    duration_ms: float
    first_token_ms: float | None


@dataclass(frozen=True)
class RuntimeTurn:
    text: str
    fields: tuple[str, ...]
    form: str
    initialization_ms: float
    classification_ms: float
    generation_ms: float
    first_token_ms: float | None
    calls: tuple[RuntimeCall, ...]
    authorized: dict[str, str]


class _TurnClient:
    def __init__(self, client):
        self._client = client
        self.phase = "initialization"
        self.calls = []

    async def generate_response(self, *args, **kwargs):
        start = perf_counter()
        result = await self._client.generate_response(*args, **kwargs)
        self.calls.append(RuntimeCall(self.phase, (perf_counter() - start) * 1000,
                                      result.get("first_token_ms")))
        return result


class ExternalPWP:
    """Session adapter around the original simulator.

    Guarded sessions use the explicitly public personal baseline for the latent role.
    Dynamic facts and any approved variants are supplied afresh on each guarded turn.
    """

    def __init__(self, root: Path, case: Mapping[str, str], traits: Sequence[int], client, *,
                 level: str = "B", register: str = "spoken", seed: int | None = None,
                 answer_form: float = 0.5):
        self._pwp = _load_pwp(Path(root).expanduser().resolve())
        self._client = client
        self._case = dict(case)
        for field in (*self._pwp.LEISURE_FIELDS, *self._pwp.MEDICAL_FIELDS, "chiefcomplaint"):
            self._case.setdefault(field, "Unknown")
        if len(traits) != 6 or any(type(trait) is not int or trait not in (1, 2, 3) for trait in traits):
            raise ValueError("PWP expects six HEXACO trait values in the range 1–3.")
        self._traits = dict(zip("hexaco", traits))
        self._level = level
        self._register = register
        self._answer_form = answer_form
        self._seed = seed
        self._patients = {}
        self._lock = asyncio.Lock()

    async def original(self, question: str) -> RuntimeTurn:
        """Run the original PWP implementation on a synthetic comparison case."""
        return await self._turn(question)

    async def guarded(
        self, question: str, *, allowed: Mapping[str, str],
        history: Sequence[Mapping[str, str]] = (), fuzzy: Mapping[str, str] | None = None,
        before_commit=None,
    ) -> RuntimeTurn:
        """Generate a candidate with the current allowlist and approved public history."""
        return await self._turn(question, allowed=dict(allowed), history=history, fuzzy=dict(fuzzy or {}),
                                before_commit=before_commit)

    def _working_patient(self, mode, client):
        previous = self._patients.get(mode)
        if previous is None:
            case = dict(self._case)
            if mode == "guarded":
                case = {field: value if field in self._pwp.PERSONAL_FIELDS else "Unknown"
                        for field, value in case.items()}
            patient = self._pwp.PatientsWithPersonality(
                case_description=case, llm=client, level=self._level,
                register=self._register, answer_form=self._answer_form, **self._traits,
            )
            if mode == "guarded" and self._seed is not None:
                patient._form_rng.seed(self._seed)
            return patient

        patient = copy(previous)
        patient.__dict__ = deepcopy({key: value for key, value in vars(previous).items()
                                      if key not in {"llm", "meta_llm"}})
        patient.llm = patient.meta_llm = client
        return patient

    def _restrict_patient(self, patient, allowed, fuzzy, history):
        patient.conversation_history = [dict(message) for message in history]
        dynamic_fields = (*self._pwp.LEISURE_FIELDS, *self._pwp.MEDICAL_FIELDS)
        patient.case_description = {field: value for field, value in allowed.items()
                                    if field not in dynamic_fields and value}
        for fields, grid in ((self._pwp.LEISURE_FIELDS, patient.leisure_info_grid),
                             (self._pwp.MEDICAL_FIELDS, patient.medical_info_grid)):
            for index, field in enumerate(fields):
                # Preserve upstream recall masks while replacing its three disclosure variants.
                grid[index] = [allowed.get(field, ""), fuzzy.get(field, ""), ""]

    async def _turn(self, question, *, allowed=None, history=(), fuzzy=None, before_commit=None):
        mode = "original" if allowed is None else "guarded"
        async with self._lock:
            client = _TurnClient(self._client)
            start = perf_counter()
            patient = self._working_patient(mode, client)
            try:
                await patient._ensure_initialized()
            except (ValueError, TypeError, KeyError):
                raise InferenceError("PWP could not initialize the patient.") from None
            initialization_ms = (perf_counter() - start) * 1000

            classify = patient._classify_relevant_fields
            classification_ms = 0.0
            generation_start = start
            if allowed is not None:
                self._restrict_patient(patient, allowed, fuzzy, history)

            async def measured_classification(utterance):
                nonlocal classification_ms, generation_start
                client.phase = "classification"
                original_case = patient.base_case_description
                if allowed is not None:
                    patient.base_case_description = allowed
                before = perf_counter()
                try:
                    fields = await classify(utterance)
                finally:
                    patient.base_case_description = original_case
                classification_ms = (perf_counter() - before) * 1000
                if allowed is not None:
                    patient.case_description = {field: value for field, value in patient.case_description.items()
                                                if field in allowed and value}
                client.phase = "generation"
                generation_start = perf_counter()
                return fields

            patient._classify_relevant_fields = measured_classification
            try:
                reply = await patient.get_response(question)
            except (ValueError, TypeError, KeyError, IndexError):
                raise InferenceError("PWP could not produce a usable patient turn.") from None
            finally:
                del patient._classify_relevant_fields
            generation_ms = (perf_counter() - generation_start) * 1000
            if not reply:
                raise InferenceError("PWP returned an empty patient turn.")
            fields = tuple(patient.last_relevant_fields)
            authorized = {}
            if allowed is not None:
                authorized = dict(patient.case_description)
                fields = tuple(authorized)
                # Only caller-approved transcript content is provided on the next turn.
                self._restrict_patient(patient, {}, {}, ())
            first = next((call.first_token_ms for call in client.calls if call.phase == "generation"), None)
            result = RuntimeTurn(reply, fields, patient.last_question_form, initialization_ms,
                                 classification_ms, generation_ms, first, tuple(client.calls), authorized)
            if before_commit is not None:
                await before_commit(result)
            self._patients[mode] = patient
            return result
