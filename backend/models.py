from pydantic import BaseModel
from typing import List, Optional


class EmergencyContact(BaseModel):
    name: str
    number: str
    priority: int = 1
    photon_user_id: str | None = None  # Photon UUID for outbound iMessage delivery


class UserProfile(BaseModel):
    phone: str
    name: Optional[str] = None
    emergency_contacts: List[EmergencyContact] = []


class CheckIn(BaseModel):
    user_phone: str
    deadline_iso: str
    last_message: Optional[str] = None
    location: Optional[str] = None


class InboundMessage(BaseModel):
    sender: str
    body: str
    platform: str = "imessage"


class OutboundMessage(BaseModel):
    reply: str
