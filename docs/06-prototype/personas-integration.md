# Persona engine V0 text bridge

Use a single `vip.personas.engine.Consultation` per encounter. The AI doctor and human interface call the same patient policy. The existing FastAPI/WebRTC prototype retains its current routes and request payloads. Its direct Realtime model session bypasses this engine. To use V0 with speech, pass the finalized transcript through the following bridge and synthesize the returned text in your audio layer.

```python
from datetime import datetime, timezone

from vip.personas import catalog
from vip.personas.engine import Consultation
from vip.personas.patient import Patient
from vip.personas.schemas import TurnInput

session = Consultation(Patient(catalog.cases().get("asthma"),
                               catalog.patients().get("anxious")))
turn = TurnInput(
    session_id=session.metadata.session_id,
    turn_id="student-001",
    timestamp=datetime.now(timezone.utc),
    doctor_utterance="When did this start?",
)
async for event in session.stream(turn):
    payload = event.model_dump(mode="json")
    if event.type == "speech":
        # Send payload["text"] and payload["delivery"] to your speech layer.
        ...
    else:
        # Acknowledge the turn and read payload["response"]["end_conversation"].
        ...
```

| Contract | Meaning |
| --- | --- |
| `TurnInput` | Version 1. Session and turn IDs, timezone-aware timestamp, finalized doctor utterance, optional arrays `audio` and `visual`. |
| `audio` | Timed observations such as speech rate, pauses, and interruptions. |
| `visual` | Timed observable head orientation, nods and facial movements. |
| `SpeechChunk` | Approved speakable clause and delivery hints. Concatenate chunk text in order with a space. The final event repeats the complete utterance for reconciliation. |
| `TurnCompleted` | Final `TurnResponse` with the full utterance, delivery, end status and elapsed timings. |
| `respond(turn)` | Await the same final response when only request/response transport is available. |

Audio and visual observations are accepted and recorded. V0 uses the text input for behaviour. Delivery includes relative speech rate, a pre-speech pause in milliseconds, voice style, expression, gaze and optional gesture. Apply the pause once at the start of the turn. The first chunk is ready after local routing or the hosted classifier completes. Raw model deltas do not enter the speech channel.

Keep the session object on the server. Serialize incoming turns in conversational order; the engine uses an async lock to apply a single state transition at a time. A retry with identical input and turn ID returns the committed result. A conflicting retry, foreign session ID or new turn after closure raises `SessionError`. Deduplicate already played chunks by turn ID and ordinal when reconnecting. New HTTP transport, session expiry, ASR, TTS and video signalling are bridge responsibilities. The V0 CLI and its in-process contract work independently of those integrations.

For hosted classification create a reusable `httpx.AsyncClient` and pass `ChatProvider(client)` to `Patient`. Release that client when the host shuts down. The V0 clinician-facing response includes only its text, delivery and lifecycle data. Keep raw trajectories server-side as they contain the actual dialogue and any supplied observations. The case catalog and reference keys belong in authoring or evaluation tooling.
