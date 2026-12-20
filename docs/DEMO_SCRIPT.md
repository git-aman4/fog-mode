# Fog Mode — 2:45 Demo Video Script (Winter Hacks)

> **Rule §04 hard limit:** Upload to YouTube as **Public or Unlisted**, strictly **under 3:00** (target **2:40–2:50**). No live demo call — *if the video doesn't show it, it doesn't count.* Test the link in a **signed-out / incognito browser** before submitting.

## Pre-Recording Tab Checklist (Open Before Hitting Record)
1. **Tab 1:** Deployed Fog Mode HTTPS URL (fresh Planner view, zoom 115–125%, no dev console open).
2. **Tab 2:** AWS Console → **EventBridge Scheduler** → `AdaptiveTick` schedule (`rate(1 minute)`, `ENABLED`).
3. **Tab 3:** AWS Console → **DynamoDB** → Tables (`fog-mode-journeys`, `fog-mode-observations`, `fog-mode-alert-state`, `fog-mode-alerts` showing live rows from your smoke test).
4. **Tab 4:** AWS Console → **CloudWatch** → Dashboards → `fog-mode-dashboard` (`JourneysEvaluated`, `AlertsSent`, `AlertsSuppressedNoise`, `BlindSpotsCaught`, `PlatformShiftsCaught`).
5. **Tab 5:** Email inbox open to the real **Amazon SNS emails** (`[Fog Mode] Blind Spot:...` and `[Fog Mode] Platform Shift:...`).
6. **Tab 6:** Terminal ready showing `python -m pytest -v` (56 passed) and `git log --oneline` (clean Dec 19–20 commits).

## Timestamped Script (Target: 2:45)

| Time | Visual On Screen | Voiceover Cue |
|---|---|---|
| **0:00–0:20** | Tab 1 — Alpine Frost hero (`fog-station.jpg`, hover icicles on `TWO TRAINS. ONE FOGGY NIGHT.`, frosted `FORM FM-02` composer) | *"Every winter, dense fog across North India delays overnight trains by hours — and tight suburban transfers like Dadar collapse when platforms shift. Normal ETA apps spam false alarms on glitchy pings or go silently stale during blackouts. This is Fog Mode — built on AWS with live RailRadar support and deterministic replay scenarios."* |
| **0:20–0:44** | Click **ticket stub `01` — Fog Night Replay** → Live Charcoal/Amber Departure Board (`NDLS → CNB → BSB`) | *"One click loads a 180m dense-fog night with heavy winter luggage. You see honest provenance badges in the top ticker, our 3-aspect `SemaphoreSignal`, the engraved Vernier buffer gauge, the live `WX: PRESET FOG / LIVE` Open-Meteo toggle, and the data-driven `PlatformMapSvg` track schematic."* |
| **0:44–1:14** | Click **`Step +1`** through T2 → T3 (glitch `+52m` suppressed!) → T6 (`WATCH`) → T7 (20m blackout → `BLIND_SPOT`!) | *"At Tick 3, a glitchy +52m spike hits. A naive rule alarms immediately — Fog Mode widens sigma and holds quiet. At Tick 7, pings vanish for 20 minutes in dense fog. Naive marks it stale and goes silent; Fog Mode pulses amber and sends an honest `BLIND_SPOT` SNS email because miss risk exceeds 60%."* |
| **1:14–1:38** | Click **`Step +1`** → T8 (`PF 5 → PF 10`, animated dashed FOB path, `PLATFORM_SHIFT_AT_RISK`!) → click **`Compare vs Naive`** → click `T3`, `T7`, `T8` on the signal-box timeline tape | *"At Tick 8, delay actually drops 1 minute — yet Kanpur shifts Leg 2 from PF 5 to PF 10 across the foot-overbridge, jumping transfer from 8m to 22m and bypassing cooldown to fire `PLATFORM_SHIFT_AT_RISK`. In the Alert Log, our prefix-sliced comparator proves false alarms silenced while every blackout and shift was caught."* |
| **1:38–1:53** | Flash **Mumbai Locals** filter → click **ticket stub `04` — Mumbai Local Rush (`BVI → DDR → KYN`)** showing Dadar's 8-island schematic | *"The exact same engine generalizes beyond winter fog — here's Mumbai peak-hour `BVI → DDR → KYN` across Dadar's 8-island layout when Central locals jump from PF 7 to PF 12."* |
| **1:53–2:23** | Switch across **Tab 2** (EventBridge Scheduler) → **Tab 3** (DynamoDB live items) → **Tab 4** (CloudWatch `fog-mode-dashboard`) → **Tab 5** (Real SNS email!) | *"Everything runs live on AWS Free Tier, zero Docker. EventBridge Scheduler triggers MonitorLambda every minute with adaptive cadence. Four DynamoDB tables store journeys, TTL'd observations, alert state with optimistic locking, and alerts. CloudWatch plots custom EMF metrics on `fog-mode-dashboard` — and here's the real Amazon SNS email filtered via MessageAttributes with ASCII-safe subject, miss risk, and backup train."* |
| **2:23–2:45** | Back to Tab 1 (`01` Fog Night) → click **`Switch`** on `12562S` (`BEST`) → flips `SAFE` → flash **Tab 6** (`pytest` + `git log`) | *"One click switches Leg 2 to Swatantra Morning Sample (`12562S`, 100% catch odds), persisting to DynamoDB and flipping the signal green (`SAFE`). Pure-stdlib core, 56 backend tests, 7 Vitest tests, green GitHub Actions CI. Repo and live link are in the description — thanks for watching."* |
