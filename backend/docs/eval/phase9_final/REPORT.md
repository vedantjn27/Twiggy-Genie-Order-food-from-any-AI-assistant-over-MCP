# Genie evaluation

UTC date 2026-12-25 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `182c3872f9eee4e02a231f4a6c7d44480a72130024d8a461713bbe6150e955a1`

**40/40 tasks passed (100.0%).** 0 constraint violations. 29 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.42 |
| p50 / p95 elapsed ms | 8906 / 21562 |
| Input / output tokens | 19046 / 4254 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.010658 |
| Fallback attempts including retries | 32 |
| Local meal-search fallbacks | [14, 15, 16, 17, 28, 29, 30, 31, 33, 34] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 6 | 0 |
| gemini-3.5-flash-lite | 24 | 18 |
| openai/gpt-oss-120b | 8 | 6 |

Provider errors by reason

- unavailable × 3
- http_503 × 2
- missing_constraint × 6
- http_504 × 3

Rate-limited intents none. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| — | — | None |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 20688 |
| 2 | Mumbai | 108 | Pass | 270 | 11859 |
| 3 | Chennai | 0 | Pass | 231 | 11750 |
| 4 | Delhi | 319 | Pass | — | 1219 |
| 5 | Pune | 0 | Pass | 2860 | 12563 |
| 6 | Bengaluru | 0 | Pass | — | 7329 |
| 7 | Bengaluru | 169 | Pass | 341 | 15672 |
| 8 | Mumbai | 23 | Pass | 572 | 12750 |
| 9 | Delhi | 82 | Pass | 151 | 14110 |
| 10 | Hyderabad | 0 | Pass | 286 | 19813 |
| 11 | Pune | 365 | Pass | — | 906 |
| 12 | Chennai | 0 | Pass | 231 | 4890 |
| 13 | Bengaluru | 36 | Pass | 148 | 6172 |
| 14 | Mumbai | 166 | Pass | 338 | 19063 |
| 15 | Delhi | 0 | Pass | — | 15750 |
| 16 | Hyderabad | 127 | Pass | 270 | 3797 |
| 17 | Pune | 0 | Pass | 114 | 4282 |
| 18 | Chennai | 282 | Pass | — | 891 |
| 19 | Bengaluru | 0 | Pass | 92 | 10344 |
| 20 | Mumbai | 0 | Pass | — | 6657 |
| 21 | Delhi | 160 | Pass | 341 | 12625 |
| 22 | Hyderabad | 20 | Pass | 456 | 12547 |
| 23 | Pune | 105 | Pass | 272 | 10297 |
| 24 | Chennai | 0 | Pass | 272 | 32125 |
| 25 | Bengaluru | 358 | Pass | — | 906 |
| 26 | Mumbai | 0 | Pass | 136 | 5000 |
| 27 | Delhi | 22 | Pass | 126 | 5875 |
| 28 | Hyderabad | 138 | Pass | 286 | 18875 |
| 29 | Pune | 0 | Pass | — | 1688 |
| 30 | Chennai | 111 | Pass | 272 | 3734 |
| 31 | Bengaluru | 0 | Pass | 92 | 4157 |
| 32 | Mumbai | 276 | Pass | — | 937 |
| 33 | Delhi | 0 | Pass | 114 | 8906 |
| 34 | Hyderabad | 0 | Pass | — | 1766 |
| 35 | Pune | 202 | Pass | 286 | 17843 |
| 36 | Chennai | 26 | Pass | 544 | 11141 |
| 37 | Bengaluru | 133 | Pass | 148 | 23859 |
| 38 | Mumbai | 0 | Pass | 136 | 21562 |
| 39 | Delhi | 319 | Pass | — | 953 |
| 40 | Hyderabad | 0 | Pass | 286 | 7641 |
