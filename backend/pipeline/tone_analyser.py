import json
import logging
from pathlib import Path
from typing import Any

from rocketride import RocketRideClient
from rocketride.schema import Question

log = logging.getLogger(__name__)

PIPE_PATH = str(Path(__file__).parent / "tone_analyser.pipe")

_client: RocketRideClient | None = None
_token: str | None = None

SYSTEM_INSTRUCTIONS = """You are a safety AI that detects emotional distress in messages.

Analyze the message and return ONLY valid JSON. No explanation, no markdown.

Score distress from 0.0 (none) to 1.0 (severe). Set "flag" to true when score >= 0.55.

Distress signals to detect: fear, urgency, discomfort, feeling unsafe, wanting to leave, sensing danger, asking for help indirectly.

NOT distress: neutral updates, logistics, check-in confirmations, casual conversation.

Return exactly this JSON:
{"distress_score": 0.0, "flag": false, "signals": []}

Examples:
- "heading to the coffee shop" -> {"distress_score": 0.0, "flag": false, "signals": []}
- "he's acting kind of weird, I want to leave" -> {"distress_score": 0.75, "flag": true, "signals": ["discomfort", "wanting_to_leave"]}
- "this place feels off, I'm uncomfortable" -> {"distress_score": 0.65, "flag": true, "signals": ["discomfort", "unsafe_feeling"]}
- "I'm good, just checking in" -> {"distress_score": 0.0, "flag": false, "signals": []}
- "he won't let me go" -> {"distress_score": 0.95, "flag": true, "signals": ["danger", "trapped"]}"""


async def start() -> None:
    global _client, _token
    _client = RocketRideClient()
    await _client.connect()
    try:
        old = await _client.use(filepath=PIPE_PATH, use_existing=True)
        await _client.terminate(old["token"])
    except Exception:
        pass
    result = await _client.use(filepath=PIPE_PATH, use_existing=False)
    _token = result["token"]
    log.info("Tone analyser pipeline started (token: %s)", _token)


async def stop() -> None:
    global _client
    if _client:
        await _client.disconnect()
        _client = None


async def analyse(message: str) -> dict[str, Any]:
    if not _client or not _token:
        raise RuntimeError("Tone analyser not started")

    q = Question(expectJson=True)
    q.addInstruction("Role", SYSTEM_INSTRUCTIONS)
    q.addQuestion(message)

    try:
        response = await _client.chat(token=_token, question=q)
    except RuntimeError as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Tone analyser rate limited — returning safe default")
            return {"distress_score": 0.0, "flag": False, "signals": []}
        raise

    answers = response.get("answers", [])
    if not answers:
        return {"distress_score": 0.0, "flag": False, "signals": []}

    raw = answers[0]
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        log.warning("Tone analyser returned non-JSON: %s", raw)
        return {"distress_score": 0.0, "flag": False, "signals": []}
