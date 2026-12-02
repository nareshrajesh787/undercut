# Error gallery

The six dry races 2024-2026 where M1's median remaining-time error at 50% distance is largest (SPEC §8.5). Causes are assigned by fixed rules from lake facts, listed in `src/undercut/eval/gallery.py`; "unexplained" means the rules found nothing. Source: `reports/lap_forecast_by_race.csv`.

| Race | Season | Error (s) | Cause | Evidence |
|---|---|---|---|---|
| Monaco Grand Prix | 2025 | 39.3 | unusual strategy | median 2 stops against 0 in 2 earlier race(s) here |
| Spanish Grand Prix | 2026 | 35.9 | unexplained | no red flag, rain, strategy or neutralization signal in the lake (median 1 stops) |
| Austrian Grand Prix | 2026 | 25.6 | safety car | 2 neutralization periods (VSC 2) covering 7 laps |
| Spanish Grand Prix | 2024 | 20.8 | rain | rain flag on 1.5% of laps; 0 laps on wet-weather tyres |
| Monaco Grand Prix | 2024 | 20.2 | red flag | 1 red-flag period(s), first on laps 1-1 |
| Miami Grand Prix | 2025 | 20.1 | rain | rain flag on 3.5% of laps; 0 laps on wet-weather tyres |
