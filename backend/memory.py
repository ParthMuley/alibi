import json
import logging
from typing import Optional

import redis.asyncio as aioredis

from backend.models import CheckIn, EmergencyContact, UserProfile

log = logging.getLogger(__name__)

_redis: aioredis.Redis | None = None
HISTORY_MAX = 10


def init(redis_client: aioredis.Redis) -> None:
    global _redis
    _redis = redis_client


def _user_key(phone: str) -> str:
    return f"user:{phone}"


def _checkin_key(phone: str) -> str:
    return f"checkin:{phone}"


def _history_key(phone: str) -> str:
    return f"history:{phone}"


async def get_profile(phone: str) -> Optional[UserProfile]:
    raw = await _redis.get(_user_key(phone))
    if not raw:
        return None
    return UserProfile(**json.loads(raw))


async def save_profile(profile: UserProfile) -> None:
    await _redis.set(_user_key(profile.phone), profile.model_dump_json())


async def get_or_create_profile(phone: str) -> UserProfile:
    profile = await get_profile(phone)
    if not profile:
        profile = UserProfile(phone=phone)
        await save_profile(profile)
    return profile


async def add_contact(phone: str, name: str, number: str) -> UserProfile:
    """Append a contact. If same number already exists, update name.
    Also registers the contact's phone in Photon so escalation messages can be delivered."""
    profile = await get_or_create_profile(phone)
    existing = {c.number: c for c in profile.emergency_contacts}
    if number in existing:
        existing[number].name = name
    else:
        priority = len(profile.emergency_contacts) + 1
        existing[number] = EmergencyContact(name=name, number=number, priority=priority)
    profile.emergency_contacts = sorted(existing.values(), key=lambda c: c.priority)
    await save_profile(profile)

    # Register contact in Photon so we can send them iMessages
    from backend.photon import ensure_contact_registered
    photon_id = await ensure_contact_registered(number)
    if photon_id and number in existing:
        existing[number].photon_user_id = photon_id
        profile.emergency_contacts = sorted(existing.values(), key=lambda c: c.priority)
        await save_profile(profile)

    return profile


async def get_contacts(phone: str) -> list[EmergencyContact]:
    profile = await get_profile(phone)
    if not profile:
        return []
    return profile.emergency_contacts


async def get_contact(phone: str) -> Optional[EmergencyContact]:
    contacts = await get_contacts(phone)
    return contacts[0] if contacts else None


async def save_checkin(checkin: CheckIn) -> None:
    await _redis.set(_checkin_key(checkin.user_phone), checkin.model_dump_json())


async def get_checkin(phone: str) -> Optional[CheckIn]:
    raw = await _redis.get(_checkin_key(phone))
    if not raw:
        return None
    return CheckIn(**json.loads(raw))


async def delete_checkin(phone: str) -> None:
    await _redis.delete(_checkin_key(phone))


async def record_history(phone: str, entry: str) -> None:
    key = _history_key(phone)
    await _redis.lpush(key, entry)
    await _redis.ltrim(key, 0, HISTORY_MAX - 1)


async def get_history(phone: str, count: int = 5) -> list[str]:
    return await _redis.lrange(_history_key(phone), 0, count - 1)
