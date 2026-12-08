# Ma’wa backend

Read-only Express/TypeScript API backed by MongoDB, using the `maawa_backend` account. Eleven analytical GET endpoints and `/api/health`. See [API.md](API.md) and the [Part 4 runbook](../docs/part4_runbook.md).

Requires Node.js 24+, root `.env` with existing credentials, and the Part 3 historical snapshot. From this directory: `npm ci`, `npm run typecheck`, `npm run build`, `npm run check:db`, `npm run dev`. Use `npm start` for compiled output after build. Keep the server on loopback port 3000. With the server running, `node tests/analytics-smoke.mjs` checks 19 historical regression groups. Commit the lockfile, not dependencies, secrets or build outputs.
