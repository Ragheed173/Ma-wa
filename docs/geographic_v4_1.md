# Geographic intelligence — interaction update V4.1

Apply on top of the tested geographic V4 files. The downloaded `frontend/public/geography/west-bank.json` and original acquisition script remain unchanged. No new dependencies or database changes.

- Larger map viewport, optional governorate names, zoom controls centered on the selected governorate (not free pan), reset. Names are approximate polygon interior anchors, not city/camp coordinates; labels may overlap at low zoom.
- Legend shows integer ranges for the four positive-value classes, explicit zero and missing-data hatching. Share uses the selected measure and sum of observed filtered governorate totals, not population or rates.
- Coverage matrix shows calendar months between the first and last returned month, not an assertion of complete coverage. Absent rows are distinct from zero; the existing API return limit still applies.
- CSV export includes all returned context rows, not just the visible pagination page; missing values are blank, and source availability flags are separate columns.
- Two new Playwright tests cover zoom/name toggling/share and coverage matrix/download. Ten existing tests retained. TS/TSX transpilation syntax checked only; full typecheck, build, and live tests still required locally. No camp markers, external tiles, or new geographic data added.
