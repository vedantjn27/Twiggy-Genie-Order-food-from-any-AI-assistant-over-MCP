# Twiggy Genie screen and API map

## Final implementation review

Phases 0–11 implemented the customer-facing routes and actions below. Phase 12 verified that generated frontend types include all 44 paths and 94 schemas in the current default backend OpenAPI contract. Optional OAuth types are retained for configured deployments. This verifies contract coverage, not browser acceptance.

The landing page is `/`; chat and the guest composer are `/genie`. Profile, menus, checkout, history, group ordering, voice, assistant connections and approval routes are implemented. “Your usual” lives under Orders and the current cart is available alongside desktop chat or through the mobile cart link. A separate overview page and favourites are not provided. Customer progress details use plain-language tool outcomes; raw arguments, timings and provider diagnostics stay out of the customer screens. Group invitation access uses its scoped credential in memory.

Read earlier phase notes as historical implementation records. The final manual checks are in [MANUAL_TESTING.md](MANUAL_TESTING.md). Device appearance, real browser cookies, microphone permissions and performance remain pending user testing. Hosted and live-provider acceptance are separate.

Phase 0 reviewed the local FastAPI schema, implementation and backend integration tests. The configured application exposes 44 OpenAPI paths and 94 schemas. The optional OAuth routes are registered when clients are configured. This is an implementation guide for developers. User-facing labels appear in the first column.

## Screens and actions

Paths in the table are relative to `/api` unless specified. Use `VITE_API_BASE_URL` for the service origin. Generate TypeScript from the backend OpenAPI schema during setup. Validate streamed events separately because the schema describes the streaming responses without their event payloads.

| Screen or action | Backend contract | Presentation and interaction |
|---|---|---|
| Landing and navigation | GET `/meta` | Public cuisine links use the returned options. Ask Genie opens chat or sign-in. Preserve the intended destination through sign-in. |
| Sign up and log in | POST `/auth/signup`, `/auth/login` | Name on signup, email and password. Show password and field errors. Signup passwords require 15–128 characters. |
| Restore session and sign out | POST `/auth/refresh`, `/auth/logout` | Send the browser cookie. Clear sensitive state, caches and streams on sign-out or expiry. |
| Profile and delivery | GET, PUT `/profile`, GET `/meta` | City, diet, allergy chips and free text, usual budget, address and optional coordinates. Offer location only by choice. Save a complete profile, preserve existing fields and show unknown allergies. |
| Home | GET `/profile`, `/cart/items`, `/orders`, `/preferences/usuals` | Show the current cart, active order, usual dishes and a direct route to Genie. Hide empty sections. |
| Explore | GET `/restaurants` | Search by restaurant or dish. Use cuisine, veg, price, rating, ETA, spice, light food, open status, sort and cursor. GET uses `max_eta`. Use server ratings, opening state and estimates. |
| Save my limits | POST `/restaurants/search` | Explicitly save whole-order limits using `constraints`. POST uses `max_eta_minutes` and supports quantity. Refresh the cart even after no matches. Ordinary browsing uses GET. |
| Menu | GET `/restaurants/{restaurant_id}/menu` | Use dish IDs for selection, including duplicate names. Show price, spice, diet, allergen tags and ETA. Explain blocked items using `blocked_reasons`. Offer a group order for an eligible restaurant. |
| Cart | GET, POST `/cart/items`, PATCH, DELETE `/cart/items/{dish_id}`, DELETE `/cart` | Use the saved version for additions and replacements. Confirm a cross-restaurant replacement. Render server totals, warnings, expiry of any existing preview and approximate ETA. |
| Change a limit | DELETE `/cart/constraints/{key}` | Only an explicit user action relaxes a stored limit. Explain the difference between a per-dish filter, a preferred budget and a total limit. Keep profile restrictions visible. |
| Review order | POST `/orders/preview` | Show items, fees, taxes, delivery address, ETA, receipt, unknown allergies and the expiry countdown. Request acknowledgement before retrying an unverifiable-allergy preview. |
| Confirm order | POST `/orders` | Keep the preview confirmation in memory. Require explicit confirmation and a separate exact total when `requires_ack` is true. Re-preview after edits, expiry or stale data. Reconcile uncertain submissions with history. |
| Genie | POST `/chat/sessions`, GET `/chat/sessions/{session_id}`, POST `/chat/sessions/{session_id}/messages` | Start a conversation, restore a known session and send text or one acknowledgement per turn. Provide Stop, New chat, choices, reply suggestions and explicit consent. See streaming notes below. |
| Voice | POST `/voice/transcribe` | Use a supported recording type in multipart field `file`. Limit to 60 seconds and 10 MiB. Show the editable transcript before sending with `input_mode: voice`. Allow optional speech playback and a separate tap for high-value approval. |
| Orders | GET `/orders`, GET `/orders/{order_id}`, POST `/orders/{order_id}/cancel` | Paginate with `cursor`. Show the order receipt, status, ETA and timeline. Offer cancellation only while `cancellable`. |
| Tracking | GET `/orders/{order_id}/events`, GET `/chat/sessions/{session_id}/events` | Stream `order_status` and refresh the relevant order. Show a simulated journey with an illustrative route. Resume with `Last-Event-ID`. End order tracking at delivery or cancellation. Keep chat tracking open for new orders. |
| Your usual | GET `/preferences/usuals`, POST `/preferences/usuals/reorder` | Show previous items, changed prices and current blocks. Rebuild with dish ID and expected cart version. Confirm any replacement before previewing. |
| Start or join a group | POST `/groups`, POST `/groups/join` | Create from a restaurant or join with the invitation code, name, diet and allergies. Display expiry. Use the guest credential only for that group. |
| Group menu and items | GET `/groups/{group_id}`, GET `/groups/{group_id}/menu`, PUT `/groups/{group_id}/items`, PUT `/groups/{group_id}/members/{member_id}/items` | Show member-specific food and shared eligibility. Use quantity zero to remove. Show conflicts after a member joins. The host can remove another member's item. |
| Group controls | POST `/groups/{group_id}/leave`, `/groups/{group_id}/lock`, `/groups/{group_id}/unlock` | Use the current group version. Keep lock controls for the host and leave for guests. Refresh after a version conflict. |
| Group checkout | POST `/groups/{group_id}/preview`, `/groups/{group_id}/confirm` | Show the split, receipt, expiring preview and any required acknowledgements. The host confirms. Track the resulting order from the host account. |
| Connect an assistant | GET, POST, DELETE `/tokens`, PUT `/profile/phone-approval` | Label each connection, display a new secret once, support copy and revocation. Paginate with `before`. Put setup details behind a deliberate action. Explain approval as “Ask me before an assistant places an order.” |
| Orders waiting for approval | GET `/approvals`, POST `/approvals/{approval_id}/approve`, POST `/approvals/{approval_id}/reject` | Show the assistant label, receipt, total, expiry and warnings. Request any required acknowledgements. Refresh after each decision. |
| Assistant sign-in | Optional GET, POST `/oauth/requests/{request_id}` | Show the requesting client, access requested, service and return destination. Send the user's choice and follow the validated redirect. Only offer this flow when configured. |
| Service availability | GET `/healthz` and `/readyz` at the service root | Use a brief “Getting things ready” state when needed. Show retry after an unavailable response. |

Phase 3 implements Explore and Menu with the authenticated GET catalog routes. URL filters survive menu navigation and account onboarding. Search suggestions require explicit selection and never change the persisted cart contract. Unknown-allergy warnings and dish restrictions are visible in customer language. Phase 4 implements menu-to-cart actions, saved whole-order limits, checkout and saved order receipts. Phase 8 adds the group action.

Phase 4 uses POST `/cart/items` with `mode: set` and `expected_version` for quantity changes and removals, so these edits retain optimistic concurrency checking. Clear-cart and limit removal use their DELETE routes with explicit confirmation. Cart writes are serialized in the shared checkout state and invalidate catalog/menu results. Checkout previews stay in memory. Failed or expired previews require a new review. Uncertain submissions offer recent orders and an explicit retry using the same single-use confirmation, never automatic replay. Receipt pages support reload through GET `/orders/{order_id}`; full history, cancellation and tracking remain in Phase 6.

## Chat and recovery

Use authenticated Fetch streams with incremental UTF-8 decoding. Handle fragmented lines, multiple events per chunk, blank-line boundaries and heartbeat comments. The server sends tool progress while working and splits the final reply into `token` fragments after the turn completes. Preserve whitespace when joining fragments. The `done` event also follows errors. A finished stream alone does not establish an order.

- Translate `tool_start` and `tool_end` into short optional steps such as “Finding restaurants”, “Checking your cart” and “Preparing your order”. Use plain-language outcomes for blocked actions. Keep provider names, timings, arguments, internal IDs and usage figures in developer diagnostics. Translate fallback into a helpful status only when it changes the user's options.
- Use `options` and `clarify` for choices. The payload provides name, restaurant, price and internal IDs. Use the menu for extra dish details. Use `blocked` and search hints to explain unavailable options. Offer changes only when the backend supplies a viable alternative. Never automatically relax allergies or diet.
- Synchronize `cart_updated` and `constraints_updated` with the shared cart. Use `allergy_warning`, `preview`, `high_value_ack` and `order_placed` for the checkout flow. Chat confirmation stays on the server. The confirmation action sends an explicit affirmative message. A separate amount acknowledgement uses `acknowledged_total`. The preview must be visible before approval.
- Use `tracking`, `order_status` and `speech_text` for updates and optional speech. On interruption, reload session, cart and orders before offering another action. Stop cancels the stream. An action may already have committed. Never automatically replay a write.
- The session read returns history, focus IDs, state, pending amount and expiry. It does not restore the full receipt or choices. Request a fresh preview if the receipt is unavailable. There is no conversation list endpoint. A single known session can be restored per user.

## Browser setup and access

The local backend allows `http://localhost:5173`, `http://127.0.0.1:5173` and `https://localhost:5173`. The default local API address is `http://localhost:8000`. Use the same hostname for both services. Use HTTPS for hosted sessions and set the exact frontend origin. Authentication requests use `credentials: "include"`. The refresh cookie is Secure, HttpOnly and SameSite=None. Access credentials stay in memory. Concurrent refresh requests share one operation.

Phase 2 verified the configured origins for login, refresh, logout and profile updates. The MongoDB integration test verified account and session behavior. Browser sign-in, cookie rotation and location permissions are part of final manual testing.

Use user-scoped authorization on protected requests. Clear cached data when accounts change. Keep guest credentials, connection secrets and confirmations out of URLs, persistent browser storage and logs. Keep evaluation token issuance outside the customer interface. The app uses Genie chat for ordering and offers external assistant connection instructions separately. The eight MCP tools operate through the backend.

## Screen design decisions

- Use the supplied cream, charcoal, tangerine, mango, lime and chilli palette. Use contrast-tested text and icons with written status labels. The laptop layout places conversation and cart alongside the navigation rail. Collapse the rail on narrower laptops and keep the cart reachable without horizontal scrolling.
- On mobile, use bottom navigation, a sticky composer, a cart sheet and a full-width review screen. Keep the order action visible above the keyboard and device safe area. Preserve drafts and focus across panels. Allow keyboard navigation and reduced motion on all screens.
- Use backend data for cuisine, diet, price, status and ETA. The catalog has no image URLs, review counts or vegan attribute. Use illustrative food imagery with category matching. Use actual ratings and supported filters. Use “Your usual” for past orders. The service has no favourites, discounts or live rider coordinates.
- Use loading, empty, blocked, retry and expired-session states throughout. Avoid showing raw exception messages or developer terms. Use plain text for returned content, including restaurant descriptions and assistant messages.

See the [backend guide](../backend/README.md), [implementation plan](../TWIGGY_GENIE_BACKEND_IMPLEMENTATION.md) and [asset manifest](ASSET_MANIFEST.md).
