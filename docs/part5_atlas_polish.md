# Final visual polish

Based on Unified Research Atlas V2 plus the filter hotfix. Replaces only `frontend/src/styles.css` and `frontend/src/AtlasV2.tsx`. Existing filter labels, API calls, routing, source caveats, and test selectors are preserved. Per-metric comparison cards use separate zero-based scales and visible numeric values. Missing values remain a dash and hatched; zero is numeric zero. Execution-time values are single-run measurements; payload sizes are not JVM heap. V2 stays local-only under the existing development gate. No new dependencies.

Run `npm run typecheck`, `npm run build`, `node --test tests/part5-atlas.test.mjs`, and the full 23 Playwright tests in frontend with both APIs running. Confirm visual layout in English/Arabic and both themes at desktop and mobile widths. Do not deploy V2 until source permissions are resolved.
