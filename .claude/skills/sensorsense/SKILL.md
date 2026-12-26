---
name: sensorsense
description: Build or change the SensorSense IoT telemetry and anomaly-alert app in apps/sensorsense.
---
# SensorSense: IoT anomaly detection

Ingest device readings, detect anomalies, and explain alerts in plain English.

Follow CLAUDE.md. Code lives in `apps/sensorsense/`. DB schema: `sensorsense`.

## Stack
FastAPI, Supabase Postgres (BRIN index, rollups) + Realtime, NumPy, Gemini, Next.js.

## Build order
1. Device registry with per-device hashed tokens.
2. Batched HTTP ingestion with validation and duplicate protection.
3. Simulator script with injected, labelled faults.
4. Rolling z-score/MAD detector in plain code; the LLM only explains.
5. Alert lifecycle and rollups.

## Data model
- devices(id, token_hash)
- readings(device_id, ts, metric, value) unique(device_id, ts, metric)
- anomalies(id, device_id, start, end, score, explanation, state)

## API
- POST /v1/ingest
- GET /v1/devices/{id}/series
- GET /v1/anomalies
- PATCH /v1/anomalies/{id}

## Animated frontend
- Streaming charts; anomaly regions glow and alerts stack in.
- "Inject fault" button.

## Deployment notes
- No MQTT broker on Vercel: ingest over HTTP. An MQTT bridge may run locally only.
- The demo simulator runs from the browser while the page is open. Delete old readings to stay under 500 MB.

## Tests and evals (required to call it done)
- Precision and recall on the labelled faults.
- Out-of-order and duplicate ingestion tests.

## Interview talking points
- Statistics vs LLM
- Time-series indexing
- Backpressure
- False positives
