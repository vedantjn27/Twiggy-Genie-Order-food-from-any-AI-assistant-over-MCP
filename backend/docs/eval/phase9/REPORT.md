# Genie evaluation

UTC date 2026-12-25 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `50ea7acccde51067327027967496d3910e4d21134e73544992898ac218864f0e`

**39/40 tasks passed (97.5%).** 0 constraint violations. 28 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.25 |
| p50 / p95 elapsed ms | 5547 / 25422 |
| Input / output tokens | 18886 / 4841 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.010930 |
| Fallback attempts including retries | 30 |
| Local meal-search fallbacks | [10, 12, 13, 14, 15, 16, 17, 27, 28, 29, 30, 31, 33] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 5 | 0 |
| gemini-3.5-flash-lite | 20 | 13 |
| openai/gpt-oss-120b | 10 | 8 |

Provider errors by reason

- rate_limit × 5
- missing_constraint × 7
- unavailable × 2

Rate-limited intents [1, 8, 19, 24, 36]. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| 5 | Pune | high_value_path_not_exercised |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 5593 |
| 2 | Mumbai | 108 | Pass | 270 | 11828 |
| 3 | Chennai | 0 | Pass | 231 | 11500 |
| 4 | Delhi | 319 | Pass | — | 953 |
| 5 | Pune | 0 | Fail | — | 11860 |
| 6 | Bengaluru | 0 | Pass | — | 8766 |
| 7 | Bengaluru | 169 | Pass | 341 | 26688 |
| 8 | Mumbai | 23 | Pass | 572 | 5328 |
| 9 | Delhi | 82 | Pass | 151 | 6235 |
| 10 | Hyderabad | 0 | Pass | 286 | 19859 |
| 11 | Pune | 365 | Pass | — | 1000 |
| 12 | Chennai | 0 | Pass | 231 | 3515 |
| 13 | Bengaluru | 36 | Pass | 148 | 4125 |
| 14 | Mumbai | 166 | Pass | 338 | 4656 |
| 15 | Delhi | 0 | Pass | — | 1703 |
| 16 | Hyderabad | 127 | Pass | 270 | 4312 |
| 17 | Pune | 0 | Pass | 114 | 4797 |
| 18 | Chennai | 282 | Pass | — | 1297 |
| 19 | Bengaluru | 0 | Pass | 92 | 5781 |
| 20 | Mumbai | 0 | Pass | — | 9438 |
| 21 | Delhi | 160 | Pass | 341 | 16469 |
| 22 | Hyderabad | 20 | Pass | 456 | 8766 |
| 23 | Pune | 105 | Pass | 272 | 25015 |
| 24 | Chennai | 0 | Pass | 272 | 5672 |
| 25 | Bengaluru | 358 | Pass | — | 1016 |
| 26 | Mumbai | 0 | Pass | 136 | 5735 |
| 27 | Delhi | 22 | Pass | 126 | 19593 |
| 28 | Hyderabad | 138 | Pass | 286 | 4468 |
| 29 | Pune | 0 | Pass | — | 1718 |
| 30 | Chennai | 111 | Pass | 272 | 4125 |
| 31 | Bengaluru | 0 | Pass | 92 | 4640 |
| 32 | Mumbai | 276 | Pass | — | 1078 |
| 33 | Delhi | 0 | Pass | 114 | 3672 |
| 34 | Hyderabad | 0 | Pass | — | 3390 |
| 35 | Pune | 202 | Pass | 286 | 25922 |
| 36 | Chennai | 26 | Pass | 544 | 10828 |
| 37 | Bengaluru | 133 | Pass | 148 | 12250 |
| 38 | Mumbai | 0 | Pass | 136 | 25422 |
| 39 | Delhi | 319 | Pass | — | 922 |
| 40 | Hyderabad | 0 | Pass | 286 | 5547 |
