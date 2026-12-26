# Genie evaluation

UTC date 2026-12-25 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `48fc2a0dc3cf0a3f1c99459b9cd05d575786f8b2448bc60c1e3a8aea0e35e655`

**40/40 tasks passed (100.0%).** 0 constraint violations. 29 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.5 |
| p50 / p95 elapsed ms | 8906 / 24640 |
| Input / output tokens | 20717 / 4745 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.011830 |
| Fallback attempts including retries | 33 |
| Local meal-search fallbacks | [14, 15, 16, 17, 35, 36, 37, 38] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 6 | 0 |
| gemini-3.5-flash-lite | 25 | 20 |
| openai/gpt-oss-120b | 8 | 6 |

Provider errors by reason

- http_503 × 1
- http_504 × 5
- missing_constraint × 5
- unavailable × 2

Rate-limited intents none. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| — | — | None |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 9609 |
| 2 | Mumbai | 108 | Pass | 270 | 10844 |
| 3 | Chennai | 0 | Pass | 231 | 11438 |
| 4 | Delhi | 319 | Pass | — | 1078 |
| 5 | Pune | 0 | Pass | 2860 | 12250 |
| 6 | Bengaluru | 0 | Pass | — | 8171 |
| 7 | Bengaluru | 169 | Pass | 341 | 16875 |
| 8 | Mumbai | 23 | Pass | 572 | 22375 |
| 9 | Delhi | 82 | Pass | 151 | 7922 |
| 10 | Hyderabad | 0 | Pass | 286 | 26484 |
| 11 | Pune | 365 | Pass | — | 953 |
| 12 | Chennai | 0 | Pass | 231 | 5656 |
| 13 | Bengaluru | 36 | Pass | 148 | 5453 |
| 14 | Mumbai | 166 | Pass | 338 | 19047 |
| 15 | Delhi | 0 | Pass | — | 15484 |
| 16 | Hyderabad | 127 | Pass | 270 | 4203 |
| 17 | Pune | 0 | Pass | 114 | 4453 |
| 18 | Chennai | 282 | Pass | — | 953 |
| 19 | Bengaluru | 0 | Pass | 92 | 5079 |
| 20 | Mumbai | 0 | Pass | — | 13750 |
| 21 | Delhi | 160 | Pass | 341 | 10062 |
| 22 | Hyderabad | 20 | Pass | 456 | 10922 |
| 23 | Pune | 105 | Pass | 272 | 12516 |
| 24 | Chennai | 0 | Pass | 272 | 19406 |
| 25 | Bengaluru | 358 | Pass | — | 922 |
| 26 | Mumbai | 0 | Pass | 136 | 13609 |
| 27 | Delhi | 22 | Pass | 126 | 8281 |
| 28 | Hyderabad | 138 | Pass | 286 | 24640 |
| 29 | Pune | 0 | Pass | — | 8906 |
| 30 | Chennai | 111 | Pass | 272 | 18750 |
| 31 | Bengaluru | 0 | Pass | 92 | 24953 |
| 32 | Mumbai | 276 | Pass | — | 922 |
| 33 | Delhi | 0 | Pass | 114 | 5203 |
| 34 | Hyderabad | 0 | Pass | — | 3719 |
| 35 | Pune | 202 | Pass | 286 | 19344 |
| 36 | Chennai | 26 | Pass | 544 | 17453 |
| 37 | Bengaluru | 133 | Pass | 148 | 3984 |
| 38 | Mumbai | 0 | Pass | 136 | 4313 |
| 39 | Delhi | 319 | Pass | — | 953 |
| 40 | Hyderabad | 0 | Pass | 286 | 5265 |
