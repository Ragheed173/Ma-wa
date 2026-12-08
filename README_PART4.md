# Part 4 — Backend and dashboard

Ma’wa exposes the historical analytics produced in Parts 1–3 through a read-only REST API and a React dashboard. This is a local research demonstrator, not a deployed public service.

## Architecture

Kafka → Spark SQL / Structured Streaming → MongoDB → Express API → React dashboard

- Backend: Node.js 24, TypeScript, Express, MongoDB native driver, Zod, Helmet and CORS; routes, controllers, services and repositories.
- Frontend: React, Vite, TypeScript, TanStack Query, custom CSS and SVG charts. Vite's local `/api` proxy forwards requests to `127.0.0.1:3000`.
- The API uses the `maawa_backend` read-only database account. No database credentials or binary sketches are sent to the frontend.
- Eleven analytical GET endpoints and a separate health endpoint. See [API contract](backend/API.md).

## Dashboard capabilities

Overview with six KPIs, governorate comparison, camp comparison, daily/monthly timelines, regional source coverage, MinHash candidates and metrics, CMS frequency estimates, and HLL distinct-token estimates. Independent timeline filters, validated date ranges, paginated tables, responsive layout and loading/error/empty states.

## Operation and acceptance

- [Part 4 runbook](docs/part4_runbook.md)
- [Acceptance results and limitations](docs/part4_acceptance.md)
- [Advanced dashboard semantics](frontend/ADVANCED_ANALYTICS.md)
- [Part 3 handoff](docs/backend_handoff.md)

Local acceptance on 2026-12-08: 19/19 backend HTTP regression groups and 7/7 Chromium browser tests passed in both development and local built-preview configurations. Fresh-clone reproduction on another machine and a public deployment are not claimed.

The data are a frozen historical snapshot. Missing source coverage is not zero. MinHash candidates are unverified text similarities, not validated event links. Daily and monthly results must not be added together. Protection reports and recorded displacement are different measures and scopes.
