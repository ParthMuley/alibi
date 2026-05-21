"""
Generates AI-written Alibi replies using alibi_demo.pipe.
Receives intent JSON + distress JSON from the two analysis pipelines
and uses both as context so the reply is fully informed.
"""
import json
import logging
from pathlib import Path
from typing import Any

from rocketride import RocketRideClient
from rocketride.schema import Question

log = logging.getLogger(__name__)

# Production pipeline: single flash-lite LLM (separate quota from intent parser)
# alibi_demo.pipe is kept as the visual demo artefact only
PIPE_PATH = str(Path(__file__).parent / "reply.pipe")

_client: RocketRideClient | None = None
_token: str | None = None

ALIBI_PERSONA = """You are Alibi — a warm, calm AI safety companion that lives in iMessage.
Your job is to reply to a user's message based on two JSON analyses already performed:
  1. Intent analysis — what the user is trying to do
  2. Tone/distress analysis — how they are feeling

Rules:
- Keep replies to 1-2 short sentences. Never robotic or clinical.
- If distress is flagged (flag: true), acknowledge gently and offer 'reply call me' for instant alert.
- If check_in intent: confirm warmly and ask for emergency contact if none saved.
- If safe_reply intent: celebrate briefly and close the check-in.
- If register_contact intent: confirm the contact was saved.
- If sos intent: be direct and reassuring, confirm alert is being sent.
- Never mention the JSON or the pipeline. Sound human."""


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
    log.info("Reply generator pipeline started (token: %s)", _token)


async def stop() -> None:
    global _client
    if _client:
        await _client.disconnect()
        _client = None


async def generate_reply(
    user_message: str,
    intent: dict[str, Any],
    distress: dict[str, Any],
    user_name: str | None = None,
    contact_names: list[str] | None = None,
    checkin_active: bool = False,
) -> str | None:
    """
    Generate an Alibi reply using intent + distress JSON as context.
    Returns None if rate-limited so the decision engine can fall back to templates.
    """
    if not _client or not _token:
        return None

    context = {
        "intent_analysis": intent,
        "distress_analysis": distress,
        "user_name": user_name or "the user",
        "emergency_contacts": contact_names or [],
        "active_checkin": checkin_active,
    }

    try:
        q = Question()
        q.addInstruction("Role", ALIBI_PERSONA)
        q.addContext(json.dumps(context, ensure_ascii=False))
        q.addQuestion(user_message)

        response = await _client.chat(token=_token, question=q)
        answers = response.get("reply", [])
        if answers:
            raw = answers[0]
            return raw if isinstance(raw, str) else str(raw)
    except RuntimeError as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Reply generator rate limited — falling back to template")
            return None
        raise
    except Exception as e:
        log.warning("Reply generator error: %s — falling back to template", e)
        return None

    return None


async def generate_escalation(
    user_name: str | None,
    contact_name: str,
    last_message: str | None,
    location: str | None = None,
) -> str:
    """Generate an AI-written escalation alert for the emergency contact."""
    name = user_name or "your contact"
    context_parts = [f"{name} set up a safety check-in and has not responded by their deadline."]
    if last_message:
        context_parts.append(f'Their last message was: "{last_message}"')
    if location:
        context_parts.append(f"Last known location: {location}")

    if not _client or not _token:
        return _fallback_escalation(name, contact_name, last_message)

    try:
        q = Question()
        q.addInstruction(
            "Role",
            "You are Alibi, an AI safety app. Write a short urgent alert to an emergency contact. "
            "Be direct, warm, under 3 sentences. No emoji. Address the contact by name."
        )
        q.addContext(" ".join(context_parts))
        q.addQuestion(f"Write the alert message addressed to {contact_name}.")

        response = await _client.chat(token=_token, question=q)
        answers = response.get("reply", [])
        if answers:
            raw = answers[0]
            return raw if isinstance(raw, str) else str(raw)
    except Exception as e:
        log.warning("Reply generator failed for escalation: %s — using fallback", e)

    return _fallback_escalation(name, contact_name, last_message)


def _fallback_escalation(user_name: str, contact_name: str, last_message: str | None) -> str:
    msg = f"Hi {contact_name}, this is Alibi. {user_name} set up a safety check-in and hasn't responded by their deadline."
    if last_message:
        msg += f' Their last message was: "{last_message}"'
    msg += " Please try reaching them right away."
    return msg
