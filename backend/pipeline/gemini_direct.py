"""
Direct Gemini API calls — bypasses RocketRide WebSocket overhead.
Used for production intent/tone/reply calls.
alibi_demo.pipe is kept as the visual RocketRide demo artefact.
"""
import json
import logging
import os
from typing import Any

import google.generativeai as genai

log = logging.getLogger(__name__)

_model_flash: genai.GenerativeModel | None = None
_model_lite: genai.GenerativeModel | None = None


def init() -> None:
    global _model_flash, _model_lite
    key = os.getenv("GEMINI_API_KEY", "")
    genai.configure(api_key=key)
    _model_flash = genai.GenerativeModel("gemini-2.5-flash-lite")
    _model_lite  = genai.GenerativeModel("gemini-2.5-flash-lite")
    log.info("Gemini direct client ready (gemini-2.5-flash-lite)")


async def parse_intent(message: str) -> dict[str, Any]:
    prompt = f"""You are Alibi's intent classifier. Return ONLY valid JSON.

Classify into: check_in, register_contact, safe_reply, sos (explicit commands like 'call me'/'SOS' ONLY), or unknown.
Extract: deadline (HH:MM 24h if check_in), contact_name, contact_number.

Message: "{message}"

Return ONLY: {{"intent": "...", "deadline": null, "contact_name": null, "contact_number": null}}"""

    try:
        response = _model_flash.generate_content(prompt)
        text = response.text.strip().strip("```json").strip("```").strip()
        return json.loads(text)
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Intent (Gemini direct) rate limited")
        else:
            log.warning("Intent parse error: %s", e)
        return {"intent": "unknown", "deadline": None, "contact_name": None, "contact_number": None}


async def analyse_tone(message: str) -> dict[str, Any]:
    prompt = f"""You are a safety AI detecting emotional distress. Return ONLY valid JSON.

Score 0.0-1.0. Flag true when >= 0.55.
Signals: fear, urgency, discomfort, unsafe_feeling, wanting_to_leave, danger, trapped.
NOT distress: neutral updates, logistics, safe check-ins.

Message: "{message}"

Return ONLY: {{"distress_score": 0.0, "flag": false, "signals": []}}"""

    try:
        response = _model_lite.generate_content(prompt)
        text = response.text.strip().strip("```json").strip("```").strip()
        return json.loads(text)
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Tone (Gemini direct) rate limited")
        else:
            log.warning("Tone analyse error: %s", e)
        return {"distress_score": 0.0, "flag": False, "signals": []}


async def generate_reply(
    user_message: str,
    intent: dict,
    distress: dict,
    user_name: str | None = None,
    contact_names: list[str] | None = None,
    checkin_active: bool = False,
) -> str | None:
    context = {
        "intent_analysis": intent,
        "distress_analysis": distress,
        "user_name": user_name or "the user",
        "emergency_contacts": contact_names or [],
        "active_checkin": checkin_active,
    }

    intent_label = context["intent_analysis"].get("intent", "unknown")
    deadline = context["intent_analysis"].get("deadline")
    distress_flag = context["distress_analysis"].get("flag", False)
    has_contacts = len(context["emergency_contacts"]) > 0

    prompt = f"""You are Alibi — a warm AI safety companion in iMessage.

Two AI pipelines have analysed the user's message and returned these results:
- Intent pipeline output: {json.dumps(context['intent_analysis'])}
- Tone/distress pipeline output: {json.dumps(context['distress_analysis'])}
- User context: name={context['user_name']}, contacts_saved={has_contacts}, active_checkin={context['active_checkin']}

Write a 1-2 sentence reply to: "{user_message}"

STRICT RULES based on the pipeline outputs above:
- intent={intent_label}, deadline={deadline}: if check_in AND has_contacts=True → confirm check-in warmly using the deadline time
- if check_in AND has_contacts=False → confirm check-in AND MUST ask 'Who should I contact if I don't hear back? Reply with their name and number'
- if distress flag={distress_flag} is True → acknowledge gently, mention 'reply call me' for instant alert
- if safe_reply → celebrate briefly that check-in is closed
- if register_contact → confirm contact was saved
- Never mention JSON, pipelines, or analysis. Sound human and caring."""

    try:
        response = _model_flash.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            log.warning("Reply (Gemini direct) rate limited — using template")
        else:
            log.warning("Reply generate error: %s", e)
        return None
