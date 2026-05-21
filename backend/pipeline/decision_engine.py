import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from backend import memory, scheduler
from backend.models import CheckIn
from backend.pipeline.gemini_direct import generate_reply

log = logging.getLogger(__name__)


def _deadline_to_iso(time_str: str | None) -> str:
    now = datetime.now(timezone.utc)
    if time_str:
        try:
            h, m = map(int, time_str.split(":"))
            deadline = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if deadline <= now:
                deadline += timedelta(days=1)
            return deadline.isoformat()
        except (ValueError, AttributeError):
            pass
    return (now + timedelta(hours=2)).isoformat()


def _fmt_time(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    return dt.strftime("%I:%M %p").lstrip("0")


def _contact_list(contacts: list) -> str:
    if not contacts:
        return "no contacts saved"
    if len(contacts) == 1:
        return contacts[0].name
    names = [c.name for c in contacts[:-1]]
    return f"{', '.join(names)} and {contacts[-1].name}"


async def _ai_reply(
    user_message: str,
    intent: dict,
    distress: dict,
    profile,
    checkin,
    fallback: str,
) -> str:
    """Try AI reply first; if rate-limited fall back to template string."""
    contact_names = [c.name for c in profile.emergency_contacts] if profile else []
    ai = await generate_reply(
        user_message=user_message,
        intent=intent,
        distress=distress,
        user_name=profile.name if profile else None,
        contact_names=contact_names,
        checkin_active=checkin is not None,
    )
    if ai:
        log.info("AI reply used")
        return ai
    log.info("Template fallback used")
    return fallback


async def decide(sender: str, intent: dict[str, Any], distress: dict[str, Any], current_message: str) -> str:
    profile = await memory.get_or_create_profile(sender)
    checkin = await memory.get_checkin(sender)
    action = intent.get("intent", "unknown")

    # --- Check-in history (no AI needed, just data) ---
    if action == "unknown" and any(w in current_message.lower() for w in ["history", "check-ins", "last 5", "show my", "past check"]):
        entries = await memory.get_history(sender, count=5)
        if not entries:
            return "No check-in history yet. Text me when you're heading somewhere and I'll keep you safe."
        lines = "\n".join(f"- {e}" for e in entries)
        return f"Your last {len(entries)} check-in(s):\n{lines}"

    # --- SOS: immediate escalation (safety-critical, use template) ---
    if action == "sos":
        if checkin and profile.emergency_contacts:
            names = _contact_list(profile.emergency_contacts)
            from backend.escalation import escalate
            await escalate(sender)
            return f"Alerting {names} right now. Stay safe."
        return "I want to help - reply with your emergency contact's name and number and I'll alert them immediately."

    # --- Safe reply: close active check-in ---
    if action == "safe_reply":
        if checkin:
            scheduler.cancel_checkin(sender)
            entry = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} - Closed safely"
            await memory.record_history(sender, entry)
            await memory.delete_checkin(sender)
            fallback = "So glad to hear it! Check-in closed. Stay safe out there."
            return await _ai_reply(current_message, intent, distress, profile, None, fallback)
        return "You're all clear - no active check-in to close. Text me anytime you need a check-in."

    # --- Register contact ---
    if action == "register_contact":
        contact_name = intent.get("contact_name")
        contact_number = intent.get("contact_number")
        if not contact_name or not contact_number:
            return "I need both a name and a phone number. Try: 'Sarah, +1 206 555 0192'"

        await memory.add_contact(sender, contact_name, contact_number)
        profile = await memory.get_profile(sender)
        contacts = profile.emergency_contacts
        count = len(contacts)

        if checkin:
            deadline_str = _fmt_time(checkin.deadline_iso)
            scheduler.schedule_checkin(sender, checkin.deadline_iso)
            names = _contact_list(contacts)
            fallback = (
                f"Saved. {names} will hear from me if you don't check in by {deadline_str}. "
                f"Anyone else to add? Or reply 'I'm good' anytime to close this out."
            )
            return await _ai_reply(current_message, intent, distress, profile, checkin, fallback)

        fallback = f"Got it, saved {contact_name} as your emergency contact. Anyone else to add?" if count == 1 \
            else f"Added {contact_name} as contact #{count}. You now have {_contact_list(contacts)} saved."
        return await _ai_reply(current_message, intent, distress, profile, checkin, fallback)

    # --- New check-in ---
    if action == "check_in":
        deadline_iso = _deadline_to_iso(intent.get("deadline"))
        deadline_str = _fmt_time(deadline_iso)

        checkin = CheckIn(user_phone=sender, deadline_iso=deadline_iso, last_message=None)
        await memory.save_checkin(checkin)

        entry = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} - Check-in set for {deadline_str}"
        await memory.record_history(sender, entry)

        contacts = profile.emergency_contacts
        if contacts:
            names = _contact_list(contacts)
            scheduler.schedule_checkin(sender, deadline_iso)
            fallback = (
                f"Got it! I'll check in at {deadline_str}. "
                f"{names} will hear from me if you don't respond. "
                f"Reply 'I'm good' to close this out early, or 'call me' for instant alert."
            )
            # AI reply warm-ups the confirm message when contact is already saved
            return await _ai_reply(current_message, intent, distress, profile, checkin, fallback)
        else:
            # Must ask for contact — use template directly so the question is never omitted
            return (
                f"Got it! I'll check in at {deadline_str}. "
                f"Who should I contact if I don't hear back? Reply with their name and number."
            )

    # --- Distress detected on active check-in (the wow moment) ---
    if distress.get("flag") and checkin and action == "unknown":
        new_deadline = datetime.now(timezone.utc) + timedelta(minutes=12)
        new_deadline_iso = new_deadline.isoformat()
        new_deadline_str = _fmt_time(new_deadline_iso)

        checkin.last_message = current_message
        checkin.deadline_iso = new_deadline_iso
        await memory.save_checkin(checkin)
        scheduler.schedule_checkin(sender, new_deadline_iso)

        names = _contact_list(profile.emergency_contacts) if profile.emergency_contacts else "your contact"
        fallback = (
            f"Hey, I noticed that. I've moved your check-in up to {new_deadline_str}. "
            f"Reply 'call me' to alert {names} right now."
        )
        # AI reply is especially valuable here — distress + intent context makes it much warmer
        return await _ai_reply(current_message, intent, distress, profile, checkin, fallback)

    # --- Unknown message during active check-in: update last_message ---
    if checkin:
        checkin.last_message = current_message
        await memory.save_checkin(checkin)

    return (
        "Hey! Text me something like 'heading out, check me at 10pm' to set up a safety check-in. "
        "I'll alert your emergency contact if you don't respond. "
        "You can also say 'show my check-ins' to see your history."
    )
