# V5.0 — Native Arabic workspace (stage 1)

Based on merged V4.1.1 / PR #6. The patch changes the workspace, overview, governorate and camp comparisons, methodology, and geographic explorer. Uses a React locale context; no translation service, external font, dependency, or backend changes. Default English, Arabic selection saved locally. Geographic identifiers and map geometry are unchanged. Advanced timeline, coverage and algorithm content remains English in this stage, with a notice and its own LTR direction. API errors may remain in English. Browser translation is discouraged via translate=no; this is not a guarantee against extensions that ignore it.

Validation: TypeScript transpile/syntax checked. Full typecheck/build and 13 E2E tests must run against the actual local application. Arabic responsiveness needs visual review. No data/schema modifications.
