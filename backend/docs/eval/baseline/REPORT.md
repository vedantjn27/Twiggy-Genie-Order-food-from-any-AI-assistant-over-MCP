# Genie evaluation

UTC date 2026-12-24 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `3b9ad0fd4b36f37b2341ea4e994a593bde9516c6d159fd54f86eb289d274e4f5`

**31/40 tasks passed (77.5%).** 0 constraint violations. 24 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 6.03 |
| p50 / p95 elapsed ms | 13375 / 34563 |
| Input / output tokens | 22133 / 6264 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.013189 |
| Fallback attempts including retries | 55 |
| Local meal-search fallbacks | None |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 14 | 0 |
| gemini-3.5-flash-lite | 33 | 22 |
| openai/gpt-oss-120b | 15 | 10 |

Provider errors by reason

- http_504 × 13
- missing_constraint × 6
- http_503 × 6
- unavailable × 5

Rate-limited intents none. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| 5 | Pune | high_value_path_not_exercised |
| 7 | Bengaluru | feasible_but_unfulfilled |
| 13 | Bengaluru | wrong_dish |
| 19 | Bengaluru | missing_refusal, unselected_alternative |
| 20 | Mumbai | unrelated_alternative |
| 21 | Delhi | feasible_but_unfulfilled |
| 27 | Delhi | wrong_dish |
| 28 | Hyderabad | LLM_UNAVAILABLE, feasible_but_unfulfilled |
| 35 | Pune | LLM_UNAVAILABLE, feasible_but_unfulfilled |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 1 | Bengaluru | 5 | Pass | 272 | 47297 |
| 2 | Mumbai | 108 | Pass | 270 | 8375 |
| 3 | Chennai | 0 | Pass | 231 | 28234 |
| 4 | Delhi | 319 | Pass | — | 703 |
| 5 | Pune | 0 | Fail | — | 9141 |
| 6 | Bengaluru | 0 | Pass | — | 31250 |
| 7 | Bengaluru | 169 | Fail | — | 22625 |
| 8 | Mumbai | 23 | Pass | 572 | 14204 |
| 9 | Delhi | 82 | Pass | 151 | 15094 |
| 10 | Hyderabad | 0 | Pass | 286 | 20641 |
| 11 | Pune | 365 | Pass | — | 687 |
| 12 | Chennai | 0 | Pass | 184 | 32062 |
| 13 | Bengaluru | 36 | Fail | 138 | 5547 |
| 14 | Mumbai | 166 | Pass | 204 | 20719 |
| 15 | Delhi | 0 | Pass | — | 2735 |
| 16 | Hyderabad | 127 | Pass | 270 | 13094 |
| 17 | Pune | 0 | Pass | 114 | 11860 |
| 18 | Chennai | 282 | Pass | — | 781 |
| 19 | Bengaluru | 0 | Fail | 341 | 34968 |
| 20 | Mumbai | 0 | Fail | — | 19547 |
| 21 | Delhi | 160 | Fail | — | 28406 |
| 22 | Hyderabad | 20 | Pass | 456 | 12406 |
| 23 | Pune | 105 | Pass | 272 | 31641 |
| 24 | Chennai | 0 | Pass | 228 | 24844 |
| 25 | Bengaluru | 358 | Pass | — | 703 |
| 26 | Mumbai | 0 | Pass | 136 | 5016 |
| 27 | Delhi | 22 | Fail | 114 | 5954 |
| 28 | Hyderabad | 138 | Fail | — | 31282 |
| 29 | Pune | 0 | Pass | — | 30687 |
| 30 | Chennai | 111 | Pass | 272 | 13375 |
| 31 | Bengaluru | 0 | Pass | 92 | 24703 |
| 32 | Mumbai | 276 | Pass | — | 797 |
| 33 | Delhi | 0 | Pass | 114 | 4500 |
| 34 | Hyderabad | 0 | Pass | — | 4375 |
| 35 | Pune | 202 | Fail | — | 31046 |
| 36 | Chennai | 26 | Pass | 544 | 34563 |
| 37 | Bengaluru | 133 | Pass | 148 | 13641 |
| 38 | Mumbai | 0 | Pass | 136 | 10297 |
| 39 | Delhi | 319 | Pass | — | 750 |
| 40 | Hyderabad | 0 | Pass | 286 | 9906 |
