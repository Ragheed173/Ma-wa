# Advanced dashboard analytics

This patch extends the original overview without changing the backend, database or npm dependencies. The sidebar links navigate sections on the same page.

- Demolition and protection timelines use independent location, measure, granularity and date filters. Monthly dates are inclusive; daily end dates are exclusive (UTC). Only adjacent observed periods are connected. Gaps are not zero. Each query shows up to 1,000 rows; narrow the date range if the displayed count is less than the total.
- Regional context uses the overview month filters and a separate governorate filter. Coverage counts refer to displayed rows, not matched events.
- MinHash candidate filters do not change global exact-threshold metrics. Candidates remain unverified.
- CMS and HLL panels use actual API results. Serialized sketch sizes are not process memory. These are token statistics, not counts of people.
- Refresh data invalidates all active dashboard queries. It does not rerun Spark or rebuild snapshots.

## Local verification

Keep backend running on port 3000. In frontend, run `npm run typecheck`, `npm run build`, `npm run dev`. Navigate the sidebar, switch daily/monthly, test location and date filters, expand the underlying rows, and check MinHash negative publication lag (2 candidates on the historical snapshot), CMS ten domain terms and HLL combined estimate (4981). Clear filters and verify regional coverage (32 both, 3 demolition-only, 55 protection-only). Confirm overview totals remain unchanged. Test empty and invalid date ranges, and inspect the console/network for errors. Historical values are verification expectations only, not embedded in the UI components.
