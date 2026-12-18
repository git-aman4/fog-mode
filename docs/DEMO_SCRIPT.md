# Fog Mode — 2:45 Demo Video Script (Winter Hacks)

> **Rule §04 hard limit:** Upload to YouTube as **Public or Unlisted**, strictly **under 3:00** (target **2:40–2:50**). No live demo call — *if the video doesn't show it, it doesn't count.* Test the link in a **signed-out / incognito browser** before submitting.

## Pre-Recording Tab Checklist (Open Before Hitting Record)
1. **Tab 1:** Deployed Fog Mode HTTPS URL (fresh Planner view, zoom 115–125%, no dev console open).
2. **Tab 2:** AWS Console → **EventBridge Scheduler** → `AdaptiveTick` schedule (`rate(1 minute)`, `ENABLED`).
3. **Tab 3:** AWS Console → **DynamoDB** → Tables (`fogmode-journeys`, `fogmode-observations`, `fogmode-alert-state`, `fogmode-alerts` showing live rows from your smoke test!).
4. **Tab 4:** AWS Console → **CloudWatch** → Metrics → `FogMode` namespace (`AlertsSent`, `AlertsSuppressedNoise`, `BlindSpotsCaught`, `PlatformShiftsCaught`).
5. **Tab 5:** Email inbox open to the real **Amazon SNS emails** (`[Fog Mode] Blind Spot:...` and `[Fog Mode] Platform Shift:...`).
6. **Tab 6:** Terminal ready showing `python -m pytest -v` (31 passed) and `git log --oneline` (clean Dec 19–20 commits).

## Timestamped Script (Target: 2:45)

| Time | Visual On Screen | Voiceover Cue |
|---|---|---|
| **0:00–0:20** | Tab 1 — Planner hero | *"Every December, dense fog across North India delays overnight trains by hours. If you're taking two trains home through Kanpur Central, normal ETA apps fail in two ways: they spam false alarms on glitchy pings, or go dangerously silent during signal blackouts — and ignore platform changes. This is Fog Mode."* |
| **0:20–0:48** | Click **Launch Fog Night Demo** → Live Dashboard (`NDLS → CNB → BSB`) | *"One click loads a dense-fog night — 180m visibility, heavy winter luggage. You immediately see our live honesty banner (simulated replay rail feed, curated sample corridor, optional Open-Meteo live fog data), the SVG Buffer & Uncertainty Envelope, and our station platform-transfer sensitivity model."* |
| **0:48–1:18** | Click **Next Update** through T2 → T3 (glitch `+52m` suppressed!) → T6 (`WATCH`) → T7 (20m blackout → `BLIND_SPOT`!) | *"Watch Tick 3: a glitchy +52 minute spike hits. A naive rule fires a false alarm — Fog Mode widens uncertainty and stays quiet. At Tick 7, updates disappear for 20 minutes in dense fog. Naive marks it stale and goes silent; Fog Mode sends an honest `BLIND_SPOT` warning via Amazon SNS because risk is over 60%."* |
| **1:18–1:42** | Click **Next Update** → T8 (`PF 5 → PF 10`, `PLATFORM_SHIFT_AT_RISK`!) → click **Why Alerted?** → click `T3`, `T7`, `T8` on SVG timeline | *"At Tick 8, delay actually drops 1 minute — but Kanpur shifts Leg 2 from Platform 5 to Platform 10 across the foot-overbridge. Transfer jumps from 8 to 22 minutes, bypassing cooldown to fire `PLATFORM_SHIFT_AT_RISK`. In Why Alerted?, our side-by-side baseline comparator proves Fog Mode suppressed false alarms while catching every blackout and platform shift."* |
| **1:42–2:18** | Switch across **Tab 2** (EventBridge Scheduler) → **Tab 3** (DynamoDB live items) → **Tab 4** (CloudWatch `FogMode` EMF metrics) → **Tab 5** (Real SNS email!) | *"Everything runs live on AWS Free Tier, zero Docker. EventBridge Scheduler triggers MonitorLambda every minute with adaptive cadence. All four DynamoDB tables store journeys, TTL'd observations, alert state, and alerts. CloudWatch receives custom EMF metrics straight from Lambda logs — and here's the real Amazon SNS email that landed in my inbox, filtered via MessageAttributes with ASCII-safe subject, miss probability, and backup train."* |
| **2:18–2:45** | Back to **Tab 1** → click **Switch to this train** on `12562S` (`BEST OPTION`) → flips `SAFE` → flash **Tab 6** (`pytest` + `git log`) | *"One click switches Leg 2 to Swatantra Morning Sample (`12562S`, 99%+ catch odds), persisted to DynamoDB and flipping the trip back to SAFE. Pure-stdlib core, 31 backend tests and Vitest passing, deployed via AWS SAM. Repo and live link are in the description — thanks for watching."* |
