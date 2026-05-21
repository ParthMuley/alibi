# 🛡️ Alibi — Build Plan
> AI-powered personal safety check-in agent via iMessage + WhatsApp  
> HackWithSeattle 2026 | Solo | Parth Muley | Demo: May 23, 2026

---

## 🧠 What We're Building

**Alibi** is a conversational AI safety agent that lives in your messaging apps. Before entering a potentially unsafe situation — a late-night walk, a first date, a solo trip — you text Alibi. It remembers who you are, sets a check-in timer, monitors your messages for distress signals, and automatically alerts your emergency contacts if something seems wrong.

No app to download. No commands to memorize. Just a natural conversation that could save someone's life.

---

## 🎯 Core Problem

Vulnerable individuals — women walking alone, people on first dates, solo travelers, elderly people — have no lightweight, always-available safety net. Existing solutions require dedicated apps, active GPS sharing, or manual SOS triggers. Alibi works where people already are: **in their texts**.

---

## ✨ Full Feature Set

### MVP (Must ship)
- [ ] **Check-in flow** — User texts "heading in, check me at 10pm" → Alibi confirms and sets timer
- [ ] **Timer + escalation** — If no response by deadline → alert emergency contact automatically
- [ ] **Emergency contact registration** — User sets contact name + number via conversation
- [ ] **iMessage delivery** — Via Photon Spectrum (targets Photon Prize)
- [ ] **WhatsApp delivery** — Via Photon Spectrum as secondary platform

### Core AI Layer (Must ship)
- [ ] **Intent parser** — NLP to understand natural language (no rigid commands required)
- [ ] **Tone analyser** — Detects distress signals in messages even before timer expires
- [ ] **Memory across sessions** — Remembers name, emergency contacts, past check-ins via Redis

### Full Vision (Ship if time allows)
- [ ] **Multi-contact support** — Register multiple emergency contacts with priority order
- [ ] **Location context** — User can share a location pin; included in escalation alert
- [ ] **Follow-up check-ins** — Alibi proactively asks "how are you?" after a session closes safely
- [ ] **Check-in history** — User can ask "show my last 5 check-ins"
- [ ] **Smart escalation message** — AI-generated alert to contact includes last known context + location

---

## 🏗️ Architecture Overview

```
User (iMessage / WhatsApp)
        │
        ▼
Photon Spectrum (Node.js — ~30 lines)
  iMessage provider + WhatsApp provider
        │
        │  HTTP POST /webhook
        ▼
Python FastAPI Backend
        │
   ┌────┴─────────────────────┐
   │     RocketRide Pipeline   │
   │  ┌─────────────────────┐ │
   │  │  1. Intent Parser   │ │  ← What is the user trying to do?
   │  │  2. Tone Analyser   │ │  ← Is the user distressed?
   │  │  3. Memory Lookup   │ │  ← Who is this user? What's their context?
   │  └────────┬────────────┘ │
   │           │               │
   │  ┌────────▼────────────┐ │
   │  │  Decision Engine    │ │  ← confirm / follow-up / escalate
   │  └────────┬────────────┘ │
   └───────────┼──────────────┘
               │
       ┌───────┴──────────┐
       ▼                  ▼
 Reply to user     Escalate to
 via Photon        emergency contact
                   via Photon
               │
               ▼
         Redis Store
   (user profile, timers, history)
```

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Messaging gateway | Photon Spectrum (Node.js) | iMessage + WhatsApp receive/send |
| Backend | Python + FastAPI | Core API, pipeline orchestration |
| AI Pipeline | RocketRide | Intent, tone, decision logic |
| LLM | Claude API (claude-sonnet) | NLP, tone analysis, response generation |
| Memory / Storage | Redis | User profiles, timers, session history |
| Timer / Scheduling | APScheduler (Python) | Check-in deadline management |
| Bridge | HTTP (Photon → FastAPI) | Spectrum calls Python backend |

---

## 📁 Project Structure

```
alibi/
├── spectrum/                   # Node.js — Photon layer
│   ├── index.ts                # iMessage + WhatsApp listener
│   └── package.json
│
├── backend/                    # Python — core logic
│   ├── main.py                 # FastAPI app + webhook endpoint
│   ├── pipeline/
│   │   ├── intent_parser.py    # RocketRide: classify user intent
│   │   ├── tone_analyser.py    # RocketRide: detect distress
│   │   ├── memory.py           # Redis read/write helpers
│   │   └── decision_engine.py  # Route to confirm / follow-up / escalate
│   ├── scheduler.py            # APScheduler — timer management
│   ├── escalation.py           # Build + send emergency alert
│   └── models.py               # Pydantic data models
│
├── .env                        # API keys (never commit)
├── requirements.txt
└── README.md
```

---

## 🗺️ Conversation Flow

```
User:  "Hey, I'm about to go on a date. Check on me at 11pm"
Alibi: "Got it, Parth 👋 I'll check in at 11:00 PM tonight.
        Who should I contact if I don't hear back from you?"

User:  "My friend Sarah, +1 206 555 0192"
Alibi: "Saved. Sarah will hear from me if you don't check in by 11 PM.
        Stay safe tonight 🙏 Just reply 'I'm good' anytime to close this out."

--- [10:58 PM — tone analyser flags message as anxious] ---

User:  "still here, he's acting kind of weird"
Alibi: "Hey, I noticed that. You don't need to do anything —
        I've moved your check-in up to 11:10 PM just to be safe.
        Reply 'call me' and I'll alert Sarah right now."

--- [11:10 PM — no response] ---

Alibi → Sarah: "Hi Sarah, this is Alibi. Parth set up a safety check-in
                tonight and hasn't responded. Their last message was at
                10:58 PM. Please try reaching them. 📍 Last known location: [map link]"
```

---

## ⏱️ 58-Hour Build Timeline

### Phase 1 — Setup (Hours 1–3)
- [ ] Sign up on Photon (use code: **HACKWITHPHOTON**), connect iMessage line
- [ ] Sign up on RocketRide, explore pipeline docs
- [ ] Scaffold Node.js Spectrum listener (iMessage + WhatsApp)
- [ ] Scaffold Python FastAPI app with `/webhook` endpoint
- [ ] Connect Redis (local or Upstash free tier)
- [ ] Confirm end-to-end: text iMessage → Photon → FastAPI → echo reply ✅

### Phase 2 — Core Loop (Hours 4–14)
- [ ] Build intent parser (RocketRide) — detect: check-in, SOS, reply, register contact
- [ ] Build memory layer — store/retrieve user profile in Redis
- [ ] Build check-in timer — APScheduler sets deadline on check-in intent
- [ ] Build escalation — compose + send alert to emergency contact via Photon
- [ ] End-to-end test: check-in → timer expires → escalation fires ✅

### Phase 3 — AI Layer (Hours 15–28)
- [ ] Build tone analyser (RocketRide + Claude) — flag distress in messages
- [ ] Wire tone analyser into decision engine — early escalation if distress detected
- [ ] Natural language responses — Alibi replies feel human, not robotic
- [ ] Multi-contact support — register + prioritise multiple contacts
- [ ] WhatsApp parity — same flow works on WhatsApp ✅

### Phase 4 — Full Vision (Hours 29–44)
- [ ] Location context — parse location pin, include in escalation message
- [ ] Follow-up check-ins — proactive "how did it go?" after safe close
- [ ] Check-in history — "show my last 5 check-ins" command
- [ ] Smart escalation message — AI writes the alert with full context
- [ ] Edge cases — what if user blocks, what if Redis is down, timeout handling ✅

### Phase 5 — Polish + Demo Prep (Hours 45–58)
- [ ] Clean up conversation UX — consistent tone, emoji, response length
- [ ] Write README + system diagram
- [ ] Prepare demo script (see below)
- [ ] Record a backup demo video in case of live issues
- [ ] Dry run x2 — time the demo to under 2 minutes
- [ ] Final submission: repo link + project description ✅

---

## 🎬 Demo Script (2 Minutes)

**Minute 1 — Setup the story**
> "Meet Priya. She's meeting someone from a dating app for the first time tonight.
> She opens iMessage and texts Alibi."

*[Show phone screen — text "heading to coffee, check on me at 9pm"]*
*[Alibi confirms, asks for emergency contact]*
*[Priya adds her sister's number]*

**Minute 2 — The AI moment + escalation**
> "At 8:52pm, Priya sends a message. Alibi notices something."

*[Show "he's acting strange, I want to leave"]*
*[Alibi flags distress, moves check-in up, offers instant escalation]*
*[9:00pm — no response — sister gets the alert with last context]*

> "No app. No SOS button. Just a text. That's Alibi."

---

## 🏆 Judging Criteria Mapping

| Criteria | How Alibi Addresses It |
|---|---|
| Effective use of RocketRide | 3-stage parallel pipeline: intent + tone + memory → decision engine |
| Effective use of Photon | iMessage (Photon Prize target) + WhatsApp, two-way conversation |
| Innovation & originality | Not on any suggested track; novel safety use case |
| Technical complexity | Tone analysis, Redis memory, APScheduler, multi-platform |
| Real-world impact | Directly protects vulnerable people in real situations |
| Demo quality | Narrative-driven, emotional, under 2 minutes |

---

## 🔑 Environment Variables Needed

```env
PHOTON_PROJECT_ID=
PHOTON_PROJECT_SECRET=
ROCKETRIDE_API_KEY=
ANTHROPIC_API_KEY=
REDIS_URL=redis://localhost:6379
```

---

## 📦 Key Dependencies

```txt
# Python
fastapi
uvicorn
redis
apscheduler
anthropic
pydantic
python-dotenv
httpx
```

```json
// Node.js (spectrum/)
"spectrum-ts": "latest"
```

---

## ⚠️ Risks + Mitigations

| Risk | Mitigation |
|---|---|
| Photon iMessage provisioning takes time | Sign up immediately, Day 1 Hour 1 |
| RocketRide unfamiliar | Read docs in Phase 1, build simple pipeline first |
| Tone analysis false positives | Tune threshold, add user override ("I'm fine") |
| Solo bandwidth | Cut Full Vision features if behind schedule — MVP + AI layer is enough to win |

---

*Built solo by Parth Muley for HackWithSeattle 2026*
