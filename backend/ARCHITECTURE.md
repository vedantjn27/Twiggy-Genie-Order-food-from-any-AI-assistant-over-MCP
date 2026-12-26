# Twiggy Genie architecture

## Runtime

`app.main.create_app` builds FastAPI from validated settings. Its lifespan owns a single asynchronous PyMongo client with a bounded pool and timeouts. HTTP middleware limits bodies, assigns server-generated request IDs, logs route templates, and returns safe error envelopes. Use explicit CORS origins for cookie-based sessions. Development also supports a wildcard with cross-origin credentials disabled. Host checks use explicit hostnames.

`/healthz` is liveness; `/readyz` performs a real database ping. Missing development credentials yield 503 readiness. Production configuration errors fail startup without printing secret values. No required application state is held in memory; the connection pool and per-request logging state are infrastructure only.

The settings file is resolved relative to the backend, independently of the current working directory. Process environment variables override `.env`. Secret fields use masked representations. Logs omit bodies, request headers, raw URLs, addresses, MongoDB exception text, and credentials. App log events are fixed developer-authored strings with allowlisted metadata.

## Catalog persistence

The seed command validates the complete supplied dataset before writing. It applies named MongoDB indexes and updates both catalog collections in one transaction. Stable source IDs are MongoDB primary keys. Dishes carry their restaurant's city and a base name for matching variants. Restaurant locations use GeoJSON with longitude first. Restaurant read queries project only the structured catalog fields and the content flag.

## Ordering rules

The domain layer evaluates each dish for restaurant ownership, diet, declared allergens, and spice limits. The cart assessment also checks delivery city, opening hours, the total including fees and tax, and ETA from the slowest dish plus estimated travel. Search reuses the assessment before ranking or explaining results. User profile rules and the stored order contract remain in force when computing alternatives.

Receipts are derived from the assessment and include warnings for unverified allergies, approximate ETA, budget overruns, and high-value totals. The receipt fingerprint identifies cart contents for display.

Checkout binds the active confirmation to the cart version, profile version, and a snapshot of the order, prices, address, and ETA. A MongoDB transaction verifies the snapshot, consumes the confirmation, inserts one order, and resets the cart. Cart and checkout transactions that validate a profile also write a revision field on that profile, so a profile edit cannot commit concurrently against an older view. The confirmation record and unique order index protect against duplicate placement. A conditional update applies the cancellation cutoff atomically. Lifecycle status follows the persisted simulation schedule.

Blocked cart changes, confirmations, and cancellation attempts write bounded-retention audit events to MongoDB. These records contain the user ID, action, error code, and timestamps. Token values and address details stay out of the audit records.

## Account trust boundaries

Signup and evaluation-token issuance create the account and its first credential in one MongoDB transaction. Passwords use Argon2id. Browser access JWTs carry the session ID and expire after 15 minutes by default. A signed JWT still requires an active session in MongoDB. Refresh replaces the stored credential digest atomically. The Secure HTTP-only cookie uses an absolute expiry and refresh and logout check the request origin.

All token digests use SHA-256. User MCP credentials are scoped to MCP. Evaluation credentials are scoped to MCP and the evaluation chat routes. Browser credentials can use web and chat routes. Profile and personal MCP-token management derive identity from the verified web session. Token ownership is enforced in the database filter. Profile updates increment the version used to invalidate stale checkout previews.

## MCP transport

The official Python SDK serves stateless Streamable HTTP at `/mcp`. Its bearer verifier resolves the active user through the account service for every HTTP request. The SDK checks Host and Origin independently of REST CORS. The eight tool adapters pass the authenticated user ID to the same catalog, cart, and checkout services as REST. Dedicated MCP outputs exclude raw descriptions and tracking addresses. The placement preview returns the authenticated user's delivery snapshot for confirmation.

Search may persist stricter limits, so it is advertised as a write. MCP carts and orders rely on the same MongoDB transactions as REST. The endpoint accepts pre-issued bearer credentials and optionally supports OAuth for registered public clients.

## External authorization

Phone approval is off by default. An external assistant can submit a valid preview and an exact amount without proving what the user said. When the owner enables phone approval, the MCP call records a pending request against the confirmation and returns `APPROVAL_PENDING`. A separate authenticated web session can inspect the snapshot, approve it or reject it. A rejection invalidates the confirmation. Approval rechecks the requesting grant, current policy, price, address, cart and profile before the transaction commits. The web session is the trust boundary. There is no device attestation or SMS.

OAuth is opt-in. Protected resource metadata points to the authorization server. The SDK validates registered callbacks and S256 PKCE. A trusted frontend presents consent to the signed-in user. The authorization code expires after 60 seconds and is consumed in the transaction that issues the credentials. Both credentials rotate on refresh. The resource must match the configured MCP URL. OAuth grants have only MCP access, so they also require web approval when enabled. The user can revoke access through the normal token list or the OAuth revocation endpoint.

## Genie

The model returns a structured intent. The orchestrator validates it and selects the next MCP operation. A turn can use at most eight calls. Provider retries happen during extraction, before any cart mutation. Gemini Flash, Flash-Lite and Groq receive the same neutral context, so there is no replay of native model tool calls or thought signatures. A MongoDB cooldown limits repeated failures. Usage records contain counters and failure codes.

Each turn obtains a short-lived loopback bearer and releases it on completion. Session leases prevent simultaneous turns from consuming the same pending approval. An expected cart version protects writes against changes made through other clients. The confirmation ID is encrypted in the session and omitted from client events. The checkout collection uses the digest. The consent gate alone requests placement after a preview in an earlier turn. High totals require a separate amount acknowledgement.

## Service topology

```mermaid
flowchart TD
  Frontend[Separate frontend] --> REST[REST and SSE]
  External[External MCP client] --> MCP[Authenticated /mcp]
  REST --> Genie[Genie state machine]
  Genie -->|Loopback HTTP with user token| MCP
  REST --> Services[Shared commerce services]
  MCP --> Services
  Services --> Policy[Pure policy and domain rules]
  Services --> DB[(MongoDB Atlas)]
  Genie --> Providers[Gemini / Lite / Groq]
```

Policy is shared across transports. Every user-owned repository query includes user identity. Dataset descriptions remain untrusted and excluded from model/tool input. Dataset names and strings must be bounded and sanitized.

## Data and retention

| Collections | Purpose |
|---|---|
| `restaurants`, `dishes` | Stable dataset IDs, normalized search fields, location and menu data |
| `users`, `access_tokens` | Accounts, current preferences, session and grant digests, expiry and revocation |
| `carts`, `confirmations`, `orders` | One cart per user, expiring previews and approvals, immutable order snapshots and simulated schedules. Evaluation carts and orders inherit the account expiry |
| `chat_sessions` | Turn lease, encrypted pending confirmation, recent messages, focus and tracked order |
| `groups` | Expiring invitation and guest credential digests, member restrictions, item ownership and group approval |
| `oauth_requests` | Short-lived consent requests and one-use authorization code digests |
| `rate_limits`, `llm_usage`, `audit_events` | Expiring counters, provider outcomes and blocked actions |

User history drives ranking and usuals. Cancelled orders and guest-only portions are excluded. Group checkout checks personal items against their owner and shared items against every member. Guest dietary details expire with the group. Order and chat event streams derive status from persisted timestamps and recheck access on reconnect. Audio is decoded in memory and sent to the transcription provider. The application stores only chat text the user submits.

The model receives a limited ordering context. Known account identifiers and delivery fields are redacted. Search filters apply per dish and the stored contract applies to the whole order. REST and MCP save explicit limits before matching, even when a search returns no dishes. Evaluation bearers cannot manage profiles or tokens, relax constraints or approve orders.

## Testing and deployment boundaries

Unit tests cover policy, consent, request boundaries and failures. The CI workflow starts a MongoDB replica set for transactions and concurrency tests. The [walkthrough](docs/WALKTHROUGH.md) links implementation details and measured results.

The [local MCP report](docs/eval/mcp-local.md) and [evaluation evidence](docs/eval/README.md) are separate. Hosted acceptance follows deployment.
