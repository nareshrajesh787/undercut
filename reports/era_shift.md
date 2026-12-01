# Era-shift study (SPEC §8.4)

M1 forecast error on dry 2026 races under three settings: (a) priors from 2022-2025 only;
(b) priors updated race by race through 2026; (c) in-race updating only (vague shared
priors). Median over races per cutoff. Source: `era_shift.csv`; plot: `era_shift.png`.

![era shift](era_shift.png)

| setting | cutoff | races | lap RMSE (s) | remaining-time error (s) |
|---|---|---|---|---|
| a | 0.25 | 20 | 0.962 | 19.680 |
| a | 0.5 | 20 | 0.823 | 8.647 |
| a | 0.75 | 20 | 0.822 | 4.202 |
| b | 0.25 | 20 | 0.915 | 16.749 |
| b | 0.5 | 20 | 0.821 | 8.576 |
| b | 0.75 | 20 | 0.821 | 3.804 |
| c | 0.25 | 20 | 1.037 | 17.051 |
| c | 0.5 | 20 | 0.803 | 6.739 |
| c | 0.75 | 20 | 0.801 | 4.224 |

## Reading the table

- cutoff 0.25: lowest lap RMSE is setting (b) at 0.915 s.
- cutoff 0.5: lowest lap RMSE is setting (c) at 0.803 s.
- cutoff 0.75: lowest lap RMSE is setting (c) at 0.801 s.

How many laps of in-race data recover from the regulation change is read off where setting (c) meets setting (b); see the table.
