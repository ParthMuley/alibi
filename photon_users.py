"""
Fetches users from the Photon dashboard and prints their assigned iMessage numbers.
Run: python photon_users.py
"""
import base64
import json
import os
import ssl
import urllib.request
from dotenv import load_dotenv

load_dotenv()

PROJECT_ID = os.getenv("PHOTON_PROJECT_ID", "")
PROJECT_SECRET = os.getenv("PHOTON_PROJECT_SECRET", "")
BASE_URL = "https://spectrum.photon.codes"

def make_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
}

def api_get(path: str) -> dict:
    auth = base64.b64encode(f"{PROJECT_ID}:{PROJECT_SECRET}".encode()).decode()
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        headers={**HEADERS, "Authorization": f"Basic {auth}"},
    )
    with urllib.request.urlopen(req, context=make_ctx()) as resp:
        return json.loads(resp.read())

def try_paths(paths: list[str]) -> tuple[str, dict] | None:
    for path in paths:
        try:
            data = api_get(path)
            return path, data
        except urllib.error.HTTPError as e:
            print(f"  {path} -> HTTP {e.code}")
        except Exception as e:
            print(f"  {path} -> {e}")
    return None

def api_post(path: str, body: dict) -> dict:
    auth = base64.b64encode(f"{PROJECT_ID}:{PROJECT_SECRET}".encode()).decode()
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={**HEADERS, "Authorization": f"Basic {auth}"},
        method="POST",
    )
    with urllib.request.urlopen(req, context=make_ctx()) as resp:
        return json.loads(resp.read())


def print_user(u: dict) -> None:
    uid      = u.get("id", "?")
    name     = f"{u.get('firstName', '')} {u.get('lastName', '')}".strip() or "?"
    phone    = u.get("phoneNumber", u.get("phone", u.get("email", "?")))
    assigned = u.get("assignedPhoneNumber", u.get("assignedNumber", u.get("number", "?")))
    platform = u.get("type", u.get("platform", "shared"))
    redirect = u.get("redirectUrl", u.get("redirect_url", ""))
    redirect_gen = f"https://spectrum.photon.codes/users/{uid}/redirect"
    print(f"  Name     : {name}")
    print(f"  Phone    : {phone}  <- real iPhone number")
    print(f"  Assigned : {assigned}  <- Photon listens on this")
    print(f"  Platform : {platform}")
    print(f"  Redirect : {redirect or redirect_gen}  <- open on iPhone to start chat")
    print()


def main():
    print(f"Project ID : {PROJECT_ID}")
    print(f"API base   : {BASE_URL}")
    print()

    # --- Try GET /users ---
    print("Fetching existing users (GET /users)...")
    result = try_paths([f"/projects/{PROJECT_ID}/users", "/users", "/users?type=shared"])

    if result:
        path, data = result
        # Handle nested response: { succeed: true, data: { users: [...] } }
        if isinstance(data, dict):
            inner = data.get("data", data)
            if isinstance(inner, dict):
                data = inner
            users = data.get("users", data.get("data", [data] if data else []))
        else:
            users = data if isinstance(data, list) else []
        if users:
            print(f"Found {len(users)} user(s):")
            for u in users:
                print_user(u)
            return

    # --- GET failed; try creating the user to get their record ---
    phone_input = input("Enter your real phone number (e.g. +12065551234): ").strip()
    if not phone_input:
        print("No phone entered.")
        return

    print(f"\nCreating/fetching user for {phone_input}...")
    try:
        user = api_post("/users", {"type": "shared", "phone": phone_input})
        print("User record:")
        print_user(user)

        # Also try the redirect endpoint (public, no auth needed)
        uid = user.get("id")
        if uid:
            redirect_url = f"{BASE_URL}/users/{uid}/redirect"
            print(f"Redirect URL (open on iPhone): {redirect_url}")
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"HTTP {e.code}: {body}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
