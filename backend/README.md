# Twiggy Genie backend

## Run locally (PowerShell)

Use Python 3.12. From the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# First-time setup only; do not overwrite an existing .env:
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.generate_secret
# After configuring MongoDB and provider credentials
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

The initial workspace setup already creates `.venv`, installs dependencies, and generates `JWT_SECRET` in `.env`; skip those steps when using this prepared workspace. Calling the virtual environment's Python directly avoids PowerShell activation-policy changes. On Linux/macOS use `.venv/bin/python` instead.

`GET /healthz` returns `{"status":"ok"}` for a running process. `GET /readyz` returns `{"status":"ready"}` only after a real MongoDB ping. With no database configured in development, readiness returns HTTP 503. Production refuses to start without MongoDB configuration, a generated JWT secret, HTTPS public URL, and a matching trusted hostname. Database outages return 503 readiness while liveness remains available.

`.env.example` documents every setting. `.env` is ignored by Git. [SETUP.md](docs/SETUP.md) explains credentials, JSON list settings, and deployment. The authentication endpoints issue access tokens using the private JWT signing secret.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```

The real-database readiness test runs only with `TEST_MONGODB_URI` set in the process environment. CI supplies a real MongoDB service for that test. Catalog seeding requires a replica set or sharded cluster, such as MongoDB Atlas.

The final local suite passed **90 tests** against MongoDB, including readiness, REST, chat, OAuth and MCP over HTTP. Ruff, formatting, mypy and `pip check` passed. The [phase tracker](docs/PHASES.md) records earlier results and the hosted checks.

## Dependencies

`requirements.in` holds direct runtime pins. `requirements.txt` pins transitive dependency versions. Development equivalents include the test, lint, type-check and lock tooling. The backend uses the official MCP, Google Gen AI, and Groq SDKs.

To deliberately regenerate locks inside the virtual environment:

```powershell
.\.venv\Scripts\python.exe -m piptools compile --strip-extras --output-file requirements.txt requirements.in
.\.venv\Scripts\python.exe -m piptools compile --allow-unsafe --strip-extras --output-file requirements-dev.txt requirements-dev.in
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Re-run checks after changing dependencies. CI validates Linux installation separately from local Windows checks.

## Implemented scope and limitations

From `backend`, use the virtual environment's Python to run `python -m scripts.seed --validate-only`. Run `python -m scripts.seed` to create indexes and load the catalog into the database selected by `MONGODB_URI` and `MONGODB_DB`. Both catalog collections are written in one transaction. The command reports inserts and updates. A rerun with identical input should report zero for both. Use a dedicated Twiggy database. The command rejects catalog IDs outside the supplied dataset.

Health, authentication, profile, token management, evaluation-token issuance, commerce, MCP, and Genie chat routes are available.

The backend uses shared domain rules for diet, allergens, city, opening hours, cart totals, safety receipts, search explanations, and simulated delivery status. Enable `ENFORCE_OPEN_HOURS` to apply local hours in Asia/Kolkata, including overnight hours. The dataset's closed flag always blocks ordering. Tax is calculated on the item subtotal and rounded to the nearest rupee, with ties rounded up.

Genie uses the same MCP tools as external clients. The final local evaluation passed **40/40 tasks** with **zero constraint violations** and 29 simulated orders. Local search handled 15 intents after provider failures. The run averaged 6.35 tool calls per intent, with p50 latency of 5.688 seconds and p95 of 22.953 seconds. Reported usage cost an estimated US$0 on free tiers, equivalent to US$0.009350 at standard rates. [Report](docs/eval/audit_verified/REPORT.md) · [Failure analysis](docs/eval/FAILURES.md) · [Phase tracker](docs/PHASES.md)

The backend uses the supplied dataset, cash-on-delivery only, and simulated tracking. Declared allergens cannot establish kitchen cross-contact safety. Delivery estimates use preparation and travel time. Provider terms and retention policies apply to prompts and voice recordings.

The local API is `http://localhost:8000` and its MCP endpoint is `http://localhost:8000/mcp`. Hosted URLs will be recorded after deployment. See the [walkthrough](docs/WALKTHROUGH.md) and [deployment handoff](docs/SETUP.md#render-deployment).

Language aliases and number words come from `config/language.yaml`. Cuisine and ingredient mappings live in `config/catalog.yaml`. Evaluation carts and orders expire with their temporary account.

## Account and token API

Run `python -m scripts.seed` with the virtual environment's Python before starting a new database. This creates the unique and TTL indexes and loads the supported cities. Signup takes `email`, `name`, and `password`. Login takes `email` and `password`. Both return an access bearer and set a refresh cookie. Passwords require 15–128 characters.

Keep the access bearer in memory on the frontend. Use `Authorization: Bearer …` for `/api/profile` and `/api/tokens`. For refresh and logout, the browser sends the Secure HTTP-only cookie and an allowed `Origin`. Use HTTPS and an explicit frontend origin for browser sessions. Cross-origin wildcard mode disables credentialed CORS.

- `PUT /api/profile` replaces diet, city, allergens, address, and default budget. Supply all the fields you want to retain. A saved update increments the profile version.
- `POST /api/tokens` takes a `label` and returns the secret once. `GET /api/tokens` returns active metadata and an optional `next_cursor` for the `before` query parameter. `DELETE /api/tokens` takes the token's `id`.
- `GET /api/meta` provides catalog cities and cuisines, supported diets and allergens, and acknowledgement thresholds.

Get an isolated evaluation bearer from the local API after seeding. Use JSON with `diet`, `city`, and optional `allergens` and `budget`. The response is exactly `{"token":"…"}`. The token works against the MCP endpoint and Genie chat routes.

```bash
curl -fsS http://localhost:8000/api/eval/token -H 'Content-Type: application/json' \
  -d '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}'
```

```powershell
$payload = @{diet = 'veg'; city = 'Bengaluru'; allergens = @('peanut'); budget = 500} | ConvertTo-Json
$evaluation = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/eval/token' -ContentType 'application/json' -Body $payload
```

Run auth integration tests only against a database you are authorized to test. Set `TEST_AUTH_MONGODB_URI` and `TEST_AUTH_MONGODB_DB` for a replica set. The test provisions the catalog when its database is empty, then cleans up the test accounts and credentials. CI starts an isolated replica set for these tests.

## REST commerce

Use a browser access bearer. The user needs a city and diet to browse or order, and a delivery address for checkout. Delivery uses the city's restaurant centroid when the address has no coordinates. These estimates are marked approximate.

| Action | Route and input |
|---|---|
| Browse | `GET /api/restaurants` with optional `q`, `dish_query`, `cuisine`, `veg`, `max_price`, `min_rating`, `max_eta`, spice limits, `light`, `open_only`, `sort`, `cursor`, and `limit` |
| Search and save limits | `POST /api/restaurants/search` with JSON filters, `quantity`, `max_eta_minutes` and optional `constraints` |
| Menu | `GET /api/restaurants/{id}/menu` with optional `dish_query` and `include_blocked` |
| View or add | `GET /api/cart/items`; `POST /api/cart/items` with `dish_id`, `quantity`, optional `mode`, `replace_cart`, `replace_dish_id`, and `constraints` |
| Edit or remove | `PATCH /api/cart/items/{dish_id}` with `quantity`; `DELETE /api/cart/items/{dish_id}` |
| Clear cart or limit | `DELETE /api/cart`; `DELETE /api/cart/constraints/{key}` |
| Preview | `POST /api/orders/preview`, optionally with `acknowledge_unverifiable` |
| Place | `POST /api/orders` with `confirmation_id` and `acknowledged_total` when required |
| Track or cancel | `GET /api/orders/{id}`; `POST /api/orders/{id}/cancel` |
| Order history | `GET /api/orders` with optional `cursor` and `limit` |

Use the POST search to save a budget, ETA ceiling, spice bounds, diet, or allergy restrictions. The server tightens the cart contract before matching dishes, even for an empty result. GET browsing is read-only. Search `max_price` limits the price of a single dish. The cart's `constraints.max_total` limits the full order, including fee and tax. Other cart limits also survive item edits. Failed edits leave the saved cart intact. Browsing with `open_only=false` can display closed restaurants without orderable dishes.

A new preview replaces the previous confirmation. Editing the cart or profile invalidates an outstanding preview. For a high-value order, confirm the exact total from the latest preview. A confirmation can place only one order. Tracking is simulated from recorded timestamps, and cancellation is available through the accepted state.

## Preference memory and tracking

Use the web bearer for `GET /api/preferences/usuals`. Results rank the user's own non-cancelled orders by repeat count and recency. The response includes the last quantity, current price, changes, and any reasons a dish is blocked. Group orders contribute only host-attributed items. To rebuild the cart, send `dish_id` and the current `expected_version` to `POST /api/preferences/usuals/reorder`. Explicitly set `replace_cart` for a nonempty cart. Genie also understands “my usual from” followed by a restaurant name. Reordering checks current prices, profile and cart limits and still requires checkout approval.

Use authenticated fetch for `GET /api/orders/{order_id}/events` or `GET /api/chat/sessions/{session_id}/events`. Both emit `order_status` with an SSE ID of the form `order_id:status`. Reconnect with `Last-Event-ID` to suppress duplicates and receive the current state if it changed while offline. Order streams close after delivery or cancellation. The chat stream follows the session's tracked order across turns and remains open for later orders. The chat endpoints accept chat-scoped credentials. The order endpoint requires the owner's web bearer.

## Voice input

Post one multipart `file` to `/api/voice/transcribe` with the web bearer. Use WebM, Ogg, MP4 or WAV up to 10 MiB and 60 seconds. The backend decodes the recording in memory, sends speech to Groq Whisper or Gemini on fallback, and returns `text`, `language` and `provider`. Display the transcript for editing before sending it to chat with `input_mode` set to `voice`. The browser can speak the `speech_text` event with speech synthesis.

A spoken affirmation can approve a normal preview. For high totals, display the amount in a separate confirmation control. Submit the exact `acknowledged_total` as a separate action. The server rejects a voice-mode amount field. The frontend supplies the tap interaction.

## Group ordering

The host uses a web bearer and posts `restaurant_id` to `/api/groups`. Share the returned code privately. Guests post `code`, `name`, `diet` and `allergens` to `/api/groups/join`. The response contains a guest bearer valid only for that group. The code and guest access expire together after at most two hours. MongoDB removes expired records using the groups TTL index.

Use `/api/groups/{group_id}` as the base for the following routes. Each change includes the latest `expected_version`. Reload after a conflict.

| Route | Action |
|---|---|
| GET base path | View members, attributed items, conflicts and status |
| GET `/menu` | View the caller's available dishes and shared eligibility |
| PUT `/items` | Set the caller's `dish_id`, `quantity` and `shared` flag. Zero removes the line |
| PUT `/members/{member_id}/items` | Host removal of a member's line with quantity zero |
| POST `/leave` | Guest leaves an open group and removes their lines |
| POST `/lock` or `/unlock` | Host freezes or reopens the group. Unlocking invalidates approval |
| POST `/preview` | Host checks conflicts and reviews receipt, split and expiring confirmation. Acknowledge unverifiable allergies when prompted |
| POST `/confirm` | Host submits `confirmation_id` and the exact `acknowledged_total` for high totals |

Personal portions are charged to their owners. Shared food, fees and tax are split evenly, with any remaining rupees assigned in join order. Checkout rechecks current prices and member restrictions and creates a single simulated order for the host. The group has its own cart.

## Connect an MCP client

Start the seeded API with the Uvicorn command above. Use `http://localhost:8000/mcp` with Streamable HTTP and `Authorization: Bearer …`. Issue a personal credential with `POST /api/tokens` or use the isolated evaluation credential from the example above. Avoid putting tokens in URLs or shared configuration files.

For MCP Inspector, select Streamable HTTP and set the Authorization header in the connection settings. The CLI can list tools using the evaluation variable from the earlier example. [Inspector CLI documentation](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector/cli)

```powershell
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --method tools/list --strict --header "Authorization: Bearer $($evaluation.token)"
```

For Codex, make `TWIGGY_MCP_TOKEN` available to the process and add this configuration. [Codex MCP configuration](https://learn.chatgpt.com/docs/extend/mcp)

```toml
[mcp_servers.twiggy]
url = "http://localhost:8000/mcp"
bearer_token_env_var = "TWIGGY_MCP_TOKEN"
default_tools_approval_mode = "writes"
```

For Cursor's Streamable HTTP client, configure `mcp.json` with a token taken from the application's environment. [Cursor MCP documentation](https://cursor.com/docs/context/mcp)

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://localhost:8000/mcp",
      "headers": {"Authorization": "Bearer ${env:TWIGGY_MCP_TOKEN}"}
    }
  }
}
```

For a stdio bridge, use this alternative Codex configuration with the token in the process environment. Use one configuration per server name. [mcp-remote documentation](https://github.com/geelen/mcp-remote)

```toml
[mcp_servers.twiggy]
command = "npx"
args = ["-y", "mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization: Bearer ${TWIGGY_MCP_TOKEN}"]
env_vars = ["TWIGGY_MCP_TOKEN"]
```

Use `constraints.max_total` for a whole-order budget. `max_price` filters individual dishes. Search tightens the stored cart contract when it receives `constraints`, including searches with no results. An assistant should show the preview and ask for explicit consent before calling `place_order`. For a high-value total it must also ask for a separate, amount-specific acknowledgement. The server validates the confirmation and exact amount, but cannot verify the external client's conversation.

Run the standalone MCP acceptance check against the intended test server. It creates isolated evaluation accounts and simulated orders. Use a seeded test database and run while the selected Bengaluru test restaurant is open if enforcing opening hours.

```powershell
.\.venv\Scripts\python.exe -m scripts.check_mcp --base-url http://localhost:8000 --out docs/eval/mcp-local.md
```

The MongoDB integration suite runs the same checks against a temporary local Uvicorn server and removes its test accounts and records. It also checks Host and Origin rejection, expiry, revocation, and the exact endpoint path.

## Phone approval and optional OAuth

Use a web JWT to send `{"phone_approval":true}` to `PUT /api/profile/phone-approval`. This setting defaults to false. An external MCP placement then returns `APPROVAL_PENDING` with an approval ID. Use `GET /api/approvals` to retrieve the active request, its receipt and total. The owner can post to `/api/approvals/{approval_id}/reject` or `/api/approvals/{approval_id}/approve`. For approval send a JSON object, adding `acknowledged_total` for a high total and `acknowledge_unverifiable` for unverified allergies. Approval places the order exactly once. A profile change, new preview, edited cart or revoked grant invalidates the request.

OAuth is disabled until both `OAUTH_CLIENTS` and `OAUTH_CONSENT_URL` are configured. The backend supports pre-registered public clients and S256 PKCE, with the MCP resource bound to `PUBLIC_BASE_URL/mcp`. The frontend consent screen reads `request_id` from the redirect and uses a web JWT to fetch `GET /api/oauth/requests/{request_id}`. Show the client ID, callback, scope and resource. After a user decision, post `{"allow":true}` or `{"allow":false}` to that same URL and navigate to the returned `redirect_uri`. The client exchanges its code at `/token` and can revoke access at `/revoke`. [MCP authorization specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)

## Genie chat

Use the browser access bearer or the isolated evaluation bearer. Start the API on the configured `PORT` so Genie can connect to `http://127.0.0.1:$PORT/mcp`. The host allowlists must permit loopback. For a new database, run the seed command to provision the indexes.

1. `POST /api/chat/sessions` creates a session and returns its `id`.
2. `GET /api/chat/sessions/{id}` returns the user's recent history, current state, focus IDs, and pending amount or expiry.
3. `POST /api/chat/sessions/{id}/messages` accepts `{"text":"…"}` and streams SSE. The browser should use authenticated fetch and read each `event:` and JSON `data:` pair. A heartbeat comment arrives after 15 seconds of inactivity.

Render `tool_start` and `tool_end` as a trace. Use `cart_updated` and `constraints_updated` for the live cart, `options` and `clarify` for choices, and `blocked` for policy explanations. Concatenate `token.text` fragments into the reply. `provider` identifies fallback. The stream ends with `done` and usage, including after an `error`.

Show the `allergy_warning` receipt before sending `{"acknowledge_unverifiable":true}` as a separate turn. Show the `preview` receipt, cart, delivery address and total before asking for confirmation. The user can then send `{"text":"yes"}`. For a high total, show the separate `high_value_ack` prompt and send `{"acknowledged_total":2450}` with the actual displayed amount, or take a separate typed amount confirmation. Handle `order_placed` and `tracking` as simulated order updates.

Configured providers receive a structured request with the food message, ordering preferences, and limited cart and choice context. Free tiers may use prompts to improve their products. Genie filters known account identifiers and delivery fields from the context. Credentials and confirmation IDs stay on the server.

## Run the evaluation

Start with a seeded database and the configured model keys. A local run starts its own loopback server, issues fresh evaluation tokens, checks the saved orders and removes the temporary accounts. Use a new run name for a new measurement. Repeat the same command to resume an interrupted run. [Scoring and evidence](docs/eval/README.md)

```powershell
.\.venv\Scripts\python.exe -m scripts.eval --ids all --provider gemini --run local_check --out docs/eval
```
