# Ma'wa — Unified Research Atlas (local V2 integration)

## Design direction

A quiet research atlas, not a marketing landing page or live crisis monitor. Use existing serif English display type, system Arabic type, restrained teal/olive and earth colors, shared CSS variables, compact data panels, clear heading hierarchy, accessible native controls, visible focus, a skip link and reduced motion. Existing map, timelines, regional coverage, source provenance, pipeline and algorithm pages remain in the original React shell. The extension is five React views using the same language, theme and navigation preferences. No new npm packages, icons/fonts or remote assets.

- Light: paper `#f3f3ee`, surface `#fffefa`, text `#182c2a`, accent `#215e54`.
- Dark: paper `#151f20`, surface `#1d2a2b`, text `#eef1e9`, accent `#a6d5c5`.
- Damage composition: distinguish destroyed, severe and moderate with named values and a segmented bar; never communicate severity by color alone.
- Thematic chart: last 24 **calendar** months in selected/observed range, keyboard-selectable columns, explicit missing coverage, complete source table. Theme filter changes memberships only; monthly regional totals remain distinct publisher IDs.
- No new geographic geometry or fabricated localizations: V1 map remains the geographic explorer. V2 thematic data are regional, not per-governorate or per-camp.
- Comparison: exact-reference retrieval metrics, CMS document-frequency errors, HLL distinct-token estimates, serialized sizes, single-run timing qualifications. No confirmed incident matches or unique people estimates.

References consulted: [Vercel Web Interface Guidelines](https://github.com/vercel-labs/web-interface-guidelines) and [UI/UX Pro Max guidance](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill). These informed manual implementation; the four requested skill packages were not installed or run in the authoring environment. This is not a formal accessibility certification.

## Files and safety

Base is the React source on `feature/part5-data-expansion` (App, locale and styles verified against GitHub blob IDs). The ZIP replaces `frontend/src/App.tsx`, `frontend/src/locale.tsx`, `frontend/src/styles.css` and `frontend/vite.config.ts`; adds `AtlasV2.tsx`, `atlasModel.ts`, `atlasLocale.ts`, the unit/browser tests, and this file. No raw data, passwords, dependencies, lockfiles, database or backend modifications. Do not overwrite local changes without reviewing them first. Old `part5.html` is not required by this integration; it is not removed automatically. Use `/` as the single workspace entry.

V2 navigation and queries are enabled only in Vite development mode (`import.meta.env.DEV`). Vite's dev proxy sends `/api/v2` to loopback port 3001 and remaining `/api` paths to V1 port 3000. Production builds and production preview remain V1-only, intentionally: source permissions and OCHA manual text scope review are not resolved. Do not expose V2 publicly by changing the feature gate or proxy binding until review and deployment architecture are complete. No hardcoded analytical data in new React pages; test assertions use the known historical snapshot.

## Local operation (Windows Git Bash)

Keep both APIs running in separate terminals. Start V1 as documented in root README; unset `MONGO_URI` if using local V1 `.env`. V2: run `node part5/server.mjs` in backend with the local read-only `MAAWA_V2_URI` already configured, as described in `docs/part5_api.md`. Do not paste or commit that URI. Restart Vite after changing its configuration.

```bash
cd frontend
node --test tests/part5-atlas.test.mjs
npm run typecheck
npm run build
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173/#v2-overview`. The original dashboard remains at `/#overview`. From a second terminal, use `npx playwright test tests/part5-atlas.spec.ts tests/dashboard.spec.ts --workers=1`. Tests assume the original frozen V1 and validated V2 snapshots and both local APIs. Use the installed Playwright version/browser from the project; `npx playwright install chromium` only if missing. The previous standalone `part5.html` is superseded, not a second canonical dashboard.

## Validation status

Six pure model tests passed with Node 22.16 type stripping; TypeScript syntax transpilation passed on all seven changed/added TS/TSX source and test/config files. The pure model and translation modules were also checked using strict TypeScript. This environment could not install npm packages (registry DNS unavailable), so full React typecheck, Vite build, browser rendering, WCAG audit and real API UI integration remain local acceptance tasks. Six browser tests are included but not executed here. Actual code contributions and review should be recorded accurately; do not attribute another person's work to the account that uploads it.
