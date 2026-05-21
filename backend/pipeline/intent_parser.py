import json
import logging
import os
from pathlib import Path
from typing import Any

from rocketride import RocketRideClient
from rocketride.schema import Question

log = logging.getLogger(__name__)

PIPE_PATH = str(Path(__file__).parent / "intent_parser.pipe")

# Singleton — started once at FastAPI startup, reused for every message
_client: RocketRideClient | None = None
_token: str | None = None

SYSTEM_INSTRUCTIONS = """You are Alibi's intent classifier. Analyze the user message and return ONLY valid JSON.

Classify into one of these intents:
- check_in: user wants to set up a safety check-in (e.g. "heading out, check me at 10pm", "going on a date, check on me at 11")
- register_contact: user is providing an emergency contact name and/or phone number
- safe_reply: user is checking in safely (e.g. "I'm good", "all clear", "I'm home", "safe")
- sos: user is EXPLICITLY requesting immediate alert/help using direct commands ONLY (e.g. "call me", "call Sarah now", "SOS", "send help", "alert them") — NOT general expressions of discomfort or wanting to leave
- unknown: anything else including expressions of discomfort, fear, distress, or wanting to leave — these are handled by tone analysis, not SOS

Extract these fields (null if not present):
- intent: one of the 5 above
- deadline: if check_in, the time mentioned as HH:MM in 24h format (e.g. "10pm" → "22:00"), or null
- contact_name: if register_contact, the contact's name, or null
- contact_number: if register_contact, the phone number (digits only, with country code), or null

Return ONLY this JSON structure, no explanation:
{"intent": "...", "deadline": "...", "contact_name": "...", "contact_number": "..."}"""

EXAMPLE_INPUT = "heading to a date, check me at 10pm"
EXAMPLE_OUTPUT = {"intent": "check_in", "deadline": "22:00", "contact_name": None, "contact_number": None}


async def start() -> None:
    global _client, _token
    _client = RocketRideClient()
    await _client.connect()
    # Terminate any existing instance so model changes in .pipe files are picked up
    try:
        old = await _client.use(filepath=PIPE_PATH, use_existing=True)
        await _client.terminate(old["token"])
    except Exception:
        pass
    result = await _client.use(filepath=PIPE_PATH, use_existing=False)
    _token = result["token"]
    log.info("Intent parser pipeline started (token: %s)", _token)


async def stop() -> None:
    global _client
    if _client:
        await _client.disconnect()
        _client = None


async def parse(message: str) -> dict[str, Any]:
    if not _client or not _token:
        raise RuntimeError("Intent parser not started")

    q = Question(expectJson=True)
    q.addInstruction("Role", SYSTEM_INSTRUCTIONS)
    q.addExample(EXAMPLE_INPUT, EXAMPLE_OUTPUT)
    q.addQuestion(message)

    try:
        response = await _client.chat(token=_token, question=q)
    except RuntimeError as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Intent parser rate limited — returning unknown")
            return {"intent": "unknown", "deadline": None, "contact_name": None, "contact_number": None}
        raise

    answers = response.get("answers", [])
    if not answers:
        return {"intent": "unknown", "deadline": None, "contact_name": None, "contact_number": None}

    raw = answers[0]
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        log.warning("Intent parser returned non-JSON: %s", raw)
        return {"intent": "unknown", "deadline": None, "contact_name": None, "contact_number": None}
