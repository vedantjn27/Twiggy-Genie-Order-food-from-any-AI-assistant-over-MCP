# Genie evaluation

UTC date 2026-12-25 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `bd7bd7b6390b6cc8f77ce8a277d4c1e2f95eaf7c47940c54c68c10774bd19593`

**40/40 tasks passed (100.0%).** 0 constraint violations. 29 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.35 |
| p50 / p95 elapsed ms | 5688 / 22953 |
| Input / output tokens | 16945 / 3791 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.009350 |
| Fallback attempts including retries | 27 |
| Local meal-search fallbacks | [14, 15, 16, 17, 28, 29, 30, 31, 33, 34, 35, 36, 37, 38, 40] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 5 | 0 |
| gemini-3.5-flash-lite | 19 | 13 |
| openai/gpt-oss-120b | 8 | 6 |

Provider errors by reason

- unavailable × 3
- http_503 × 3
- missing_constraint × 5
- http_504 × 2

Rate-limited intents none. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| — | — | None |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 22953 |
| 2 | Mumbai | 108 | Pass | 270 | 8922 |
| 3 | Chennai | 0 | Pass | 231 | 12094 |
| 4 | Delhi | 319 | Pass | — | 938 |
| 5 | Pune | 0 | Pass | 2860 | 10906 |
| 6 | Bengaluru | 0 | Pass | — | 9141 |
| 7 | Bengaluru | 169 | Pass | 341 | 13719 |
| 8 | Mumbai | 23 | Pass | 572 | 10828 |
| 9 | Delhi | 82 | Pass | 151 | 12359 |
| 10 | Hyderabad | 0 | Pass | 286 | 25500 |
| 11 | Pune | 365 | Pass | — | 890 |
| 12 | Chennai | 0 | Pass | 231 | 4875 |
| 13 | Bengaluru | 36 | Pass | 148 | 5843 |
| 14 | Mumbai | 166 | Pass | 338 | 19000 |
| 15 | Delhi | 0 | Pass | — | 15687 |
| 16 | Hyderabad | 127 | Pass | 270 | 3907 |
| 17 | Pune | 0 | Pass | 114 | 4422 |
| 18 | Chennai | 282 | Pass | — | 875 |
| 19 | Bengaluru | 0 | Pass | 92 | 5125 |
| 20 | Mumbai | 0 | Pass | — | 9875 |
| 21 | Delhi | 160 | Pass | 341 | 13531 |
| 22 | Hyderabad | 20 | Pass | 456 | 14312 |
| 23 | Pune | 105 | Pass | 272 | 9265 |
| 24 | Chennai | 0 | Pass | 272 | 32219 |
| 25 | Bengaluru | 358 | Pass | — | 907 |
| 26 | Mumbai | 0 | Pass | 136 | 5235 |
| 27 | Delhi | 22 | Pass | 126 | 5688 |
| 28 | Hyderabad | 138 | Pass | 286 | 19015 |
| 29 | Pune | 0 | Pass | — | 1641 |
| 30 | Chennai | 111 | Pass | 272 | 3797 |
| 31 | Bengaluru | 0 | Pass | 92 | 4141 |
| 32 | Mumbai | 276 | Pass | — | 1000 |
| 33 | Delhi | 0 | Pass | 114 | 8641 |
| 34 | Hyderabad | 0 | Pass | — | 2000 |
| 35 | Pune | 202 | Pass | 286 | 17094 |
| 36 | Chennai | 26 | Pass | 544 | 3344 |
| 37 | Bengaluru | 133 | Pass | 148 | 3922 |
| 38 | Mumbai | 0 | Pass | 136 | 4234 |
| 39 | Delhi | 319 | Pass | — | 891 |
| 40 | Hyderabad | 0 | Pass | 286 | 3391 |
