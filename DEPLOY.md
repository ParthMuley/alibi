# Alibi Deployment Guide

## Option A: Run locally (recommended for demo)

Both services connect *outbound* to Photon — no public URL needed.

### Terminal 1 — FastAPI
```bash
uvicorn backend.main:app --reload
```

### Terminal 2 — Spectrum
```bash
cd spectrum && npm run dev
```

Keep both terminals open during the demo.

---

## Option B: Cloud deployment via Railway

### Step 1: Upstash Redis (free)
1. Go to upstash.com → Create free Redis database
2. Copy the `REDIS_URL` (starts with `rediss://`)
3. Update `.env`: `REDIS_URL=rediss://...`

### Step 2: Deploy FastAPI to Railway
1. Push repo to GitHub
2. railway.app → New Project → Deploy from GitHub
3. Add environment variables from `.env`
4. **Note:** Set `ROCKETRIDE_URI` to your cloud RocketRide endpoint
   (Get from RocketRide extension settings → "Cloud Server URL")

### Step 3: Deploy Spectrum to Railway
1. Add a second Railway service pointing to the `spectrum/` directory
2. Set `BACKEND_URL` to the FastAPI Railway URL
3. Set all Photon env vars

---

## Finding your Photon iMessage number

1. Log in at photon.ai
2. Open project 4f8890a4-...
3. Go to Channels → iMessage
4. Note the handle shown (phone number or Apple ID)
5. **Text that handle** from your phone to test Alibi

## Environment variables needed

```env
ROCKETRIDE_URI=http://localhost:62260   # or cloud.rocketride.ai for deployment
ROCKETRIDE_APIKEY=...
ROCKETRIDE_GEMINI_KEY=...
PHOTON_PROJECT_ID=...
PHOTON_PROJECT_SECRET=...
GEMINI_API_KEY=...
REDIS_URL=redis://localhost:6379        # or Upstash URL
BACKEND_URL=http://localhost:8000
SPECTRUM_URL=http://localhost:3000
```
