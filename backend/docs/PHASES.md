# Approved phases and evidence

The user requires permission before each implementation phase. Phases 0 through 9 are complete locally. Hosted acceptance follows user deployment.

## Plan reconciliation

All six approved adjustments are recorded in the root implementation plan:

1. Remove the unsupported 100-point overall score cap.
2. Deliver streaming, readable tool traces and cart events in Phase 6.
3. Enforce separate normal/high-value acknowledgement stages and document the external-client trust boundary.
4. Distinguish ephemeral per-dish search prices from persistent whole-order contracts; test direct MCP persistence.
5. Scope evaluation tokens explicitly for MCP and required chat endpoints, excluding privileged web actions.
6. Add a separate real-client external-MCP acceptance suite beyond Genie evaluations.

## Phase 0

Implemented: separate backend/frontend structure, virtual environment created before dependency installation, pinned requirements, private `.env`, generated signing secret, documented `.env.example`, ignore rules, settings, application factory, bounded MongoDB lifecycle, health routes, request boundaries, JSON logs, test suite, CI and Render configuration.

Local validation on 2026-12-23 (Windows, Python 3.12.5):

- Ruff lint and formatting: passed (33 Python files formatted).
- Mypy: passed (20 application/script files).
- Pytest: 24 passed, 1 explicitly skipped, no warnings; current application statement coverage 91%.
- The skipped check requires `TEST_MONGODB_URI` and tests real MongoDB readiness. Mocked positive/negative readiness tests are not live-database evidence.
- `pip check`: no broken requirements.
- Actual local Uvicorn HTTP smoke check: `/healthz` returned 200; `/readyz` returned 503 with database credentials absent, as expected. The temporary server was stopped afterward.
- Local `.env` loads successfully. The generated secret was not displayed. Ignore rules were checked for `.env`, virtualenv, caches and frontend dependencies; `.env.example` and evaluation reports remain trackable.
- Linux CI and Render deployment are configured but have not run. GitHub and Render plugins were found in the directory but are not connected.

**Phase 0 status: complete for the revised local scope.** The user will deploy after project completion. Hosted checks are deferred to final deployment acceptance.

A read-only MongoDB `ping` succeeded using the URI configured in `backend/.env`.

## Phase 1

Validated the supplied JSON files and seeded 120 restaurants and 3,000 dishes into the configured MongoDB database. The 40 evaluation intents passed validation and remain on disk. The import flagged eight restaurant descriptions. Catalog repository reads omit raw descriptions.

The initial import inserted all records. The first rerun reported updates for every record. After switching to field updates by ID, two consecutive runs reported zero inserts and zero updates. A separate read-only check verified the counts, all 19 application indexes, and repository reads for restaurants, menus, and dishes. Ruff and mypy passed. Pytest reported 31 passes and one opt-in readiness test skipped. The MongoDB checks above ran separately against the configured database.

## Phase 2

Phase 2 delivered the shared policy, tighten-only constraints, declared and unverified allergen handling, totals, ETA, receipts, ranking, search explanations, and simulated order lifecycle. Commerce endpoints, transactional confirmation and cancellation, and agent consent enforcement are scheduled in later phases.

Local verification reported 49 passing tests, 95% statement coverage in the domain package, and one skipped opt-in MongoDB readiness test. The policy tests exercised all 3,000 supplied dishes across the four supported diets. Lint, formatting, type checking, dependency consistency, and dataset validation passed.

## Phase 3

Implemented signup, login, refresh rotation, logout, owned profiles, catalog metadata, and scoped MCP and evaluation credentials. Evaluation users and tokens expire. Auth request limits are stored in MongoDB. The schema adds a user-token listing index and a TTL index for rate limits. The authentication test provisions these indexes before running.

The complete suite passed all 55 tests against the MongoDB database configured for this workspace. The integration check covered cross-user token isolation, concurrent refresh rotation, expiry, origin checks, and scope restrictions. Lint, formatting, mypy, and dependency checks passed. CI is configured to repeat the checks against its own replica set. MCP and chat scope checks ran through the authorization service. Their network endpoints are scheduled for Phases 5 and 6.

## Phase 4

Implemented REST restaurant search, menus, cart edits and order limits, previews, transactional checkout, order history, simulated tracking, and cancellation. Checkout requires a delivery address for ordinary accounts. Isolated evaluation accounts can use the dataset's city centroid for simulated delivery. Rejected commerce mutations record action and error codes with a configurable retention period.

The full suite passed all 56 tests against the configured MongoDB database. Twenty concurrent placement attempts created one order and returned nineteen already-used errors. The checks also verified that replaced, expired, edited, and price-changed previews could not be used, that high-value orders needed the exact total, and that users could not track or cancel other users' orders. Ruff, formatting, mypy, and dependency checks passed. Hosted verification remains deferred.

## Phase 5

Implemented the eight typed tools at `/mcp` with per-request bearer verification, Host and Origin allowlists, and stateless Streamable HTTP using the official Python SDK 2.4.1. MCP handles catalog, cart, preview, checkout, and tracking through the same policies and transactions as REST. Raw restaurant descriptions are excluded. Searches can tighten and persist a cart contract.

The full suite reported **57 passing tests** against the configured MongoDB database. The official Python client exercised all eight tools over TCP, including forced legacy protocol mode. It verified unsafe and closed-dish rejection, persisted budgets, ownership boundaries, expired and reused confirmations, high-value acknowledgement, and token revocation. Inspector 2.13.0 passed strict tool discovery. Codex app-server 0.180.0-alpha.5.1 discovered all eight tools through its desktop host interface. This was a headless host check. Hosted verification remains deferred.

## Phase 6

Genie accepts web and evaluation credentials on its three chat endpoints. It persists conversation state in MongoDB, calls the actual MCP endpoint using a temporary user credential, and streams replies, tool traces, cart changes, receipts and usage. The consent gate runs before model extraction and requires separate approval of high totals.

The full suite passed 71 tests against MongoDB. The chat integration test passed again after adding numbered choice resolution. It covers session isolation, fallback, allergy acknowledgement, an edit disguised as consent, and staged high-value approval. Ruff, mypy and dependency checks passed. All 49 environment settings matched the example.

The configured Gemini and Groq text models appeared in their account model lists. In one local smoke test using supplied intent 1, Gemini Flash returned HTTP 504 twice. Flash-Lite omitted a required limit and then returned HTTP 503. Groq completed extraction. The preview showed ₹272 and a 20-minute estimate. The dataset confirmed a vegetarian dish with spice level at least 3 and no declared peanut. A later confirmation created a simulated order. This was a single smoke test. Phase 7 will measure the complete dataset.

## Phase 7

The evaluator ran the 40 supplied intents through the public chat API with temporary accounts, the configured model providers, MongoDB and the actual MCP service. An independent checker reads the raw catalog and verifies food, totals, consent and persisted snapshots. The baseline passed 31/40. The first rerun passed 21/40 during provider outages. The final full run passed 39/40 with zero constraint violations. The remaining dessert request passed its separate retest.

All 80 backend tests passed against MongoDB. Ruff, formatting, mypy and dependency checks passed. The local reports are saved in [evaluation evidence](eval/README.md). The workspace has no Git checkout, so each report records a source fingerprint. Hosted checks remain deferred.

## Phase 8

The backend now ranks usual dishes from each user's own order history, rebuilds a cart at current prices, and checks the current profile and saved limits. Authenticated order and chat streams publish simulated status changes and support reconnects. Group ordering uses expiring guest access, per-member restrictions, shared-item conflict checks, a per-person split and host-only confirmation.

The voice endpoint accepted a 9.44-second Hindi-English WAV and returned HTTP 200 with a Groq transcript. The recording came from [Hinglish by Ayushi Agarwal](https://huggingface.co/datasets/agarwalayushi/hinglish), with the [AI4Bharat Spoken Tutorial corpus](https://huggingface.co/datasets/ai4bharat/Spoken-Tutorial) credited as the source. The synthetic Sound voice was saved, but the test clip export failed. The live transcription and the food request were tested separately.

Genie processed a Hinglish request for two mild paneer portions under ₹300. The initial model interpretation treated the ingredient as a dish name. After the fix, the live chat test retained a ₹299 ceiling and a maximum spice level of 2. It reported ₹368 as the cheapest matching total in Bengaluru and placed no order. The voice consent tests covered a spoken affirmation and separate approval for a high total.

All 86 backend tests passed against MongoDB. Ruff, formatting, mypy and dependency checks passed. Both environment files cover all 53 settings. The frontend will supply transcript editing, audio playback and the amount confirmation control. Hosted checks remain deferred.

## Phase 9

External MCP orders support opt-in web approval. The optional OAuth flow supports pre-registered public clients, S256 PKCE, resource binding, rotating credentials and revocation. The local integration test exercised the consent API and real MCP client with isolated settings. OAuth remains disabled in the working environment until the frontend consent page and client callbacks are configured.

All 89 tests passed against MongoDB. Ruff, formatting, mypy and dependency checks passed. Both environment files cover all 55 settings. The dataset validated 120 restaurants, 3,000 dishes, 40 intents and eight flagged descriptions. The [standalone MCP check](eval/mcp-local.md) passed all eight tools, including R001 and D0001.

The [first Phase 9 run](eval/phase9/REPORT.md) passed 39/40. After correcting the budget interpretation, the [final local run](eval/phase9_final/REPORT.md) passed 40/40 with zero violations. Reports use source fingerprints because the workspace has no Git checkout. The [walkthrough](WALKTHROUGH.md) and [deployment handoff](SETUP.md#render-deployment) document the next steps.

## Backend audit

The 2026-12-25 audit checked the implementation plan and the supplied brief. REST and MCP now share persistent search limits. Genie remembers the last edited dish and handles relative spice changes. Blocked group actions and allergy overrides produce audit records. Evaluation carts and orders inherit the temporary user's expiry. City aliases, number words and dish terms are configurable.

All 90 tests passed with MongoDB. The initial readiness check timed out. It passed on retry and in the final suite. Ruff, formatting, mypy and dependency checks passed. The source dataset and backend JSON files match byte for byte. Both environment files cover all 55 settings. The [MCP check](eval/mcp-local.md) verified eight tools, eight flagged menus, saved limits and one order from 20 concurrent confirmation attempts. Integration tests also covered expiry, exact threshold boundaries, and real-client discovery. The projection test covered an unflagged instruction.

The [initial audit](eval/audit/REPORT.md) and [final verification](eval/audit_verified/REPORT.md) each passed 40 of 40 intents with zero violations. The final run used local search fallback for 15 intents, produced 29 simulated orders and matched the current source fingerprint.

## Final deployment acceptance

Pending the separately built frontend and user deployment. Verify hosted readiness, real-client MCP, live evaluations and frontend demonstrations. Record the public repository, hosted URLs and evidence after deployment.
