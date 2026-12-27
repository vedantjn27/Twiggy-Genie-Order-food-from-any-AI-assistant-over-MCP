# Twiggy Genie — full-project architecture

Twiggy Genie has two independently runnable applications: a React customer experience and a FastAPI service. The same backend ordering rules serve the website, the built-in Genie conversation and external MCP assistants. MongoDB stores the durable state. Food orders and delivery progress are simulated.

This document is a new end-to-end explanation covering both applications. The backend-specific design record remains in [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md).

## Architecture diagram

![Twiggy Genie full system architecture](media/architecture/twiggy-genie-architecture.png)

The diagram is a newly generated high-resolution PNG, not an SVG and not a copy of the backend diagram. Open the linked image at full resolution for its labels. Read the sections below as the precise runtime explanation; the image is a visual overview rather than an exhaustive endpoint or collection specification.

The dashed **EXTERNAL PROVIDER** callout represents separately hosted Gemini/Groq services. Its placement near Genie is for readability; those models are not deployed inside FastAPI. The repositories/transactions connection is the database access path; the policy functions do not independently query MongoDB.

## 1. How to read the system

There are two entry paths. A customer opens the frontend in a browser and signs in to use REST endpoints and authenticated event streams. An external assistant connects to `/mcp` using a scoped credential. Both paths eventually invoke the same commerce and policy layers. The built-in Genie is inside the backend, and reaches the MCP transport over user-scoped loopback HTTP.

Model providers interpret requests. They do not connect to MongoDB, authorise a checkout or directly execute arbitrary database operations. The backend validates intent and chooses operations; placement is controlled by explicit consent and a valid backend preview.

## 2. Frontend presentation and state

`frontend/src/main.tsx` installs routing, shared query state, motion configuration, notifications and page recovery. The public landing page at `/` is separate from the ordering interface at `/genie`. Account, profile, Explore, menu, Cart, Orders, Groups, Connected assistants, Approvals and optional OAuth consent are routed screens.

| Frontend responsibility | Implementation area | Boundary |
|---|---|---|
| Public landing and food scenes | `src/landing` | Local images/videos; actual cuisines loaded from metadata |
| Account lifecycle | `src/account`, `src/api/session.ts` | Access credential in memory; backend refresh cookie |
| Server-state cache | TanStack Query | Queries scoped by account and relevant versions |
| Temporary interaction state | Zustand stores | Drafts, current checkout/chat/group interaction; no persistent secret storage |
| Backend contract | `src/api/schema.d.ts`, Zod validators | Generated types plus runtime checks; events validated separately |
| Streaming chat/order updates | `src/chat/stream.ts`, `src/orders` | Fetch streaming carries authentication and reconnect context |
| Voice | `src/chat/voice.ts`, `voice-dialog.tsx` | Explicit capture, editable transcript and optional browser speech |
| Editorial visuals | `public/assets`, restaurant image mapping | Illustrations do not create menu stock, prices or allergy guarantees |

The browser sends requests using `VITE_API_BASE_URL`, which is public configuration. Backend database/provider/signing secrets never belong in the frontend build. Changing an account clears sensitive interaction state and caches. Known chat identifiers may be restored in tab storage, but bearer secrets, guest credentials and preview confirmations are not placed in URLs or localStorage.

## 3. Backend entry points

`backend/app/main.py` creates FastAPI from validated settings and owns application-lifetime clients. The API layer exposes account/profile/catalog/cart/order/group/approval/chat/voice operations. Middleware enforces request boundaries, safe logging and request identification. Host/origin checks are explicit; browser CORS and MCP transport allowlists are distinct settings.

The health routes have different meanings: `/healthz` confirms a live process; `/readyz` confirms MongoDB connectivity. Production refuses invalid required configuration at startup. Safe error envelopes reach the customer; private credentials and raw request contents do not belong in logs.

## 4. Three ways to order, one commerce layer

### Direct website ordering

The browser searches the catalog, selects a menu dish by its ID, edits the versioned cart, requests a preview and confirms it. Direct REST ordering remains useful even when model providers are unavailable.

### Built-in Genie

The browser creates/restores a chat session and submits a message. The orchestrator extracts structured intent, validates it, applies stored context/limits and makes bounded MCP calls using a short-lived user-scoped loopback credential. It emits readable progress, choices, cart updates, previews and order results. Search suggestions interleave matching restaurants where possible. Vague meal requests can trigger a clarification before searching.

### External MCP assistant

Codex, Cursor or another compatible client connects to authenticated Streamable HTTP at `/mcp`. Eight typed adapters expose catalog/cart/preview/placement/tracking/cancellation operations through the same backend services. A scoped personal key can be revoked. Optional registered-client OAuth is another way to obtain MCP access, not a substitute for order policy checks.

The backend cannot independently observe everything an external assistant said to a human. Opt-in web approval provides a separate signed-in review boundary for external placement requests.

## 5. Ordering policy and transaction sequence

Search results are policy-filtered, not merely ranked for appearance. Each candidate is assessed against restaurant ownership, city, diet, declared allergens, spice, opening state and the user's saved restrictions. The persisted order contract can add whole-order budget, delivery-time and other limits. Browsing per-dish filters are distinct from those whole-order constraints. Relaxing a stored limit requires an explicit allowed action.

The normal confirmation sequence is:

1. Read the current account/profile and cart versions.
2. Assess current items, prices, fees, tax, address and delivery estimate.
3. Issue an expiring preview bound to the owner, versions and order snapshot.
4. Show its receipt. Unverifiable allergies need explicit acknowledgement; high-value totals need a separate exact-total acknowledgement.
5. Receive a later explicit confirmation action. The model's confidence is not consent.
6. Revalidate the current state and consume the confirmation transactionally while inserting the order and resetting the cart.
7. Return the saved receipt and simulated timeline. Retries of a used confirmation cannot create another order.

Profile/cart edits, price changes, expiry or revoked access invalidate an obsolete review. Ownership filters and version checks apply regardless of which transport invokes the operation. Unknown kitchen cross-contact remains a limitation, even when listed-allergen checks pass.

## 6. Model and voice boundaries

The language router tries configured Gemini, Gemini Lite and Groq providers for structured intent. Extraction retries/cooldown happen before writes. The orchestrator owns the executable workflow; it does not replay arbitrary native model tool calls against the database. Model IDs, quotas and prices are deployment configuration and may change independently of the app.

Voice input follows a separate route: explicit browser recording → bounded multipart upload → in-memory decoding/resampling → Groq transcription, with Gemini fallback → editable transcript in the frontend. The user's approved transcript becomes a chat input. Recordings are not stored as media files in the application's database. Browser speech output is opt-in. A voice acknowledgement cannot bypass the separate high-value amount control.

## 7. Persistence, identity and retention

| Durable state | Why it exists |
|---|---|
| Restaurants and dishes | Imported source catalog, stable IDs, search/location fields and content flags |
| Users and access credentials | Profiles, password hashes, active sessions, token digests, scopes, expiry and revocation |
| Carts and confirmations | One user's editable meal, persisted limits and expiring version-bound order reviews |
| Orders | Saved receipt snapshots and simulated lifecycle schedule |
| Chat sessions | Recent dialogue, focus, turn lease, pending consent and tracked order |
| Groups | Expiring invitations, guest access digests, members, personal/shared choices and conflicts |
| OAuth requests | Optional short-lived consent/code state for registered clients |
| Rate limits, usage and audit events | Expiring traffic counters, provider outcomes and blocked-action evidence |

MongoDB must support transactions. The seed tool validates the supplied dataset and imports the catalog into a replica set/Atlas database. Every user-owned repository operation binds identity; a raw document ID does not grant access. TTL indexes bound temporary/evaluation/group/auth state where implemented. Local frontend caches and provider clients are not the durable source of truth.

## 8. Group ordering and external approvals

A host starts one restaurant group and privately shares an expiring code. Guests join with group-scoped access and their own food restrictions. Personal items are checked against their owner; shared food must pass all members' rules. Later joins can expose a conflict that blocks checkout. The host locks choices, reviews the actual receipt and per-person split, then confirms. The resulting order belongs to the host.

When external approvals are enabled, an assistant's valid placement attempt creates a pending request instead of placing the order immediately. The signed-in owner reviews that snapshot in the website and approves or rejects it. Approval rechecks the grant, state and policy before checkout. The feature is web approval, not SMS or physical-device attestation.

## 9. Streaming and failure recovery

The browser uses authenticated Fetch streams because its requests need headers. It processes fragmented UTF-8/SSE boundaries, progress events, terminal results and heartbeats. Order status derives from persisted simulation timestamps, and reconnecting clients resume/reload authorised state. A stream ending is not proof that an order was placed.

Client writes are not blindly replayed after network errors. Uncertain checkout reconciles recent orders or retries the same one-use confirmation. Interrupted chat reconciles session, cart and orders before allowing further mutations. Group and cart edits refresh after version conflicts. These behaviors are essential when the website and an external assistant act on the same account.

## 10. Media performance and accessibility

Landing videos and fonts are served locally. Worker-based MP4 demuxing and WebCodecs decoding run away from the main UI thread. A queue limits decoding to two active jobs; each visible film keeps a small bounded bitmap cache. Workers/frame buffers are released after leaving a scene. Native seeking and still posters cover unsupported/failed decoding, with reduced-motion and user pause controls. Complete showcase framing avoids cropping the bowl.

The desktop ordering interface uses a navigation rail and chat/cart panels; mobile adapts to bottom navigation and dedicated cart access. Shared page focus, error recovery and labelled controls support keyboard/screen-reader workflows. Build and unit checks establish implementation correctness, while real device smoothness, visual quality and accessibility still require manual acceptance.

## 11. Deployment and verification

The backend can run as one Render web service rooted at `backend`; the frontend can be a Vercel Vite project rooted at `frontend`. They connect through the configured HTTPS API origin and explicit CORS settings. Atlas supplies the persistent database. No Redis, message broker, payment processor or real courier integration is required by the current implementation.

Unit/component tests, real-MongoDB integration tests, direct MCP acceptance and model evaluations prove different properties and are kept separate. Hosted checks and manual browser testing are not implied by a successful local build. Follow [SETUP_GUIDE.md](SETUP_GUIDE.md) to install and run the project, and [PROJECT_MANUAL_TESTING_GUIDE.md](PROJECT_MANUAL_TESTING_GUIDE.md) to test each feature.
