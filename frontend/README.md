# Ma’wa dashboard

React, TypeScript, Vite and TanStack Query dashboard with custom CSS/SVG. Reads the backend through the same-origin `/api` proxy, not directly from MongoDB. See [advanced analytics](ADVANCED_ANALYTICS.md) and the [Part 4 runbook](../docs/part4_runbook.md).

With the backend running on 127.0.0.1:3000, run `npm ci`, `npm run typecheck`, `npm run build`, `npm run dev` from this directory. Open http://127.0.0.1:5173. For built local preview use `npm run preview` and http://127.0.0.1:4173. Keep the backend running for both.

Install Chromium once using `npx playwright install chromium`. Run `DASHBOARD_URL=http://127.0.0.1:5173 npx playwright test tests/dashboard.spec.ts` (use port 4173 for built preview). Seven browser scenarios cover the frozen historical snapshot. No mock data. Commit the lockfile; exclude dependencies, build output, test-results and playwright-report. The preview is not a real production host.
