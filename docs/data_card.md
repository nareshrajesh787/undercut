# Data card

## Source

Session-level JSON from `github.com/TracingInsights/<year>` (Apache-2.0), 2022 to 2026, fetched by sparse checkout at the commit SHAs pinned in `data/manifest.json` (SPEC §5.1). Only the eleven SPEC §5.1 patterns are checked out. Telemetry (`*_tel.json`), `images/`, `radio/` and `joblib/` are never fetched, and no F1 imagery or branding is used.

Unofficial data, not affiliated with Formula 1, the FIA or any team.

## Lake

`make data` writes six Parquet tables to `data/lake/` (`sessions`, `laps`, `stints`, `neutralizations`, `pit_stops`, `circuits`) plus `data/lake/_build.json`, which records the source SHAs the lake was built from. The lake is not committed (SPEC §5.3). Each table has a pandera contract in `src/undercut/ingest/contracts.py`.

Sessions covered: Race, Sprint, Qualifying, Practice 1-3. Only Race sessions carry `total_laps` and `start_utc`, because the other sessions' `session_info.json` is not in the sparse checkout.

## Reference counts (SPEC §5.4)

Observed counts are written by `make data` to `reports/data_counts.csv`, next to the SPEC reference values, for races starting before 2026-11-12 (the reference is "as of 2026-11-11"). The file is the source for any count quoted elsewhere. At the time of writing the relative difference is within the 1% tolerance for all four metrics, so no explanation of a difference is needed.

## Cleaning and known data quirks

- Clean-lap rules and `exclude_reason` priority: `src/undercut/ingest/clean.py`. A lap with no lap time is reported as `slow_outlier`.
- **Round numbers** are the rank of the race start time within a season over races actually held. `LayoutRound` in `corners.json` is not the calendar round (it repeats within a season and is sometimes `None`). Saudi Arabia 2026 was cancelled, so 2026 rounds run 1 to 22 over races held.
- **Event names are not circuits.** The 2026 "Bahrain Grand Prix" folder is Kuala Lumpur (circuit key 12). The 2026 "Spanish Grand Prix" is Madring and the "Barcelona Grand Prix" is Catalunya. Every join uses `circuit_key`.
- 2023 Hungarian Grand Prix Practice 1 contains rows with no driver. They are dropped in the parser and the count is logged.
- Red-flag and garage stoppages are removed from `pit_stops`: stops with a red-flag code on the in-lap or out-lap, and stops where either lap is more than 3 times the driver's clean median.
- Neutralizations are derived from per-lap track-status codes (`source = lap_status`), not from the session track-status time series.
- `deleted` laps (track limits) are not excluded: SPEC §5.4 does not list that as a cleaning rule.
- The raw JSON uses the string `"None"` for missing values.

## Not covered

Telemetry, radio, tyre-set identity and red-flag tyre changes (SPEC §5.5).
