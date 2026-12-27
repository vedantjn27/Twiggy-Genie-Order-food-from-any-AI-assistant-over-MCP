# Twiggy Genie frontend

## Backend selection

`npm run dev` loads `.env.development` and uses `http://localhost:8000`. `npm run build` loads `.env.production` and uses `https://twiggy-genie-order-food-from-any-ai-6uoq.onrender.com`. Production preview also uses the built production URL. Both mode files contain public origins only and are committed; `.env`, credentials and `.env.*.local` stay ignored.

The generic `.env` is a fallback, so an existing local address there does not override the production mode file. A `VITE_API_BASE_URL` set in the hosting platform or shell takes precedence: remove an old localhost setting from your frontend host, or set it to the Render origin. Rebuild after changing production configuration; restart Vite after development changes. This follows [Vite's environment precedence](https://vite.dev/guide/env-and-mode).

Add the actual deployed frontend HTTPS origin to Render's `CORS_ORIGINS` before testing sign-in. Keep the backend public URL and trusted hosts aligned with its Render hostname. No deployed frontend URL has been supplied yet, so it cannot be added automatically.

## Dashboard visual refinement

The desktop dashboard now uses a warm navigation rail with an original chef-genie mascot; mobile retains its bottom navigation. Genie suggestion cards, cart items and saved receipts use restaurant illustrations. Receipt tracking includes a direct chat link. The landing shares the mascot, enlarges the three pasta boxes and fits complete food-showcase frames instead of cropping the bowl.

Video decoding is queued with at most two active jobs. Each visible film keeps a bounded eight-bitmap cache for reverse scrolling, while compressed frames and workers are released on leaving the scene. Desktop decoding is limited to 960px and mobile to 640px. The original source videos are retained. These changes reduce concurrent work; device frame rate and perceived smoothness still require the user's deferred browser checks.

Implementation phases 0–12 cover the landing page and ordering application. Start at `/` for the public landing page or `/genie` for ordering. Follow [MANUAL_TESTING.md](MANUAL_TESTING.md) for the remaining browser acceptance work.

## Hosting handoff — deployment deferred

The prepared `vercel.json` assumes the Vercel project root is `frontend`. It runs `npm run build`, serves `dist`, preserves local asset URLs and rewrites application routes to the React entry point. Configuration follows the [Vercel rewrite documentation](https://vercel.com/docs/routing/rewrites). The security headers allow the app to request microphone and location permission while disabling camera access.

When deploying later, set `VITE_API_BASE_URL` to the actual HTTPS backend origin before building. It is public configuration; never put provider keys, MongoDB credentials or signing secrets in any `VITE_` variable. Add the exact frontend origin to backend `CORS_ORIGINS` and configure the backend public URL and allowed MCP hosts. Use the backend's [environment guide](../backend/docs/SETUP.md). OAuth remains optional; register exact clients/callbacks and configure the frontend consent URL before enabling it.

Frontend CI installs the committed lockfile and runs lint, non-browser tests and the production build. It does not launch a browser or deploy. CI execution on a hosted repository remains pending. The hosting configuration requires final hosted validation, including direct-route reloads, cookies, CORS and media loading.

Phase 0 covers the [screen and API map](API_MATRIX.md) and [asset manifest](ASSET_MANIFEST.md). Phase 1 provides the React shell, cuisine browsing and an in-memory meal request editor. Phase 2 adds signup, login, session restoration, logout and saved profiles. Profile edits save the full set of dietary preferences, allergies, budget and delivery details. Preferences in a meal draft apply to that request.

## Phase 3: discovery and menus

Signed-in users can search restaurants or dishes, filter by cuisine, vegetarian food, per-dish price, rating, delivery time, spice, lighter food and opening status, and sort or load further pages. Filters remain in the URL when opening a menu and returning. Guest cuisine choices and menu destinations survive sign-in and initial profile setup.

Menus show server prices, ratings, dietary and allergen information, delivery estimates and plain-language reasons when a dish is unavailable. Unknown allergies remain visible. Empty searches offer only backend-provided alternatives, applied after a user clicks; these never remove saved dietary restrictions. Cuisine images are labelled illustrations because the catalog does not supply restaurant or dish photography.

Discovery uses authenticated GET requests; it does not change the cart or persist whole-order limits. Menu additions, cart management, explicit order limits and checkout belong to Phase 4. Catalog reads support cancellation, shared session refresh, account-change protection and runtime response validation. Account-specific query keys include the profile version.

Phase 3 non-browser verification: 20 frontend tests, TypeScript, production build and ESLint passed. Tests cover filters, pagination, navigation, guest/profile gates, menu restrictions, unknown allergies, explicit alternatives, concurrent refresh, cancellation and stale responses after logout. Browser, mobile visual and real cookie checks remain for the user's final manual testing. No browser was launched.

The existing MongoDB commerce integration test also passed, including authenticated restaurant pagination and allergy-blocked menu dishes. The sandbox initially blocked DNS; the authorized network-enabled retry passed. Pytest reported a cache-directory permission warning, which did not affect the test. Existing ignore rules cover the build and test output; no new credentials or dependencies are needed for Phase 3.

## Phase 4: cart and checkout

Menus now support adding available dishes and display a shared cart with server prices, fees, taxes and delivery estimates. Quantity changes use the observed cart version, and cross-restaurant replacements require explicit confirmation. Clear-cart and remove-limit dialogs describe what changes. The cart is reachable from desktop and mobile navigation.

The cart page supports additional order budgets, delivery-time limits, spice ranges, diet and allergy exclusions. Saving uses the backend's tightening rules; increasing a limit requires removing it first. Profile restrictions continue to apply. Limit changes refresh the catalog, menu and cart, even when the associated search returns no dishes.

Checkout requires a delivery address and a fresh backend preview. It displays the complete receipt, ingredient-information limitations, expiry and a separate exact-total acknowledgement when required. Unverified allergies require an explicit checkbox before requesting an acknowledged preview. Cart/profile changes invalidate confirmation; the server rechecks every order. Confirmation secrets stay in memory and are cleared when the account changes.

Cart writes are serialized and not automatically replayed after network failures. A failed cart edit reloads the authoritative cart before further changes. An uncertain order submission blocks further cart edits and new previews while offering recent-order reconciliation or an explicit retry of the same one-use confirmation. A confirmation already used resolves to its actual order receipt. Reloading the page loses the in-memory confirmation; recent orders remain available from the cart for manual reconciliation.

Order receipts at `/orders/:orderId` show saved items, totals, address, preference checks and current status with a refresh action. Full tracking, cancellation and reorder remain in Phase 6. The interface labels the backend's simulated orders: no payment is taken and no food is dispatched.

Verification: all 31 frontend tests passed, including replacement consent, versioned quantity edits, removing limits, allergy acknowledgements, exact-total checks, expiry, changed carts, duplicate-confirmation recovery, uncertain responses and account changes. The MongoDB commerce integration test passed, including concurrent confirmation and ownership checks. TypeScript, production build, ESLint and formatting passed. Cart dialogs and checkout are split out of the initial bundle. No new dependencies, environment keys or ignored file categories were introduced; existing ignore rules cover generated output.

Browser checks remain deferred at the user's request: mobile/laptop visual review, keyboard focus in dialogs, real cookie persistence, multi-tab cart edits, countdown behavior and connection-loss recovery.

## Phase 5: Genie chat

The signed-in home page streams Genie replies, displays dish choices and shows the shared cart. Guests can draft a request before sign-in. Chat supports individual allergy acknowledgements, expiring order reviews, a separate exact-total confirmation and links to saved receipts. Chat tracks order changes while open and reconnects using the last event ID.

The current tab stores the account’s session ID. Restored history lacks the original receipt and choice cards, so a pending order requires a fresh cart review. Interrupted turns check the session, cart and recent orders before another request. The client never automatically repeats a submitted message.

Verification covered 36 frontend tests, the MongoDB chat integration test, TypeScript, the production build and lint. Browser testing remains part of the final manual review.

## Run locally

Use Node 22.22 or later and npm. Start the seeded backend using the [backend guide](../backend/README.md). In `frontend/`, copy `.env.example` to `.env` if needed and point `VITE_API_BASE_URL` at the backend. The local default is `http://localhost:8000`. Open the frontend at `http://localhost:5173` with that default. Restart the backend after editing the allowed origins. Use HTTPS for hosted sessions.

```powershell
npm ci
npm run dev
```

Use `npm run build`, `npm run lint` and `npm test` for local verification. For browser tests, start the backend and run `npm run test:browser` with an installed Playwright Chromium or set `CHROME_PATH` to the local Chrome executable. The tests start Vite on port 5173 and save viewport screenshots to `.tmp/screens/`.

The generated types in `src/api/schema.d.ts` include optional OAuth routes. Regenerate with `npm run api:types` after exporting the backend schema to `.tmp/openapi.json`. For full coverage use an isolated backend configuration with OAuth clients enabled.

The public landing page is at `/`. Genie chat and the guest request composer are at `/genie`. The landing page introduces food scenes, order review, simulated tracking, group orders and assistant connections. Use the [backend plan](../TWIGGY_GENIE_BACKEND_IMPLEMENTATION.md#16-frontend-contract-to-be-built-separately) for the original screen requirements.

The backend exposes authentication, profiles, catalog, cart, checkout, order tracking and streaming chat routes. Use `/api/meta` for supported options. Keep access tokens in memory. The browser refresh cookie requires HTTPS and an explicitly allowed frontend origin. See the [Genie chat event contract](../backend/README.md#genie-chat).

The backend guide also covers [preference memory and tracking](../backend/README.md#preference-memory-and-tracking), [voice input](../backend/README.md#voice-input), [group ordering](../backend/README.md#group-ordering), and [phone approval and optional OAuth](../backend/README.md#phone-approval-and-optional-oauth). The consent page must show the registered client and requested access before the user decides.

## Visual system

Use tangerine `#FF632D` for primary actions, mango `#FFCB45` for highlights, lime `#CBEA61` for accents, cream `#FFF8EE` for the background, charcoal `#24201D` for text and chilli red `#E84848` for warnings. Use dark text on bright fills and check contrast before finalizing the controls.

Use Bricolage Grotesque for display headings, Fraunces for editorial accents and Plus Jakarta Sans for navigation, forms and chat. Reserve JetBrains Mono for technical setup details. Keep customer screens focused on choosing food, reviewing an order and tracking it.

## Local files

- `assets/` holds the renamed originals and design references.
- `public/assets/` contains the prepared food photographs, posters and silent videos.
- `.tmp/` holds ignored review files and local browser checks.

## Phase 10: cinematic landing page

The landing page adapts all four supplied references into React. The burger hero crossfades through assembly, layers and sauce. The pasta scene scrubs the full pour, followed by three unbranded opening-box animations. The food showcase lets visitors select the rice, dumpling and chicken scenes. Orchard Pie becomes the dessert transition. Each clip follows scrolling in both directions. All food media and fonts are local.

The cuisine gallery uses `/api/meta`, including loading, retry and empty states. The request composer carries the visitor's own draft into `/genie`; sign-in and profile setup preserve that destination. The page links to the existing menus, preferences, orders, groups and assistant connections. It does not fabricate restaurant listings, prices, chat replies or order progress. The order journey explains that delivery is simulated.

GSAP, ScrollTrigger, SplitText, the React GSAP integration and Lenis load with the landing route. MP4Box and WebCodecs run in a separate bundled worker. Nearby scenes keep compressed frames and decode only the displayed bitmap; leaving a scene releases its worker, frame cache and video. Unsupported or failed frame decoding falls back to native video seeking. Playback errors leave the poster visible. Reduced motion, a pause control and the browser's data-saving preference support a still-image experience. Layout changes refresh scroll measurements, and route changes dispose of landing animations and smooth scrolling.

Non-browser verification covers all 11 local MP4s with the installed MP4Box version, configuration and sample extraction, forward/reverse frame bounds, native fallback and cleanup, reduced-motion rendering, catalog-derived links, and request-draft preservation. All 61 frontend tests, TypeScript, production build, ESLint and formatting passed. The existing ignore rules cover dependencies, generated worker output and local credentials.

Manual browser verification remains deferred at the user's request. Review laptop/mobile layout, keyboard focus, sticky-scene transitions, frame decoding and scroll smoothness on real devices, native fallback, pause/reduced-motion transitions and the full landing-to-order flow. Deployment is also deferred. Phase 11 is responsive, accessibility and performance refinement; it requires separate user approval.

## Phase 11: responsive, accessibility and performance refinement

Implemented narrower mobile navigation, wrapping request actions, scrollable dialogs constrained to the current viewport, chat sizing for shorter screens, forced-colour control boundaries and larger touch targets for chat actions. Landing navigation ordering is scoped so dashboard rules do not move it below the header actions. Very small or short viewports use ordinary document flow for food scenes so sticky content cannot trap the visitor. Food imagery supports asynchronous decoding; smooth scrolling stops when the tab is hidden and resumes when visible.

Page navigation waits for lazy content and account restoration before setting the page title and focusing the main content. Focus already placed in an editor or dialog is preserved. Chat has an accessible conversation name. A top-level error boundary offers reload and home actions if a page fails to render. Browsers without scene-observation support retain accessible posters.

Verification: 65 frontend tests passed, including delayed page focus, editor focus preservation, render-failure recovery and unsupported-animation fallback. TypeScript, production build, lint and formatting passed. No dependencies, environment variables or new generated file categories were added. Existing ignore rules continue to cover local credentials, build output, reports and dependencies.

Browser testing remains deferred. Mobile/laptop appearance, zoom and keyboard interaction, real screen-reader behavior, contrast, animation timing and device performance still require manual review. This phase does not establish measured accessibility conformance or performance scores. Phase 12 is final integration verification and handoff, excluding deployment, and requires user approval.

## Phase 12: final integration verification and handoff

The final non-browser run passed 65 frontend tests, TypeScript, lint and the production build. Backend verification passed 83 unit tests and all seven real-MongoDB integration tests, including account isolation, commerce, streaming chat, group ordering, approvals/OAuth and MCP over HTTP. Ruff, formatting, mypy and dependency consistency passed. The initial database attempt was sandbox-restricted; the network-enabled run then encountered Windows temporary-directory permissions after four tests passed. The final run used a fresh ignored workspace temporary directory and passed all seven integration tests in 96.36 seconds.

All 44 current default OpenAPI paths and 94 schemas are represented in generated frontend types. Backend environment files cover every settings field; frontend environment files contain only the public service address. Static local asset references exist, hosting route patterns preserve asset requests, and ignore rules cover credentials, dependencies, build output and temporary verification files. The source scan found no TODO/FIXME or coming-soon screens; form input hints remain intentional. Application data comes from the backend, with controlled test fixtures kept in tests.

Added frontend CI, Vercel configuration, updated project/API documentation and [the manual acceptance guide](MANUAL_TESTING.md). Source and documentation changes remain in the working tree for the user's repository workflow; the animation dependency lockfile was committed during Phase 10. No deployment, browser test, new provider evaluation or microphone recording was performed in this phase. Earlier live-model evaluation evidence remains in the backend documentation and is not a result of this run.

Frontend implementation phases are complete. Final acceptance still requires the user's browser testing and any resulting fixes. Deployment, hosted CI execution, live OAuth client setup, media publication rights and hosted acceptance remain pending. The project provides simulated food orders rather than real fulfilment.
