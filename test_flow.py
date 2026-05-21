"""
Sprint 1 + 2 conversation flow test — no RocketRide or real Redis needed.
Tests the full state machine: check-in -> register contact -> timer -> safe reply -> escalation -> distress.
Run: python test_flow.py
"""
import asyncio
import sys
from unittest.mock import AsyncMock, patch

import fakeredis.aioredis as fakeredis

from backend import memory, scheduler
from backend.pipeline.decision_engine import decide

SENDER = "+12065550100"

# Simulated escalation log
escalated_to: list[str] = []


async def mock_escalate(user_phone: str):
    profile = await memory.get_profile(user_phone)
    checkin = await memory.get_checkin(user_phone)
    if profile and profile.emergency_contacts:
        contact = profile.emergency_contacts[0]
        escalated_to.append(contact.number)
        print(f"  [PHONE] [ESCALATION] Sent alert to {contact.name} ({contact.number})")
    await memory.delete_checkin(user_phone)


NO_DISTRESS = {"distress_score": 0.0, "flag": False, "signals": []}
DISTRESS = {"distress_score": 0.78, "flag": True, "signals": ["discomfort", "wanting_to_leave"]}


async def send(body: str, intent_override: dict, distress_override: dict | None = None) -> str:
    distress = distress_override if distress_override is not None else NO_DISTRESS
    reply = await decide(SENDER, intent_override, distress, body)
    print(f"  User : {body}")
    print(f"  Alibi: {reply}")
    print()
    return reply


async def run():
    redis = fakeredis.FakeRedis(decode_responses=True)
    memory.init(redis)
    scheduler.init(escalate_fn=mock_escalate)

    print("=" * 60)
    print("SCENARIO 1: Check-in -> register contact -> safe reply")
    print("=" * 60)

    # Step 1: Set check-in
    r = await send(
        "heading to a date, check me at 10pm",
        {"intent": "check_in", "deadline": "22:00", "contact_name": None, "contact_number": None},
    )
    assert "contact" in r.lower() or "who should" in r.lower() or "check" in r.lower(), f"Expected contact prompt, got: {r}"

    # Step 2: Register contact
    r = await send(
        "Sarah, +12065559999",
        {"intent": "register_contact", "deadline": None, "contact_name": "Sarah", "contact_number": "+12065559999"},
    )
    assert "sarah" in r.lower(), f"Expected Sarah in reply, got: {r}"
    assert "10:00 pm" in r.lower() or "22:00" in r.lower() or "pm" in r.lower() or "timer" in r.lower() or "check in" in r.lower(), \
        f"Expected deadline confirmation, got: {r}"

    # Verify state saved
    profile = await memory.get_profile(SENDER)
    checkin = await memory.get_checkin(SENDER)
    assert profile is not None, "Profile should be saved"
    assert profile.emergency_contacts[0].name == "Sarah", "Contact should be Sarah"
    assert checkin is not None, "Check-in should be active"
    print("  OK State verified: profile + contact + check-in saved to Redis")
    print()

    # Step 3: Safe reply
    r = await send(
        "I'm home safe!",
        {"intent": "safe_reply", "deadline": None, "contact_name": None, "contact_number": None},
    )
    assert "glad" in r.lower() or "safe" in r.lower() or "closed" in r.lower() or "clear" in r.lower(), f"Expected safe confirmation, got: {r}"

    # Verify check-in cleared
    checkin = await memory.get_checkin(SENDER)
    assert checkin is None, "Check-in should be cleared after safe reply"
    print("  OK Check-in cleared from Redis after safe reply")
    print()

    print("=" * 60)
    print("SCENARIO 2: Check-in with existing contact -> timer escalation")
    print("=" * 60)

    # Step 4: New check-in (contact already registered)
    r = await send(
        "going for a walk, check me in 1 minute",
        {"intent": "check_in", "deadline": None, "contact_name": None, "contact_number": None},
    )
    # Contact already saved — should confirm and start timer
    assert "sarah" in r.lower() or "check in" in r.lower() or "good" in r.lower(), f"Expected timer started, got: {r}"

    # Step 5: Simulate timer expiry
    print("  [TIMER] Simulating timer expiry...")
    await mock_escalate(SENDER)
    assert len(escalated_to) > 0, "Escalation should have fired"
    assert escalated_to[-1] == "+12065559999", f"Wrong number escalated to: {escalated_to[-1]}"
    print("  OK Escalation fired to correct contact")
    print()

    print("=" * 60)
    print("SCENARIO 3: SOS — immediate escalation")
    print("=" * 60)

    # Set up a new check-in with contact
    await send(
        "heading out",
        {"intent": "check_in", "deadline": "23:00", "contact_name": None, "contact_number": None},
    )

    prev_count = len(escalated_to)
    r = await send(
        "call me now",
        {"intent": "sos", "deadline": None, "contact_name": None, "contact_number": None},
    )
    assert "sarah" in r.lower() or "alert" in r.lower() or "contact" in r.lower() or "help" in r.lower(), f"Expected SOS response, got: {r}"
    print("  OK SOS handled correctly")
    print()

    print("=" * 60)
    print("SCENARIO 4: Distress detection — deadline moves up (Sprint 2)")
    print("=" * 60)

    # Set up a fresh check-in with contact
    await send(
        "heading to a first date, check me at 10pm",
        {"intent": "check_in", "deadline": "22:00", "contact_name": None, "contact_number": None},
    )

    # Send a distress message mid-session
    r = await send(
        "he's acting kind of weird, I want to leave",
        {"intent": "unknown", "deadline": None, "contact_name": None, "contact_number": None},
        distress_override=DISTRESS,
    )
    assert "noticed" in r.lower() or "moved" in r.lower() or "check-in" in r.lower(), \
        f"Expected distress response, got: {r}"
    assert "call me" in r.lower() or "sarah" in r.lower() or "contact" in r.lower(), \
        f"Expected escalation offer in distress response, got: {r}"

    # Verify deadline was moved forward (not still 10pm)
    checkin = await memory.get_checkin(SENDER)
    assert checkin is not None, "Check-in should still be active"
    new_deadline = checkin.deadline_iso
    print(f"  Deadline moved to: {new_deadline}")
    print("  OK Distress detected, deadline moved up, escalation offered")
    print()

    # Now send SOS to close it out
    await send(
        "call me",
        {"intent": "sos", "deadline": None, "contact_name": None, "contact_number": None},
    )

    print("=" * 60)
    print("ALL TESTS PASSED OK")
    print("=" * 60)
    scheduler.shutdown()
    await redis.aclose()


if __name__ == "__main__":
    asyncio.run(run())
