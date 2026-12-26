---
name: rideflow
description: Build or change the RideFlow ride dispatch and demand forecasting app in apps/rideflow.
---
# RideFlow: live dispatch and demand forecast

A rebuild of her Book My Taxi idea with simulated live drivers, correct matching and a demand forecast.

Follow CLAUDE.md. Code lives in `apps/rideflow/`. DB schema: `rideflow`.

## Stack
Node + TypeScript, Supabase Postgres + PostGIS + Realtime, Upstash Redis, Next.js, Mapbox GL JS. A Python script for offline forecast training.

## Build order
1. Rider and driver views with location search and routes.
2. Nearest-driver matching with PostGIS; atomic assignment so no driver gets two rides.
3. Trip state machine with idempotent booking.
4. Driver simulator.
5. Demand forecast on synthetic data, compared with a simple baseline.

## Data model
- drivers(id, location geography, status)
- rides(id, rider_session, driver_id, state, idempotency_key unique)
- ride_events
- forecasts(zone, hour, value)

## API
- POST /v1/rides
- PATCH /v1/rides/{id}
- GET /v1/drivers/nearby
- GET /v1/forecast

## Animated frontend
- Smoothly moving cars, route drawing on, demand heatmap over time.

## Deployment notes
- Simulator ticks from the open browser session; label all drivers as simulated.
- Train offline and ship only the small forecast output.

## Tests and evals (required to call it done)
- Concurrent booking test: no double assignment.
- Invalid state transitions rejected.
- Forecast MAE against the baseline.

## Interview talking points
- Race conditions
- Geospatial indexes
- Realtime design
- Why compare with a baseline
