# Part 4 acceptance record

## Observed local results — 2026-12-08

Reported by the team leader from Windows Git Bash, Node v24.13.0, npm 11.6.2, Vite v7.3.8 and Playwright Chromium. Tests used the previously validated local MongoDB snapshot.

| Check | Development | Built backend + Vite preview |
|---|---|---|
| HTTP health through proxy | 200 OK | OK |
| HTTP regression groups | 19/19 | 19/19 |
| Browser E2E tests | 7/7 | 7/7 |
| Playwright suite wall time | 6.1 s | 3.9 s |

Frontend typechecking and production build succeeded in prior logs. The above elapsed times are individual test runs, not a statistically controlled benchmark. Earlier failed browser runs occurred when the API was unreachable through Vite; tests later passed after correcting startup and loopback binding. No assertions were relaxed.

### Browser scenarios

| Scenario | Development | Built preview |
|---|---:|---:|
| Historical overview and comparisons | 1.3 s | 362 ms |
| Overview empty and reset | 565 ms | 448 ms |
| Invalid date range rejected | 502 ms | 275 ms |
| Daily timeline and UTC filter | 1.5 s | 1.3 s |
| Coverage pagination and missing values | 545 ms | 307 ms |
| Algorithm results and candidate filter | 437 ms | 257 ms |
| Mobile layout | 456 ms | 223 ms |

### Historical regression baseline

- 16 MongoDB collections, 6,579 mixed-grain documents (not unique events).
- Demolition scope: 1,117 incident records, 3,588 affected structures, 6,384 recorded displacement, 11 governorates.
- Protection scope: 1,064 records across three target camps, 4 destruction reports and 403 damage reports.
- Daily demolition/protection rows: 863/740. Monthly rows: 230/116.
- Regional context: 90 rows; both sources 32, demolition only 3, protection only 55.
- MinHash: 13 unverified candidate pairs from 143,577 possible pairs; two negative publication lags. Perfect retrieval metrics refer to exact Jaccard threshold comparison, not real-world linkage validation.
- CMS: ten selected domain terms in the dashboard; HLL: three scopes, combined exact/estimated/merged distinct-token count 4,981.

## Limits and outstanding handoff

Tests establish a local end-to-end demonstration for this historical snapshot, not universal correctness, cross-browser coverage, security certification, public deployment, or multi-machine reproducibility. Monthly and algorithm outputs require separate refresh; direct streaming changes to daily collections do not automatically update them. Missing coverage remains null. Source dates and scopes differ and are not evidence of verified individual displacement trajectories.

Before final merge: review source changes and both lockfiles, ensure secrets and generated files are excluded, have the Part 4 assignee run and review the handoff, and record actual contributions. Acknowledge AI-assisted coding and documentation. Fresh-clone reconstruction with permitted frozen inputs and final course report/video/presentation remain separate delivery tasks.
