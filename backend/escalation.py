import logging
import os

import httpx

from backend import memory
from backend.pipeline.reply_generator import generate_escalation

log = logging.getLogger(__name__)


async def send_outbound(to: str, body: str, platform: str = "imessage", photon_user_id: str | None = None) -> None:
    spectrum_url = os.getenv("SPECTRUM_URL", "http://localhost:3000")
    log.info("OUTBOUND -> %s: %s", to, body)
    payload = {"to": to, "body": body, "platform": platform}
    if photon_user_id:
        payload["photon_user_id"] = photon_user_id
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{spectrum_url}/send",
                json=payload,
                timeout=8,
            )
            if resp.status_code == 200:
                log.info("Delivered to %s via Spectrum", to)
            else:
                log.warning("Spectrum returned %s for %s — message logged above", resp.status_code, to)
    except Exception as e:
        log.warning("Spectrum outbound failed (%s) — reply logged above for demo", e)


async def escalate(user_phone: str) -> None:
    profile = await memory.get_profile(user_phone)
    checkin = await memory.get_checkin(user_phone)

    if not profile or not profile.emergency_contacts:
        log.warning("Escalation for %s but no contacts found", user_phone)
        return

    last_msg = checkin.last_message if checkin else None
    location = checkin.location if checkin else None

    # Broadcast to all contacts
    for contact in profile.emergency_contacts:
        alert = await generate_escalation(
            user_name=profile.name,
            contact_name=contact.name,
            last_message=last_msg,
            location=location,
        )
        await send_outbound(to=contact.number, body=alert, photon_user_id=contact.photon_user_id)
        log.info("Escalated to %s (%s)", contact.name, contact.number)

    # Record in history
    from datetime import datetime, timezone
    entry = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} - Escalated (last msg: {last_msg or 'none'})"
    await memory.record_history(user_phone, entry)
    await memory.delete_checkin(user_phone)
