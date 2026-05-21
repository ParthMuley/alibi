"""
Sprint 0 connectivity check.
Run: python check.py
Verifies: RocketRide server, Redis, and FastAPI echo endpoint.
"""
import asyncio
import os
import sys

import httpx
import redis.asyncio as aioredis
from dotenv import load_dotenv
from rocketride import RocketRideClient

load_dotenv()


async def check_rocketride() -> bool:
    print("Checking RocketRide...", end=" ")
    try:
        client = RocketRideClient()
        await client.connect()
        await client.ping()
        await client.disconnect()
        print("OK")
        return True
    except Exception as e:
        print(f"FAIL ({e})")
        return False


async def check_redis() -> bool:
    print("Checking Redis...", end=" ")
    url = os.getenv("REDIS_URL", "redis://localhost:6379")
    try:
        r = aioredis.from_url(url, decode_responses=True)
        await r.ping()
        await r.aclose()
        print("OK")
        return True
    except Exception as e:
        print(f"FAIL ({e})")
        return False


async def check_backend() -> bool:
    print("Checking FastAPI /webhook echo...", end=" ")
    url = os.getenv("BACKEND_URL", "http://localhost:8000")
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{url}/webhook",
                json={"sender": "+10000000000", "body": "ping", "platform": "imessage"},
                timeout=5,
            )
            r.raise_for_status()
            reply = r.json().get("reply", "")
            assert "ping" in reply, f"Unexpected reply: {reply}"
        print("OK")
        return True
    except Exception as e:
        print(f"FAIL ({e})")
        return False


async def main():
    results = await asyncio.gather(
        check_rocketride(),
        check_redis(),
        check_backend(),
    )
    all_ok = all(results)
    print()
    print("All checks passed!" if all_ok else "Some checks failed — see above.")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
