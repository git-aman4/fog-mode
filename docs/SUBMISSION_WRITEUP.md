# Winter Hacks Submission Writeup — Fog Mode

> Copy into the WeMakeDevs submission form after filling bracketed placeholders (`<...>`).

## Project Title
**Fog Mode — Fog-Aware Rail Connection Guardian**

## One-Line Summary
Watches two-leg winter train journeys through patchy telemetry and shifting platforms — staying silent on glitches, warning honestly through signal blackouts, and guiding passengers to feasible backup trains on AWS.

## The Problem
During peak North India winter fog (Delhi → Kanpur → Prayagraj/Varanasi/Lucknow), overnight trains face severe cascading delays, patchy live tracking blackouts, and last-minute platform shuffles. Existing fixed-threshold trackers either spam false alarms on single noisy telemetry spikes, silently drop updates as "stale" during foggy blackouts, or ignore that crossing from PF 4 to PF 10 with winter luggage or wheelchair access takes 3–5× longer than a same-island transfer.

## What We Built
- **Pure-stdlib deterministic risk engine (`fogmode_core`):** Zero fake AI. Models arrival uncertainty `sigma(age, fog_factor)` with clamped fog drift, bidirectional single-ping glitch corroboration, station island/FOB platform-transfer distributions with mobility multipliers and no-elevator penalties, closed-form `P(miss)` via `math.erf`, and conservative Leg-2 delay crediting.
- **6-rule alert-gating state machine:** Glitch suppression, 2-ping fresh recovery hysteresis, 15-min cooldown, `BLIND_SPOT` silence escalation, decision-deadline urgency window, and platform-shift cooldown bypass — every decision recorded in an auditable `decision_log`.
- **Naive vs Fog Mode side-by-side comparator:** Prefix-sliced replay (zero look-ahead bias) visually proves false alarms suppressed, blind spots caught, and platform shifts caught across 3 built-in winter scenarios (`fog_night`, `clean_recovery`, `accessibility_shift`).
- **Actionable recovery:** Ranks onward backup trains (`BEST_OPTION`, `FASTEST (tight)`, `SAFEST`) using the same uncertainty & platform model. One-click swap persists to DynamoDB, resets `last_pf_dep` cleanly, and resolves open alerts.
- **Mobile-first React + Vite + TS UI:** 4 focused views with bespoke inline SVGs (`BufferUncertaintyBar` with ghost cross-FOB marker & interactive `BaselineTimelineStrip`), 4s visible-tab polling with offline banner, and persistent honest provenance badges.

## Where AWS Fits
- **Amazon EventBridge Scheduler (`rate(1 minute)`):** Drives adaptive background monitoring (`1m` active/risk/autoplay, `5m` safe).
- **AWS Lambda (Python 3.11, zero Docker):** `ApiFunction` (REST API) and `MonitorFunction` (background evaluation + EMF metrics) sharing pure-Python `fogmode_core` + built-in `boto3` runtime.
- **Amazon API Gateway (HTTP API):** Public HTTPS endpoint with CORS.
- **Amazon DynamoDB (4 `PAY_PER_REQUEST` tables):** `journeys`, `observations` (7-day TTL + per-journey replay keys), `alert-state` (conditional optimistic locking against tick races), and `alerts`.
- **Amazon SNS:** Real email notifications with `MessageAttributes` `FilterPolicy` routing only actionable events (`BLIND_SPOT`, `HIGH_RISK`, `CRITICAL`, `MISSED`, `PLATFORM_SHIFT_AT_RISK`, `RECOVERED`) with ASCII-safe subjects.
- **Amazon CloudWatch (Logs + EMF):** 14-day retention log groups + custom `FogMode` metrics (`AlertsSent`, `AlertsSuppressedNoise`, `BlindSpotsCaught`, `PlatformShiftsCaught`).
- **Amazon S3 + CloudFront (or AWS Amplify Hosting):** Public HTTPS frontend hosting.

## Links
- **Live App:** `<YOUR_CLOUDFRONT_OR_AMPLIFY_URL>`
- **Public GitHub Repo:** `<YOUR_GITHUB_REPO_URL>`
- **YouTube Demo Video (< 3:00):** `<YOUR_YOUTUBE_URL>`

## Data Provenance & AI Tools Used (Rule §03)
- **Timetable & train updates:** Clearly labelled `curated-sample` Indo-Gangetic corridor and `replay-sim` deterministic scenarios (not official IRCTC/NTES feeds). Optional live visibility/WMO fog codes via Open-Meteo (CC BY 4.0).
- **AI coding tools used:** Antigravity (Google Deepmind) — used for plan review, architecture, code scaffolding, tests, and docs. `<Add any other AI tools used.>`
- **Team:** `<Your name, teammate name(s), college, grad year>`
