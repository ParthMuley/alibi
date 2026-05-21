"""
Registers a Photon webhook URL for inbound messages.
Usage: python register_webhook.py <public_url>
Example: python register_webhook.py https://abc123.ngrok-free.app

The signing secret returned is saved to ../.env as PHOTON_WEBHOOK_SECRET.
"""
import base64
import json
import os
import ssl
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from dotenv import load_dotenv, set_key

load_dotenv(Path(__file__).parent.parent / ".env")

PROJECT_ID = os.getenv("PHOTON_PROJECT_ID", "")
PROJECT_SECRET = os.getenv("PHOTON_PROJECT_SECRET", "")
BASE_URL = "https://spectrum.photon.codes"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
ENV_FILE = Path(__file__).parent.parent / ".env"

def main():
    if len(sys.argv) < 2:
        print("Usage: python register_webhook.py <public_url>")
        print("Example: python register_webhook.py https://abc123.ngrok-free.app")
        sys.exit(1)

    public_url = sys.argv[1].rstrip("/")
    webhook_url = f"{public_url}/photon-webhook"

    print(f"Registering webhook: {webhook_url}")

    auth = base64.b64encode(f"{PROJECT_ID}:{PROJECT_SECRET}".encode()).decode()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    body = json.dumps({"webhookUrl": webhook_url}).encode()
    req = urllib.request.Request(
        f"{BASE_URL}/projects/{PROJECT_ID}/webhooks/",
        data=body,
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": UA,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, context=ctx) as resp:
            data = json.loads(resp.read())
            print("Registered successfully:")
            print(json.dumps(data, indent=2))

            secret = data.get("signingSecret", data.get("signing_secret", ""))
            if secret:
                set_key(str(ENV_FILE), "PHOTON_WEBHOOK_SECRET", secret)
                print(f"\nSaved signing secret to .env as PHOTON_WEBHOOK_SECRET")
            else:
                print("\nNo signing secret in response — check the payload above")

    except urllib.error.HTTPError as e:
        body_text = e.read().decode()
        print(f"HTTP {e.code}: {body_text}")

if __name__ == "__main__":
    main()
