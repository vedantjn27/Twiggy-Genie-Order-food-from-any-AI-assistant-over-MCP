# Genie evaluation

UTC date 2026-12-24 · Primary provider gemini

Git SHA unavailable (no Git checkout)

Source SHA-256 `cd766d8f06e673fad2b19545448944dbc034f2be55639e357906726191a0dc69`

**1/1 tasks passed (100.0%).** 0 constraint violations. 1 simulated orders.

| Metric | Result |
|---|---:|
| Mean tool calls per intent | 8 |
| p50 / p95 elapsed ms | 19750 / 19750 |
| Input / output tokens | 974 / 72 |
| Free-tier cost (USD) | 0 |
| Standard list equivalent (USD) | 0.000472 |
| Fallback attempts including retries | 2 |
| Local meal-search fallbacks | None |

Free-tier cost assumes free-tier billing. The list estimate uses reported tokens and the pricing snapshot in the JSON. Failed requests can lack usage metadata.

| Model | Attempts | Valid extractions |
|---|---:|---:|
| gemini-3.8-flash | 1 | 0 |
| gemini-3.5-flash-lite | 2 | 1 |
| openai/gpt-oss-120b | 0 | 0 |

Provider errors by reason

- rate_limit × 1
- missing_constraint × 1

Rate-limited intents [27]. Rate-limited failures none.

## Failed tasks

| ID | City | Reason |
|---:|---|---|
| — | — | None |

## All intents

| ID | City | Matches | Outcome | Total (₹) | ms |
|---:|---|---:|---|---:|---:|
| 27 | Delhi | 22 | Pass | 126 | 19750 |
