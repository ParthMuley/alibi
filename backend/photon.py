"""
Photon user registration helpers.
When a new emergency contact is added, register their phone in the Photon project
so we can send them escalation alerts via the shared iMessage pool.
"""
import base64
import json
import logging
import os
import ssl
import urllib.request

log = logging.getLogger(__name__)

BASE_URL = "https://spectrum.photon.codes"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def _ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _auth() -> str:
    pid = os.getenv("PHOTON_PROJECT_ID", "")
    psec = os.getenv("PHOTON_PROJECT_SECRET", "")
    return base64.b64encode(f"{pid}:{psec}".encode()).decode()


async def ensure_contact_registered(phone: str) -> str | None:
    """Returns Photon user UUID if registered successfully, None otherwise."""
    """
    Ensure a phone number is registered as a Photon user for this project.
    If already registered, returns True. If new, creates the record.
    Photon assigns a shared-pool number so we can send iMessages to them.
    """
    pid = os.getenv("PHOTON_PROJECT_ID", "")
    headers = {
        "Authorization": f"Basic {_auth()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": UA,
    }

    # Try to create the user (if already exists, Photon returns the existing record)
    body = json.dumps({"type": "shared", "phoneNumber": phone}).encode()
    req = urllib.request.Request(
        f"{BASE_URL}/projects/{pid}/users",
        data=body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, context=_ctx()) as resp:
            data = json.loads(resp.read())
            user = data.get("data", data) if isinstance(data, dict) else data
            user_id = user.get("id")
            assigned = user.get("assignedPhoneNumber", "?")
            log.info("Photon user ready for %s — ID: %s, assigned: %s", phone, user_id, assigned)
            return user_id
    except urllib.error.HTTPError as e:
        body_text = e.read().decode()
        # 409 = already exists — fetch existing record
        if e.code == 409:
            return await _get_existing_user_id(phone)
        log.warning("Photon user registration for %s: HTTP %s — %s", phone, e.code, body_text[:100])
        return None
    except Exception as e:
        log.warning("Photon user registration for %s failed: %s", phone, e)
        return None


async def _get_existing_user_id(phone: str) -> str | None:
    """Fetch existing Photon user ID by phone number."""
    pid = os.getenv("PHOTON_PROJECT_ID", "")
    headers = {"Authorization": f"Basic {_auth()}", "Accept": "application/json", "User-Agent": UA}
    req = urllib.request.Request(
        f"{BASE_URL}/projects/{pid}/users",
        headers=headers
    )
    try:
        with urllib.request.urlopen(req, context=_ctx()) as resp:
            data = json.loads(resp.read())
            users = data.get("data", {}).get("users", []) if isinstance(data, dict) else []
            for u in users:
                if u.get("phoneNumber") == phone:
                    return u.get("id")
    except Exception:
        pass
    return None
