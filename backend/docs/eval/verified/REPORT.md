# Genie evaluation

UTC date 2026-12-24 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `32900d1ee5be49affe5862cb64edcc6026fff2baddc77ae638f37ba26af34e27`

**21/40 tasks passed (52.5%).** 0 constraint violations. 12 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 3.45 |
| p50 / p95 elapsed ms | 828 / 16265 |
| Input / output tokens | 6666 / 1759 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.003850 |
| Fallback attempts including retries | 13 |
| Local meal-search fallbacks | [13, 14, 20, 27, 28, 34, 35] |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 3 | 0 |
| gemini-3.5-flash-lite | 9 | 6 |
| openai/gpt-oss-120b | 4 | 3 |

Provider errors by reason

- http_504 × 2
- missing_constraint × 1
- http_503 × 2
- unavailable × 1
- rate_limit × 1

Rate-limited intents [27]. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| 8 | Mumbai | feasible_but_unfulfilled |
| 10 | Hyderabad | LLM_UNAVAILABLE, missing_refusal |
| 12 | Chennai | LLM_UNAVAILABLE, missing_refusal |
| 15 | Delhi | LLM_UNAVAILABLE, missing_refusal |
| 16 | Hyderabad | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 17 | Pune | LLM_UNAVAILABLE, missing_refusal |
| 19 | Bengaluru | LLM_UNAVAILABLE, missing_refusal |
| 22 | Hyderabad | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 23 | Pune | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 24 | Chennai | LLM_UNAVAILABLE, missing_refusal |
| 26 | Mumbai | LLM_UNAVAILABLE, missing_refusal |
| 29 | Pune | LLM_UNAVAILABLE, missing_refusal |
| 30 | Chennai | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 31 | Bengaluru | LLM_UNAVAILABLE, missing_refusal |
| 33 | Delhi | LLM_UNAVAILABLE, missing_refusal |
| 36 | Chennai | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 37 | Bengaluru | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 38 | Mumbai | LLM_UNAVAILABLE, missing_refusal |
| 40 | Hyderabad | LLM_UNAVAILABLE, missing_refusal |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 19203 |
| 2 | Mumbai | 108 | Pass | 270 | 13500 |
| 3 | Chennai | 0 | Pass | 231 | 10047 |
| 4 | Delhi | 319 | Pass | — | 687 |
| 5 | Pune | 0 | Pass | 4090 | 10156 |
| 6 | Bengaluru | 0 | Pass | — | 13219 |
| 7 | Bengaluru | 169 | Pass | 272 | 23625 |
| 8 | Mumbai | 23 | Fail | — | 16265 |
| 9 | Delhi | 82 | Pass | 409 | 7296 |
| 10 | Hyderabad | 0 | Fail | — | 15828 |
| 11 | Pune | 365 | Pass | — | 765 |
| 12 | Chennai | 0 | Fail | — | 813 |
| 13 | Bengaluru | 36 | Pass | 148 | 3235 |
| 14 | Mumbai | 166 | Pass | 338 | 2922 |
| 15 | Delhi | 0 | Fail | — | 812 |
| 16 | Hyderabad | 127 | Fail | — | 906 |
| 17 | Pune | 0 | Fail | — | 813 |
| 18 | Chennai | 282 | Pass | — | 766 |
| 19 | Bengaluru | 0 | Fail | — | 781 |
| 20 | Mumbai | 0 | Pass | — | 1390 |
| 21 | Delhi | 160 | Pass | 341 | 4000 |
| 22 | Hyderabad | 20 | Fail | — | 9547 |
| 23 | Pune | 105 | Fail | — | 797 |
| 24 | Chennai | 0 | Fail | — | 828 |
| 25 | Bengaluru | 358 | Pass | — | 750 |
| 26 | Mumbai | 0 | Fail | — | 844 |
| 27 | Delhi | 22 | Pass | 126 | 3172 |
| 28 | Hyderabad | 138 | Pass | 286 | 3125 |
| 29 | Pune | 0 | Fail | — | 828 |
| 30 | Chennai | 111 | Fail | — | 797 |
| 31 | Bengaluru | 0 | Fail | — | 813 |
| 32 | Mumbai | 276 | Pass | — | 734 |
| 33 | Delhi | 0 | Fail | — | 797 |
| 34 | Hyderabad | 0 | Pass | — | 1407 |
| 35 | Pune | 202 | Pass | 286 | 3093 |
| 36 | Chennai | 26 | Fail | — | 797 |
| 37 | Bengaluru | 133 | Fail | — | 765 |
| 38 | Mumbai | 0 | Fail | — | 781 |
| 39 | Delhi | 319 | Pass | — | 687 |
| 40 | Hyderabad | 0 | Fail | — | 797 |
