# Winter Hacks Submission Writeup — Fog Mode

> Copy into the WeMakeDevs submission form after filling bracketed placeholders (`<...>`).

## Project Title
**Fog Mode — Fog-Aware Rail Connection Guardian**

## One-Line Summary
Watches two-leg winter train journeys through patchy telemetry and shifting platforms — staying silent on glitches, warning honestly through signal blackouts, and guiding passengers to feasible backup trains on AWS.

## The Problem
During peak North India winter fog (`NDLS → CNB → BSB`) and dense urban interchanges (`BVI → DDR → KYN`, `KYN → CSMT → PNVL`), connecting trains face cascading delays, patchy live tracking blackouts, and last-minute platform shuffles. Existing fixed-threshold trackers either spam false alarms on single noisy telemetry spikes, silently drop updates as "stale" during foggy blackouts, or ignore that crossing across a foot-overbridge with winter luggage or wheelchair access takes 3–6× longer than a same-island transfer.

## What We Built
- **Pure-stdlib deterministic risk engine (`fogmode_core`):** Zero fake AI. Models arrival uncertainty `sigma(age, fog_factor)` with clamped fog drift, bidirectional single-ping glitch corroboration, station island/FOB platform-transfer distributions with mobility multipliers and no-elevator penalties, closed-form `P(miss)` via `math.erf`, and conservative Leg-2 delay crediting.
- **6-rule alert-gating state machine:** Glitch suppression, 2-ping fresh recovery hysteresis, 15-min cooldown, `BLIND_SPOT` silence escalation, decision-deadline urgency window, and platform-shift cooldown bypass — every decision recorded in an auditable `decision_log`.
- **Naive vs Fog Mode side-by-side comparator:** Prefix-sliced replay (zero look-ahead bias) visually proves false alarms suppressed, blind spots caught, and platform shifts caught across **5 built-in scenarios** spanning Indo-Gangetic winter fog (`fog_night`, `clean_recovery`, `accessibility_shift`) and Mumbai Suburban WR/CR/Harbour (`mumbai_dadar_rush`, `mumbai_harbour_link`).
- **Actionable recovery:** Ranks onward backup trains (`BEST_OPTION`, `FASTEST (tight)`, `SAFEST`) using the same uncertainty & platform model. One-click swap persists to DynamoDB, keeps live platform overrides accurate, and resolves open alerts.
- **Alpine Frost UI & live RailRadar support:** Twilight station backdrop, sculpted hover-to-crumble snow-and-icicles `SnowHeadline`, frosted `FORM FM-02` composer, railway-navy LED Departure Board with 3-aspect `SemaphoreSignal`, data-driven top-down `PlatformMapSvg` with animated FOB crossing path, engraved Vernier `BufferUncertaintyBar`, corridor-filtered ticket stubs, live `Open-Meteo` vs preset fog toggle, optional live **RailRadar** train data (`lastUpdatedAt` honesty, `UNKNOWN` topology fallback, daily quota cap), 4s visible-tab polling, MIT `LICENSE`, and GitHub Actions CI (`56` pytest + `7` Vitest).

## Where AWS Fits
- **Amazon EventBridge Scheduler (`rate(1 minute)`):** Drives adaptive background monitoring (`1m` active/risk/autoplay, `5m` safe).
- **AWS Lambda (Python 3.11, zero Docker):** `ApiFunction` (REST API) and `MonitorFunction` (background evaluation + EMF metrics) sharing pure-Python `fogmode_core` + built-in `boto3` runtime.
- **Amazon API Gateway (HTTP API):** Public HTTPS endpoint with `CommaDelimitedList` multi-origin CORS matching Lambda allowlist.
- **Amazon DynamoDB (4 `PAY_PER_REQUEST` tables):** `journeys` (with hashed `__SUBS__` abuse-cap registry), `observations` (7-day TTL + per-journey replay keys), `alert-state` (conditional optimistic locking against tick races), and `alerts`.
- **Amazon SNS:** Real email notifications with `MessageAttributes` `FilterPolicy` routing only actionable events (`BLIND_SPOT`, `HIGH_RISK`, `CRITICAL`, `MISSED`, `PLATFORM_SHIFT_AT_RISK`, `RECOVERED`) with ASCII-safe subjects and a capped public subscribe endpoint (`MAX_PUBLIC_SUBSCRIPTIONS=15`).
- **Amazon CloudWatch (Logs + EMF + Dashboard):** 14-day retention log groups, custom `FogMode` metrics, and a 3-widget `FogModeDashboard` CloudWatch Dashboard.
- **AWS Amplify Hosting (or private S3 + CloudFront OAC):** Public HTTPS frontend hosting.

## Links
- **Live App:** `<YOUR_AMPLIFY_OR_CLOUDFRONT_URL>`
- **Public GitHub Repo:** `https://github.com/git-aman4/fog-mode`
- **YouTube Demo Video (< 3:00):** `<YOUR_YOUTUBE_URL>`

## Data Provenance & AI Tools Used (Rule §03)
- **Timetable & train updates:** Clearly labelled `curated-sample` Indo-Gangetic (`8` stations) and Mumbai Suburban (`7` stations) corridor (`25` trains total) and `replay-sim` deterministic scenarios — not official IRCTC/NTES/UTS feeds. Optional live train tracking via [RailRadar](https://railradar.in/) (crowd-sourced GPS, `NoEcho` API key env var, never committed) and live visibility/WMO fog codes via Open-Meteo (CC BY 4.0).
- **AI coding tools used:** Antigravity (Google Deepmind) — used for plan review, architecture, code scaffolding, UI redesign, tests, and docs. `<Add any other AI tools used.>`
- **Team:** `<Your name, teammate name(s), college, grad year>`
