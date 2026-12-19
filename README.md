# Fog Mode

**Fog-aware rail connection guardian for two-leg winter journeys — built on AWS (`EventBridge Scheduler` · `Lambda` · `DynamoDB` · `SNS` · `API Gateway` · `CloudWatch EMF` · `S3 / CloudFront`).**

> *"You're taking two trains home and your first train is running late. Enter both legs of the trip and get a heads-up if your connection is at risk, with the next service you could take."*
> **The hard part:** Deciding **when** to send an alert when train updates are patchy and the time it takes to change platforms varies.

Built from scratch for **Winter Hacks (Bharat Builds Tour — WeMakeDevs × AWS Builder Center, Dec 17–20, 2026)**.

---

## Why Deterministic Math (No Fake AI)

Alert timing for missed train connections is a **safety- and fatigue-sensitive decision problem**. An LLM guessing whether to page you at 4:15 AM introduces hallucination risk, cold latency, and higher cost. **Fog Mode** uses a **pure-stdlib Python probabilistic engine (`fogmode_core`)** — zero hallucinations, sub-millisecond Lambda execution, 100% auditable `decision_log`, and full unit-test coverage:

1. **Patchy Updates (`uncertainty.py`):**
   - **Bidirectional glitch filter:** Single uncorroborated jumps `> 30 min` vs rolling median are tagged `SUSPECT_SPIKE` (widening `sigma_arr` and holding SNS) until a second same-sign ping confirms them.
   - **Fog-scaled uncertainty envelope:** `sigma_arr = sqrt(4² + (0.35 * fog_factor * age)² + sigma_suspect²)` grows smoothly during silence — scaled by real **Open-Meteo** visibility / WMO fog codes (`45`/`48`).
   - **Conservative drift projection:** Clamped slope `[-0.10, +0.35]` min/min projected during blackouts (max `45m` horizon).
   - **Honest `BLIND_SPOT` alerts:** Instead of silently marking data "stale" (which leaves passengers stranded), a `PATCHY_GAP` / `DARK` blackout with `P(miss) >= 35%` emits a distinct dashed-amber `BLIND_SPOT` SNS warning.
2. **Variable Platform-Change Time (`platforms.py`):**
   - Station island/FOB topology (`same platform 2.5m` → `same island 4.5m` → `cross-FOB 8.5–11.5m` → `far cross-FOB 13.0m` → `unknown σ=5.5m`).
   - Passenger mobility multipliers (`solo_light ×1.0`, `heavy_winter_luggage ×1.35`, `family_kids ×1.50`, `elderly_wheelchair ×1.85`) + winter fog FOB crowd add-on (50% on same island, 100% on FOB) + `+5m` no-elevator penalty (`TDL`).
   - Live platform-shift sensitivity preview (*"Safe if same PF, **96% risk** if shifted across FOB"*).
3. **Closed-Form Miss Probability (`risk.py`):**
   - `P(miss) = Φ(-M / sqrt(sigma_arr² + sigma_xfer²))` via pure stdlib `math.erf` (zero native wheels!).
   - Conservative Leg-2 delay credit (max 50%, capped at `30m`, only when fresh `<= 8m`).
4. **6-Rule Alert-Gating State Machine (`gating.py`):**
   - Glitch suppression · Hysteresis (2 consecutive fresh recovery pings) · 15-min cooldown/dedupe · `BLIND_SPOT` silence escalation · Decision-deadline urgency window (`> 4h` keeps `HIGH_RISK` in-app) · Platform-shift cooldown bypass (`PLATFORM_SHIFT_AT_RISK`).
5. **Naive vs Fog Mode Comparator (`baseline.py`):**
   - Replays prefix slices (zero look-ahead bias!) through a naive fixed `15m` transfer + binary `10m` stale cutoff side-by-side in the **Why Alerted?** view.

---

## Architecture (AWS-Native, Zero Docker)

```mermaid
flowchart LR
  UI["React + Vite + TS (Mobile-First)\nS3 + CloudFront / Amplify"] -->|"HTTPS /api/* (4s polling)"| APIGW["API Gateway\n(HTTP API)"]
  APIGW --> ApiFn["ApiLambda\n(Python 3.11 + boto3)"]
  EB["EventBridge Scheduler\nrate(1 minute)"] --> MonFn["MonitorLambda\n(Adaptive cadence)"]
  ApiFn --> Core["fogmode_core\n(pure Python stdlib)"]
  MonFn --> Core
  ApiFn --> DDB[("DynamoDB\n4 PAY_PER_REQUEST tables\n+ TTL on observations")]
  MonFn --> DDB
  MonFn --> CW["CloudWatch EMF\nCustom Metrics"]
  MonFn --> SNS["Amazon SNS Topic\n(MessageAttributes FilterPolicy)"]
  SNS --> Email["Email Inbox\n(Zero DLT needed)"]
  Core -.->|"Optional cached HTTPS"| Weather["Open-Meteo API\n(CC BY 4.0)"]
```

- **Zero SQLite→DynamoDB rewrite:** `fogmode_store` abstracts `MemoryStore`, `JsonFileStore`, and `DynamoStore` behind one Protocol.
- **Zero Docker needed:** `backend/` ships only pure Python + built-in Lambda `boto3` runtime (`< 80 KB` zip).
- **Optimistic locking:** Conditional `replay_tick = :expected` writes prevent duplicate SNS emails when a manual `Step` races EventBridge `autoplay`.
- **ASCII-safe SNS subjects** + `MessageAttributes` `FilterPolicy` on both CloudFormation and dynamic `/api/alerts/subscribe`.

---

## Repository Layout

- `backend/fogmode_core/` — Pure stdlib engine (uncertainty, platforms, risk, gating, alternatives, baseline, weather, catalog).
- `backend/fogmode_data/` — Curated Indo-Gangetic corridor (`stations.json`, `trains.json`, `scenarios.json`).
- `backend/fogmode_store/` — `JourneyStore` protocol + Memory, JSON-file, and DynamoDB implementations.
- `backend/fogmode_providers/` — `ReplayFogProvider` + `ExternalRailProviderStub` (env-configured).
- `backend/fogmode_handlers/` — `api.py`, `monitor.py`, `notify.py`, `service.py`.
- `backend/tests/` — 31 unit & integration tests.
- `backend_local/dev_server.py` — Thin FastAPI shim invoking the exact same Lambda dispatcher locally.
- `infra/` — `template.yaml` (AWS SAM), `samconfig.toml.example`, `deploy_frontend.ps1`, `cloudshell_zip_deploy.sh`.
- `frontend/` — Mobile-first React + Vite + TypeScript app (4 views + bespoke inline SVGs + Vitest tests).
- `docs/` — `DEMO_SCRIPT.md` and `SUBMISSION_WRITEUP.md`.

---

## Local Development & Tests

```powershell
# 1. Backend tests + lint (from fog-mode/)
python -m pip install -r requirements-dev.txt
python -m pytest -v
ruff check backend/ backend_local/

# 2. Run local API shim (reuses exact Lambda handlers)
python backend_local/dev_server.py

# 3. Frontend (in a second terminal) — use npm.cmd/npx.cmd on Windows PowerShell
cd frontend
npm.cmd install
npx.cmd tsc --noEmit
npm.cmd run test -- --run
npm.cmd run build
npm.cmd run dev
```

Open `http://localhost:5173` and click **Launch Fog Night Demo**.

---

## Deploy Live to AWS Free Tier (Zero Docker)

### Path A: AWS CLI + SAM CLI (local, `ap-south-1` Mumbai)
```powershell
sam validate --template infra/template.yaml
sam build --template infra/template.yaml --use-container false
sam deploy --guided `
  --stack-name fog-mode `
  --region ap-south-1 `
  --capabilities CAPABILITY_IAM `
  --parameter-overrides "AlertEmail=YOUR_EMAIL@EXAMPLE.COM AllowedOrigins=* Environment=prod AllowPublicSubscribe=true"
```
Confirm the **AWS Notification - Subscription Confirmation** email (check Spam/Promotions).

Deploy frontend to **S3 + CloudFront**:
```powershell
./infra/deploy_frontend.ps1 -ApiUrl "<ApiUrl-from-Outputs>" -BucketName "<your-s3-bucket>" -DistributionId "<cf-dist-id>"
```
*(Alternative: connect this repo to **AWS Amplify Hosting** with app root `frontend/` and env var `VITE_API_BASE_URL=<ApiUrl>`.)*

### Path B: AWS CloudShell (Zero Local CLI Install)
Upload the repo to CloudShell and run:
```bash
ALERT_EMAIL="YOUR_EMAIL@EXAMPLE.COM" bash infra/cloudshell_zip_deploy.sh
```

---

## Honest Data Provenance & Attribution

- **Timetable (`curated-sample`):** 15 stations and 25 trains spanning both the **Indo-Gangetic winter fog belt** (`NDLS`, `ANVT`, `ALJN`, `TDL`, `CNB`, `LKO`, `PRYJ`, `BSB`) and **Mumbai Suburban WR / CR / Harbour locals** (`CCG`, `CSMT`, `DDR`, `ADH`, `BVI`, `KYN`, `PNVL`) — **not** official IRCTC/NTES/UTS schedules. Approximate platform island topologies for simulation.
- **Train live updates (`replay-sim`):** Deterministic scenario replay clearly badged as `REPLAY SIMULATED` on every screen and inside SNS emails. A drop-in `ExternalRailProviderStub` is included for future licensed API keys.
- **Weather visibility (`open-meteo`):** Optional live visibility and WMO weather codes (`45` fog, `48` depositing rime fog) from [Open-Meteo.com](https://open-meteo.com/) under **CC BY 4.0** (with scenario preset / clear fallback).
- **SMS note:** India SMS requires TRAI DLT entity/template registration and AWS SMS sandbox approval; **Amazon SNS Email** runs live globally with zero DLT blocker.

---

## AI Tools Used (Rule §03 Disclosure)

- **Antigravity (Google Deepmind coding assistant)** — used for planning review, architecture refinement, scaffolding, backend/frontend code generation, tests, and documentation. All code, domain formulas, and test outcomes were executed and verified in this repository.
- *(Update this section with any other AI tools used by you or your teammate before submitting.)*

---

## Open-Source Credits & Licenses

- Python 3.11 standard library (`math`, `zoneinfo`, `dataclasses`, `urllib`) · `boto3` (Apache-2.0) · `FastAPI` / `uvicorn` (local shim only, MIT/BSD-3) · `pytest` (MIT) · `Ruff` (MIT)
- `React`, `React Router`, `TanStack Query`, `Lucide Icons`, `Vite`, `Vitest`, `TypeScript` (MIT / Apache-2.0)
- `Open-Meteo` weather API (CC BY 4.0, non-commercial free tier)
