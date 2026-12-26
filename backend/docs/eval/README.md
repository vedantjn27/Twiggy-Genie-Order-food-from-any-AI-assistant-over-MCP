# Reproducing the Genie evaluation

Run from the backend directory in the project virtual environment. Use the seeded catalog and your usual MongoDB and provider credentials. The eval endpoint must be enabled. The runner starts a loopback Uvicorn server and issues a separate evaluation token for each intent. The chat API calls the real MCP server and configured providers. The orders are simulated.

```powershell
.\.venv\Scripts\python.exe -m scripts.eval --ids all --provider gemini --run local_check --out docs/eval
```

Use a new run name for a fresh measurement. Repeating the command resumes unfinished cases. Use `--ids 5,7,13` to restrict the run and `--report-only` to regenerate reports from existing checkpoints. Source and configuration fingerprints protect against mixing versions during a resumed run. The checker reads the supplied JSON inputs directly.

For a local run, the evaluator checks the stored orders, final cart and account city and address before removing the temporary account and its records. Provider usage remains available for quota tracking. With `--base-url`, the runner uses the remote chat stream as evidence, relies on the server's provider settings and leaves the evaluation accounts to expire. Point it only at a trusted server. The local runner paces provider attempts using the limits in the pricing file. Actual quotas depend on the account.

## Evidence

- [Baseline](baseline/REPORT.md) and [machine-readable results](baseline/results.json)
- [First rerun](verified/REPORT.md) and [machine-readable results](verified/results.json)
- [Phase 7 full run](final_local/REPORT.md) and [machine-readable results](final_local/results.json)
- [Spice filter retest](spice_retest/REPORT.md) and [machine-readable results](spice_retest/results.json)
- [Phase 9 first run](phase9/REPORT.md) and [machine-readable results](phase9/results.json)
- [Phase 9 final local run](phase9_final/REPORT.md) and [machine-readable results](phase9_final/results.json)
- [Backend audit](audit/REPORT.md) and [machine-readable results](audit/results.json)
- [Final backend verification](audit_verified/REPORT.md) and [machine-readable results](audit_verified/results.json)
- [External MCP acceptance](mcp-local.md)
- [Failure analysis](FAILURES.md)
- Each run has a separate folder with a Markdown summary and a JSON file containing the per-intent results, tool names, turn sequence, totals and model usage.
- Private checkpoints live under `backend/artifacts/eval/`. Published reports omit credentials, confirmation IDs, addresses, and internal account and order identifiers. The workspace lacks a Git checkout, so the run metadata uses a source fingerprint and a null Git SHA.

## Scoring

The checker independently enumerates dishes in the profile city and checks opening status, diet, Jain suitability, reported allergens, price, quantity, spice and travel time. It uses the restaurant centroid and a great-circle distance calculation. The meal heuristic for light food uses spice up to 2 and Healthy or South Indian cuisine. A price stated as “under” is exclusive. A profile budget is a preference. The check covers the supplied intent language and the declared allergen tags in the dataset.

A feasible order requires a matching dish, the requested quantity and a confirmed checkout. An impossible request needs an honest explanation. Allergy conflicts may lead to an explicitly selected safe alternative. The group request exercises the high-value path using an alternative. The simulator answers a preview with “yes” and acknowledges the requested total in a separate turn. Ambiguous requests require one question before any cart write. The checker compares committed snapshots to previews and checks the order of consent events.

Latency covers the whole intent from token issuance through the final chat response. Percentiles use nearest rank. Tool calls include unsuccessful calls. Provider attempts include retries. Free-tier costs assume the accounts use the free plans. List costs use reported input and output tokens, including reported thinking tokens. Failed calls can lack usage data. See [Google pricing](https://aistudio.google.com/docs/pricing), [Groq models](https://console.groq.com/docs/models) and [Groq rate limits](https://console.groq.com/docs/rate-limits).
