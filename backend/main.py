import asyncio
import hashlib
import hmac
import logging
import os
import time
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

from backend import memory, scheduler
from backend.escalation import escalate, send_outbound
from backend.models import InboundMessage, OutboundMessage
from backend.pipeline import intent_parser, tone_analyser, reply_generator
from backend.pipeline import gemini_direct
from backend.pipeline.decision_engine import decide

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Redis
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    redis_client = aioredis.from_url(redis_url, decode_responses=True)
    try:
        await redis_client.ping()
        log.info("Redis connected")
    except Exception as e:
        log.warning("Redis unavailable: %s", e)
    memory.init(redis_client)

    # Scheduler
    scheduler.init(escalate_fn=escalate)

    # Gemini direct client (for production intent/tone/reply calls)
    gemini_direct.init()

    # RocketRide pipelines — visual demo artefact (alibi_demo.pipe shown to judges)
    await asyncio.gather(
        intent_parser.start(),
        tone_analyser.start(),
        reply_generator.start(),
    )

    yield

    await asyncio.gather(
        intent_parser.stop(),
        tone_analyser.stop(),
        reply_generator.stop(),
    )
    scheduler.shutdown()
    await redis_client.aclose()


app = FastAPI(title="Alibi", lifespan=lifespan)


@app.post("/webhook", response_model=OutboundMessage)
async def webhook(msg: InboundMessage):
    log.info("[%s] %s: %s", msg.platform, msg.sender, msg.body)

    # Direct Gemini calls — fresh key, instant quota, parallel
    intent, distress = await asyncio.gather(
        gemini_direct.parse_intent(msg.body),
        gemini_direct.analyse_tone(msg.body),
    )

    log.info("Intent: %s | Distress: score=%.2f flag=%s",
             intent.get("intent"), distress.get("distress_score", 0), distress.get("flag"))

    reply = await decide(msg.sender, intent, distress, msg.body)
    return OutboundMessage(reply=reply)


@app.post("/photon-webhook")
async def photon_webhook(request: Request):
    """
    Receives inbound messages directly from Photon via HTTP webhook.
    More reliable than gRPC stream for initial setup.
    Register with: python spectrum/register_webhook.py <public_url>
    """
    raw = await request.body()
    signing_secret = os.getenv("PHOTON_WEBHOOK_SECRET", "")

    # Verify signature if secret is configured
    if signing_secret:
        sig = request.headers.get("X-Spectrum-Signature", "")
        ts  = request.headers.get("X-Spectrum-Timestamp", "")
        mac = hmac.HMAC(signing_secret.encode(), f"v0:{ts}:{raw.decode()}".encode(), hashlib.sha256)
        expected = "v0=" + mac.hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise HTTPException(status_code=401, detail="Invalid signature")
        if abs(time.time() - float(ts)) > 300:
            raise HTTPException(status_code=401, detail="Timestamp too old")

    payload = __import__("json").loads(raw)
    log.info("Photon webhook: %s", payload)

    # Extract sender + body from Photon webhook format:
    # { event, space, message: { sender: { id: phone }, content: { type, text } } }
    msg_obj  = payload.get("message", {})
    sender   = (msg_obj.get("sender") or {}).get("id", "unknown")
    content  = msg_obj.get("content", {})
    body     = content.get("text", "") if content.get("type") == "text" else ""
    platform = msg_obj.get("platform", "iMessage")

    if not body:
        return JSONResponse({"ok": True, "skipped": "non-text"})

    log.info("[photon-webhook] %s: %s", sender, body)

    intent, distress = await asyncio.gather(
        gemini_direct.parse_intent(body),
        gemini_direct.analyse_tone(body),
    )

    log.info("Intent: %s | Distress: %.2f flag=%s",
             intent.get("intent"), distress.get("distress_score", 0), distress.get("flag"))

    reply = await decide(sender, intent, distress, body)
    log.info("ALIBI REPLY -> %s: %s", sender, reply)

    await send_outbound(to=sender, body=reply, platform=platform)

    return JSONResponse({"ok": True})


@app.post("/analyze/intent")
async def analyze_intent(payload: dict):
    """Called by alibi_demo.pipe tool_http_request to get intent JSON."""
    msg = payload.get("message", "")
    result = await gemini_direct.parse_intent(msg)
    return JSONResponse(result)


@app.post("/analyze/tone")
async def analyze_tone(payload: dict):
    """Called by alibi_demo.pipe tool_http_request to get distress JSON."""
    msg = payload.get("message", "")
    result = await gemini_direct.analyse_tone(msg)
    return JSONResponse(result)


@app.post("/save-contact")
async def save_contact(payload: dict):
    """
    Called by alibi_demo.pipe via tool_http_request to persist emergency contact to Redis.
    Body: { "phone": "+1...", "contact_name": "Sarah", "contact_number": "+1..." }
    """
    phone = payload.get("phone")
    name  = payload.get("contact_name")
    number = payload.get("contact_number")
    if not all([phone, name, number]):
        return JSONResponse({"ok": False, "error": "phone, contact_name, contact_number required"}, status_code=400)
    await memory.add_contact(phone, name, number)
    log.info("Contact saved via demo pipe: %s -> %s (%s)", phone, name, number)
    return JSONResponse({"ok": True, "saved": {"name": name, "number": number}})


@app.get("/health")
async def health():
    return JSONResponse({"status": "ok"})
