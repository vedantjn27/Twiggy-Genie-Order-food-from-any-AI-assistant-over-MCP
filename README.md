<div align="center">

![Twiggy Genie branded food illustration](media/readme/twiggy-genie-hero.png)

# Twiggy Genie

### An AI food concierge that turns conversation into a considered order.

**Conversational discovery · Preference-aware ordering · MCP connectivity · Explicit confirmation**

[Get started](SETUP_GUIDE.md) · [Explore the architecture](ARCHITECTURE.md) · [Test every feature](PROJECT_MANUAL_TESTING_GUIDE.md) · [Read the evaluation](backend/docs/eval/audit_verified/REPORT.md)

</div>

---

## A craving should be the beginning—not a search project

“Something vegetarian for two. Not too spicy. Under ₹500.”

That is a natural request. Turning it into an order requires much more than matching a dish name: understanding quantities, finding suitable restaurants, respecting allergies, comparing prices, keeping the cart coherent and asking before committing.

**Twiggy Genie brings that journey together.** Customers can discover food through a cinematic website, browse menus directly, talk to Genie in text or voice, or connect an external assistant such as Codex or Cursor through the Model Context Protocol. Each path uses the same backend ordering rules.

> **The engineering principle:** a model can misunderstand a request; the ordering system must still enforce the user's constraints and confirmation requirements.

| The experience | The engineering | The evidence |
|---|---|---|
| A food-first interface for desktop and mobile | Separate React frontend and FastAPI backend | 120 restaurants and 3,000 catalog dishes |
| Chat, editable voice input and direct browsing | Eight typed MCP tools backed by shared commerce services | 40 supplied evaluation scenarios |
| Review before ordering | Version-bound previews and transactional confirmation | A recorded 40/40 local evaluation with zero checked constraint violations |

**Project scope:** orders, delivery progress and fulfilment are simulated. There is no real payment collection, restaurant dispatch or rider GPS. The recorded evaluation is scoped to its dataset and run, not a universal safety guarantee.

## The problem statement

Build an AI-powered food-ordering system that can serve both a dedicated customer application and external AI assistants, while preserving the user's intent across a multi-step transaction.

The difficult parts sit between “find me food” and “place my order”:

- **Natural language is incomplete.** A customer may omit cuisine, quantity or budget, switch between English and Hinglish, or change their mind mid-conversation.
- **Preferences must survive the conversation.** Diet, declared allergens, spice and whole-order limits must remain enforced when searching, editing, replacing or reordering.
- **Discovery is not consent.** A suggested dish, a search result or a confident assistant reply must not silently become a placed order.
- **Multiple clients share one account.** Browser tabs, Genie and external assistants can all encounter stale cart versions, expired previews or uncertain network responses.
- **Model providers fail.** Timeouts, rate limits and invalid intent extraction require recovery that preserves the ordering contract.

Twiggy Genie addresses these as application and data-integrity problems, with the model assisting inside a bounded workflow.

## The solution at a glance

**One catalog. One policy layer. Three ordering entry points.**

| Entry point | What the user does | What protects the transaction |
|---|---|---|
| **The website** | Browse, filter, add dishes and review checkout | Authenticated REST, versioned cart writes and shared policy checks |
| **Genie** | Describe a craving, choose suggestions and refine the meal | Structured intent, bounded MCP orchestration and a consent state machine |
| **An external assistant** | Connect a personal MCP key and order through a compatible client | Scoped credentials, the same commerce rules and optional separate web approval |

The frontend presents the choices. The model interprets the request. **The backend remains responsible for eligibility, ownership, prices and order placement.**

## A little theatre. A useful application.

<div align="center">

![Silent looping burger assembly from the landing-page media](media/readme/burger-assembly.gif)

*A silent animated excerpt from the supplied landing-page food media. Product imagery is illustrative.*

[View a still image instead](frontend/public/assets/posters/burger-ingredients.webp)

</div>

The public landing page combines burger assembly, flowing pasta, opening pasta boxes, interactive food scenes and an apple-to-pie transition. The functional dashboard carries the same warmth into a Genie mascot, restaurant imagery, conversation cards, a live cart and saved order receipts.

Animation uses local media, reduced-motion controls, poster/native-video fallbacks, a bounded decode queue and a small reverse-scroll frame cache. The application adapts to mobile navigation and shorter screens; actual device smoothness and accessibility remain part of manual acceptance.

## Feature set

### Discover food that fits the request

- Search restaurants or dishes, filter cuisine, vegetarian options, price, rating, delivery time and spice, and browse only open restaurants when requested.
- Sort and paginate real catalog results; open menus with dietary information, listed allergens and reasons for blocked items.
- Save city, diet, known and free-text allergies, address, optional coordinates and usual budget in a profile.
- Apply temporary request preferences without silently rewriting the saved profile. Genie displays the applied context before the customer types.
- Keep per-dish browsing filters distinct from persisted whole-order limits.

### Make the conversation actionable

- Stream Genie replies, readable progress, dish choices, cart updates and order previews.
- Ask about cuisine for vague meal requests; prioritise suggestions across matching restaurants when available.
- Refine quantities and spice, choose alternatives, stop a reply or start a fresh conversation.
- Accept English, Hindi and Hinglish requests, with configurable language/ingredient aliases and model interpretation. Some system responses remain in English.
- Record voice, inspect and edit the transcript, then choose whether to send it. Optional browser speech reads replies aloud.

### Keep the customer in control of checkout

- Add, remove and adjust cart quantities; explicitly approve replacing a cart from another restaurant.
- Persist total, delivery-time, diet, spice and allergen limits; require explicit actions to relax stored constraints.
- Review item prices, fees, taxes, address, ETA, warnings and a safety receipt before ordering.
- Require a separate exact-total acknowledgement for orders above the configured high-value threshold.
- Reject expired, changed or already-consumed confirmation state, and reconcile uncertain submissions with saved orders.

### Follow the meal beyond confirmation

- Open owned receipts, see the order reference and follow a simulated lifecycle through delivery.
- Cancel eligible orders before preparation; reconnect to authenticated status updates.
- Rebuild “Your usuals” from the customer's own order history using current prices and restrictions.
- Start a group at one restaurant, invite guests with private expiring codes and collect personal/shared choices.
- Detect shared-item conflicts, lock choices, review each person's share and let the host confirm.

### Bring your own assistant

- Create labelled MCP connection keys, view each new secret once, copy it and revoke access later.
- Connect compatible clients through authenticated Streamable HTTP.
- Enable **“Ask me before an assistant places an order”** for a separate signed-in web review.
- Approve, reject or let external requests expire; retain allergy and amount acknowledgements.
- Support optional registered-client OAuth consent when configured. Personal bearer connections work independently.

## From craving to confirmation

![Twiggy Genie workflow: tell, discover, build, review, confirm and track](media/readme/twiggy-genie-workflow.png)

1. **Express the craving.** Use text, an edited voice transcript or a connected assistant.
2. **Find a suitable match.** Search current menus using the account's preferences and saved constraints.
3. **Build the meal.** Choose actual dishes and adjust quantities within one restaurant cart.
4. **Review the details.** Inspect the backend-generated receipt, full total, address and limitations.
5. **Confirm deliberately.** Complete any separate acknowledgement; the backend revalidates and commits the order transactionally.
6. **Follow the result.** Open the saved receipt and simulated tracking, or cancel while eligible.

Changing the cart or profile requires a fresh valid review. Neither a stream ending nor an assistant saying “done” establishes that an order was placed.

## Architecture

![Full-project architecture: frontend, REST, Genie, MCP, shared policy and persistence](media/architecture/twiggy-genie-architecture.png)

The React frontend talks to FastAPI through REST and authenticated Fetch/SSE streams. Genie extracts structured intent and calls the same MCP tools exposed to external assistants. REST and MCP converge on shared services for catalog, cart, previews, checkout, groups, approvals and tracking.

Pure domain rules assess eligibility and the order contract. Repositories coordinate durable state in a MongoDB replica set. The model providers are external services—the dashed provider callout in the image is a visual convenience, not an in-process deployment. Providers do not directly access the database.

Read [the full-project architecture explanation](ARCHITECTURE.md) for component boundaries, transaction sequences, data retention, failure recovery and media rendering. The [backend architecture record](backend/ARCHITECTURE.md) covers backend-specific decisions.

### Eight MCP tools, one ordering contract

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Find eligible dishes; optionally tighten and persist order limits |
| `get_menu` | Read a restaurant's menu and policy-blocked items |
| `add_to_cart` | Add/set/remove quantities, atomically swap dishes or explicitly replace a cart |
| `view_cart` | Read current items, totals, ETA, warnings and saved limits |
| `preview_order` | Produce an expiring receipt and confirmation bound to current state |
| `place_order` | Validate consent-related inputs and consume a preview transactionally |
| `track_order` | Read the owned order's simulated lifecycle |
| `cancel_order` | Cancel an owned order while the lifecycle permits it |

Search can persist constraints, so it is not universally a read-only operation. Personal keys are scoped to MCP; evaluation and browser credentials have different access boundaries.

## Technology stack

| Layer | Technologies | Role |
|---|---|---|
| Frontend foundation | React 19, TypeScript, Vite, React Router | Separate routed customer application |
| Design and interaction | Tailwind CSS 4, Radix UI, Lucide, Sonner | Controls, styling, icons and feedback |
| Animation | GSAP + ScrollTrigger + SplitText, Motion, Lenis | Cinematic scroll scenes and interface motion |
| Media pipeline | Canvas, WebCodecs, MP4Box, Web Workers | Local video frames, decoding and fallback rendering |
| Frontend data | TanStack Query, Zustand, Fetch, Zod | Server cache, temporary interaction state and runtime validation |
| Forms and API types | React Hook Form, OpenAPI TypeScript | Form handling and generated contract types |
| Backend | Python 3.12, FastAPI, Pydantic, Uvicorn | Validated API and application runtime |
| Database | MongoDB / Atlas, asynchronous PyMongo | Transactions, indexes, versioned state and retention |
| AI and transcription | Google Gen AI SDK, Groq SDK, PyAV | Intent routing, provider fallback and bounded audio decoding |
| MCP | Official Python MCP SDK, Streamable HTTP | Typed user-scoped tools for Genie and external clients |
| Identity | Argon2id, signed JWT access credentials, rotating refresh cookies | Accounts, sessions, credential scope and revocation |
| Verification | Pytest, Ruff, mypy, Vitest, Testing Library, MSW | Backend and frontend regression checks |
| Browser acceptance | Playwright configuration and manual test guide | Browser workflows and device review; execution remains explicit |
| Delivery configuration | GitHub Actions, Render Blueprint, Vercel configuration | Separate checks and prepared hosting configuration |

Dependency versions are pinned in the backend requirement files and frontend lockfile. Provider model IDs and service origins are configuration values, not frontend constants.

## Reliability is part of the experience

| Failure or risk | Implemented response |
|---|---|
| A model proposes a disallowed dish | Shared policy checks block it before checkout |
| Someone edits the cart in another client | Version checks reject stale writes/reviews and reload current state |
| A preview expires or prices change | A fresh review is required |
| A confirmation is retried | One-use confirmation and transaction checks prevent duplicate placement |
| A request loses its response | Reconcile recent orders or retry the same confirmation instead of silently ordering again |
| A provider times out | Configured extraction fallbacks/cooldown; a narrow local search fallback handles supported cases |
| An external assistant requests placement | Normal preview checks, plus separate web approval when enabled |
| An allergy is absent from ingredient data | Explicit unverifiable-allergy warning and acknowledgement |
| A video decoder is unsupported | Native seeking or readable poster fallback |

The app checks **declared allergens**, not kitchen cross-contact. Passing a menu check is not a medical guarantee. External clients must still show the preview and obtain consent; opt-in web approval gives the account owner an additional review boundary.

## Evaluation: publish the evidence, including the failures

The retained [local audit verification](backend/docs/eval/audit_verified/REPORT.md), dated **25 December 2026**, records:

| Metric | Recorded result |
|---|---:|
| Supplied tasks completed | **40 / 40** |
| Checked constraint violations | **0** |
| Simulated orders | **29** |
| Mean tool calls per intent | **6.35** |
| End-to-end latency, p50 | **5.688 s** |
| End-to-end latency, p95 | **22.953 s** |
| Intents using local meal-search fallback | **15** |

The [baseline](backend/docs/eval/baseline/REPORT.md) completed 31/40 tasks. The [failure log](backend/docs/eval/FAILURES.md) explains real problems, fixes and reruns rather than replacing failed evidence. The checker evaluates source data and persisted outcomes independently of the production policy implementation.

These are **historical local results**, tied to the report's recorded source fingerprint. Later UI, discovery and voice refinements are not a fresh rerun of that model evaluation. They do not establish hosted latency, universal task success or production availability.

Recent local engineering checks recorded **69 frontend tests**, **89 backend unit tests** and a targeted real-MongoDB chat integration pass. Earlier full database acceptance is documented in [the phase tracker](backend/docs/PHASES.md). Builds, lint/type checks, unit tests, model evaluations, external-client acceptance and manual browser review each cover different properties.

## Impact and benefits

| For | Intended benefit | What enables it |
|---|---|---|
| Customers | Less navigation between a craving and a reviewable meal | Conversation, filters, images, voice and shared cart context |
| People managing food preferences | Clearer choices and fewer silent restriction changes | Persisted policy, ingredient limitations and explicit relaxation |
| Groups | A coordinated order with individual needs preserved | Member-specific eligibility, shared-item checks and per-person split |
| AI assistant users | The same ordering capability inside a preferred client | Typed MCP tools and scoped connections |
| Developers | One place to enforce ordering invariants | Shared commerce/domain services across REST and MCP |
| Reviewers | A reproducible view of successes and failures | Retained reports, source data, regression tests and a detailed manual |

These benefits describe the product's design and engineering intent. User-time savings, conversion improvement and commercial impact have not been measured in a user study.

## Run it locally

**Prerequisites:** Python 3.12, Node.js compatible with `frontend/package.json`, MongoDB Atlas/a replica set, and provider credentials for model-backed chat/transcription. Create the Python virtual environment before installing dependencies.

For fresh installation, configuration, credential sources and seeding, follow **[SETUP_GUIDE.md](SETUP_GUIDE.md)**. It includes Windows commands, environment explanations, Codex connection steps, troubleshooting and optional deployment.

For an already configured checkout, open two terminals at the project root.

**Backend**

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

**Frontend**

```powershell
cd frontend
npm.cmd run dev
```

Open **http://localhost:5173**. Confirm **http://localhost:8000/readyz** returns ready. Keep both services running and use localhost consistently. Local MCP is available at **http://localhost:8000/mcp**.

Provider, database and signing secrets belong only in backend configuration. Frontend `VITE_` variables are public build configuration. The root [requirements.txt](requirements.txt) is a copy of the canonical [backend runtime lock](backend/requirements.txt); the frontend uses its own package lock.

## Find your way around the repository

| I want to… | Start here | What you will find |
|---|---|---|
| Install the entire project | [SETUP_GUIDE.md](SETUP_GUIDE.md) | Prerequisites, environments, credentials, seed, startup, clients and troubleshooting |
| Test every customer feature | [PROJECT_MANUAL_TESTING_GUIDE.md](PROJECT_MANUAL_TESTING_GUIDE.md) | First-use clicks, example inputs, expected results and failure scenarios |
| Understand the system | [ARCHITECTURE.md](ARCHITECTURE.md) | Full-project diagram, trust boundaries, workflows and persistence |
| Inspect the actual folder layout | [folderstructure.txt](folderstructure.txt) | Source and media inventory; local secrets/dependencies excluded |
| Work on backend APIs | [backend/README.md](backend/README.md) | Runtime, routes, authentication, MCP, voice, groups and verification |
| Understand backend decisions | [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md) | Domain rules, transactions, identity, state and retention |
| Configure deployment and keys | [backend/docs/SETUP.md](backend/docs/SETUP.md) | Atlas, provider credentials, origins, optional OAuth and Render |
| Work on the frontend | [frontend/README.md](frontend/README.md) | Application routes, phase records, media behavior and hosting handoff |
| Map screens to APIs | [frontend/API_MATRIX.md](frontend/API_MATRIX.md) | Customer capabilities, endpoint contracts and stream handling |
| Review implementation coverage | [frontend/IMPLEMENTATION_AUDIT.md](frontend/IMPLEMENTATION_AUDIT.md) | Implemented paths, design equivalents and outstanding acceptance |
| Trace design/media provenance | [frontend/ASSET_MANIFEST.md](frontend/ASSET_MANIFEST.md) | Local imagery, reference adaptations, sources and media limitations |
| Inspect evaluation evidence | [backend/docs/eval/README.md](backend/docs/eval/README.md) | Reports, reproduction details and distinctions between acceptance suites |
| Learn from failures | [backend/docs/eval/FAILURES.md](backend/docs/eval/FAILURES.md) | Recorded failures, causes, fixes and before/after outcomes |
| Follow the backend walkthrough | [backend/docs/WALKTHROUGH.md](backend/docs/WALKTHROUGH.md) | Code references and rationale for confirmation and policy decisions |
| Inspect backend phase history | [backend/docs/PHASES.md](backend/docs/PHASES.md) | Historical verification and remaining hosted acceptance |
| Inspect the original dataset | [twiggy_genie_v1/README.md](twiggy_genie_v1/README.md) | Supplied restaurants, dishes and evaluation intents |

### Source landmarks

```text
Twiggy-Genie/
├── README.md                       Project overview and navigation
├── SETUP_GUIDE.md                  Complete installation workflow
├── PROJECT_MANUAL_TESTING_GUIDE.md  Feature-by-feature acceptance
├── ARCHITECTURE.md                 Full-system explanation
├── requirements.txt               Backend runtime requirements copy
├── folderstructure.txt            Detailed source inventory
├── media/                         README art, GIF and architecture diagram
├── backend/
│   ├── app/api/                    REST, streaming and account endpoints
│   ├── app/agent/                  Intent, conversation and consent flow
│   ├── app/mcp/                    Typed food tools and transport
│   ├── app/services/               Commerce, groups, voice and approvals
│   ├── app/domain/                 Policy, constraints, receipts and lifecycle
│   ├── app/db/                     Repositories and indexes
│   ├── app/llm/                    Provider routing and fallback
│   ├── config/                     Language, catalog, allergy and pricing rules
│   ├── data/                       Backend seed dataset
│   ├── scripts/                    Seeding, checks and evaluations
│   ├── tests/                      Unit and real-database integrations
│   └── docs/                       Setup, walkthrough and evidence
├── frontend/
│   ├── src/landing/                Cinematic food scenes and decoder queue
│   ├── src/chat/                   Genie, voice and stream interaction
│   ├── src/discovery/              Menus and restaurant imagery
│   ├── src/cart/                   Shared cart, limits and checkout
│   ├── src/orders/                 Receipts, history, usuals and tracking
│   ├── src/groups/                 Guest and host group ordering
│   ├── src/assistants/             Connections, approvals and consent
│   ├── src/account/               Authentication and profiles
│   ├── src/api/                   Typed contracts and validated requests
│   ├── public/assets/             Runtime fonts, food images and video
│   └── tests/                     Component, state and media regressions
├── twiggy_genie_v1/                Original supplied dataset
└── .github/workflows/              Separate backend and frontend CI
```

## Verify before you ship

From `frontend`:

```powershell
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

From `backend`, after installing development dependencies:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest -m "not integration"
```

Real-MongoDB integration tests need explicit isolated test-database configuration. Model evaluations use provider quota. See the setup guide for those commands and the manual-testing guide for device appearance, keyboard focus, microphone, cookie and network-recovery checks.

## Deployment and honest boundaries

- **Local implementation and prepared hosting configuration:** available in this repository. Backend Render configuration and frontend Vercel configuration remain separate.
- **Deployment and hosted acceptance:** pending. This README does not invent a live application URL or claim a public production release.
- **Optional OAuth:** implemented behind configuration; actual registered clients/callbacks and interoperability need explicit setup and verification.
- **Visual/accessibility/performance acceptance:** manual device checks remain necessary; automated build success is not a measured frame-rate or conformance certificate.
- **Catalog realism:** the supplied dataset is synthetic; some names and assigned cuisines differ. Menu data remains authoritative.
- **Media:** the hero and workflow graphics are original generated illustrations. The animated food excerpt derives from supplied reference media. Sources, font licences and outstanding publication-rights checks are recorded in the asset manifest; do not infer a blanket repository/media licence.
- **Fulfilment:** no real delivery, payment processing, discounts or live rider coordinates are claimed.

---

<div align="center">

### Your cravings. Your words. Your order.

</div>
