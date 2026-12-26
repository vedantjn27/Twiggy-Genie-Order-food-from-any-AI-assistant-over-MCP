# Genie evaluation

UTC date 2026-12-24 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `9a9ed3e7c069c9f18762be20b57bc70d5c2da1b46f1bdd2153c30a6e36e45d28`

**39/40 tasks passed (97.5%).** 0 constraint violations. 28 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.2 |
| p50 / p95 elapsed ms | 3234 / 25094 |
| Input / output tokens | 13209 / 4144 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.010377 |
| Fallback attempts including retries | 22 |
| Local meal-search fallbacks | [13, 14, 15, 16, 17, 19, 20, 21, 22, 23, 30, 31, 33, 34, 35, 36, 37, 38, 40] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 5 | 0 |
| gemini-3.5-flash-lite | 13 | 9 |
| openai/gpt-oss-120b | 8 | 6 |

Provider errors by reason

- missing_constraint × 4
- unavailable × 3
- http_504 × 1
- http_503 × 1
- rate_limit × 2

Rate-limited intents [14, 28]. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| 27 | Delhi | feasible_but_unfulfilled |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 25094 |
| 2 | Mumbai | 108 | Pass | 270 | 11875 |
| 3 | Chennai | 0 | Pass | 231 | 11875 |
| 4 | Delhi | 319 | Pass | — | 797 |
| 5 | Pune | 0 | Pass | 4090 | 11250 |
| 6 | Bengaluru | 0 | Pass | — | 9625 |
| 7 | Bengaluru | 169 | Pass | 341 | 13375 |
| 8 | Mumbai | 23 | Pass | 572 | 17421 |
| 9 | Delhi | 82 | Pass | 409 | 25875 |
| 10 | Hyderabad | 0 | Pass | 286 | 5829 |
| 11 | Pune | 365 | Pass | — | 797 |
| 12 | Chennai | 0 | Pass | 184 | 4687 |
| 13 | Bengaluru | 36 | Pass | 148 | 18265 |
| 14 | Mumbai | 166 | Pass | 338 | 3328 |
| 15 | Delhi | 0 | Pass | — | 1266 |
| 16 | Hyderabad | 127 | Pass | 270 | 2937 |
| 17 | Pune | 0 | Pass | 114 | 3329 |
| 18 | Chennai | 282 | Pass | — | 718 |
| 19 | Bengaluru | 0 | Pass | 92 | 2813 |
| 20 | Mumbai | 0 | Pass | — | 1359 |
| 21 | Delhi | 160 | Pass | 341 | 3031 |
| 22 | Hyderabad | 20 | Pass | 456 | 2578 |
| 23 | Pune | 105 | Pass | 272 | 3156 |
| 24 | Chennai | 0 | Pass | 228 | 7984 |
| 25 | Bengaluru | 358 | Pass | — | 781 |
| 26 | Mumbai | 0 | Pass | 136 | 6875 |
| 27 | Delhi | 22 | Fail | — | 26984 |
| 28 | Hyderabad | 138 | Pass | 286 | 6969 |
| 29 | Pune | 0 | Pass | — | 4562 |
| 30 | Chennai | 111 | Pass | 272 | 18078 |
| 31 | Bengaluru | 0 | Pass | 92 | 3234 |
| 32 | Mumbai | 276 | Pass | — | 735 |
| 33 | Delhi | 0 | Pass | 114 | 2547 |
| 34 | Hyderabad | 0 | Pass | — | 1391 |
| 35 | Pune | 202 | Pass | 286 | 2860 |
| 36 | Chennai | 26 | Pass | 544 | 2609 |
| 37 | Bengaluru | 133 | Pass | 148 | 3140 |
| 38 | Mumbai | 0 | Pass | 136 | 3360 |
| 39 | Delhi | 319 | Pass | — | 719 |
| 40 | Hyderabad | 0 | Pass | 286 | 2844 |
