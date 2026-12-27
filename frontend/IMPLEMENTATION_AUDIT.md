# Frontend and backend coverage audit

Reviewed against the backend implementation plan section 16, the frontend API matrix, supplied design blueprint and current source. Browser testing remains deferred by the user. This is a source/automated-check audit; it cannot certify visual behavior or every live-provider interaction.

## Customer capability coverage

| Capability | Implemented entry point | Source |
|---|---|---|
| Signup, login, refresh and logout | Log in, Sign up, Profile | `src/account`, `src/api/session.ts` |
| Saved profile, known/unknown allergies, city, budget, address and location | Profile | `src/account/profile.tsx` |
| Draft meal preferences | Preferences → Apply to request | `src/preferences.tsx` |
| Real cuisine choices | Landing/Explore | `src/api/catalog.ts`, `src/explore.tsx` |
| Restaurant filters, sort, pagination and unavailable states | Explore | `src/api/discovery.ts`, `src/explore.tsx` |
| Menus, actual prices, diet/spice/allergens and eligibility | Restaurant menu | `src/discovery/menu.tsx` |
| Cart add/edit/remove, replacement and clearing | Menu, desktop panel, Cart | `src/cart/cart.tsx`, `src/cart/state.ts` |
| Persisted order limits and explicit relaxation | Cart → Your order limits | `src/cart/limits.tsx` |
| Receipt, expiry, unknown-allergy acknowledgement and exact-total gate | Review order | `src/cart/checkout.tsx`, `src/cart/receipt.tsx` |
| Stale reviews, version conflicts and uncertain submission recovery | Cart and review | `src/cart/state.ts`, `src/cart/checkout.tsx` |
| Streaming conversation, choices, multi-turn edits, stop and restore | Genie | `src/chat/genie.tsx`, `src/chat/state.ts` |
| Readable progress and order confirmations | Genie response cards | `src/chat/genie.tsx` |
| Recording, transcription editing, voice input and optional speech | Genie microphone and Speak replies | `src/chat/voice-dialog.tsx`, `src/chat/voice.ts`, `src/chat/speech.ts` |
| Order history, pagination, receipts, cancellation and reconnecting tracking | Orders | `src/orders` |
| Usuals at current prices and eligibility | Orders → Your usuals | `src/orders/history.tsx`, `src/orders/data.ts` |
| Host creation, guest joining, personal/shared choices and conflicts | Menu → Groups | `src/groups` |
| Host lock/unlock, split review, expiry and group confirmation | Group room | `src/groups/room.tsx`, `src/groups/review.tsx` |
| One-time connection keys, list, copy and revoke | Profile → Connected assistants | `src/assistants/connections.tsx` |
| Phone-approval setting, approve/reject, expiry and acknowledgements | Order approvals | `src/assistants/approvals.tsx` |
| Registered-client consent | Client-initiated `/oauth/consent` or `/consent` | `src/assistants/consent.tsx`; optional backend configuration required |
| All four adapted food references | Public landing | `src/landing`, `public/assets` |
| Reduced-motion/poster/native video fallbacks | Landing animation controls | `src/landing/film.tsx` |
| Error recovery, page focus, mobile and short-screen styling | Shared application | `src/components/page-access.tsx`, `src/components/page-boundary.tsx`, stylesheets |

## Intentional equivalents and boundaries

The design blueprint is guidance, not a claim of a pixel-for-pixel dashboard clone. The current application has top navigation on desktop and bottom navigation on mobile, a desktop cart panel and a dedicated mobile cart page. Orders contains usuals; there is no separate aggregated home dashboard. Monetary limits appear as labelled values and validation rather than a decorative budget bar. Swaps and relative meal edits are available through Genie; browsing can explicitly replace a restaurant cart. Group sharing uses a privately copied invitation code rather than a credential-bearing invitation URL.

The original plan's raw tool durations/provider diagnostics are deliberately replaced with customer-readable progress, per the user's later direction. The landing introduces the real request composer and ordering steps instead of fabricated chat/receipt examples. Health/readiness, catalog seeding, evaluation credentials, raw MCP discovery and evaluation reports remain developer operations documented under backend. They should not be exposed as customer controls.

Unsupported capabilities are not presented as working features: real fulfilment, payments, live rider GPS, discounts, favourites, a vegan filter and exact restaurant photography have no backend contract. No application TODO/FIXME, coming-soon feature or mock response was found in the source scan. Form placeholders are intentional input hints. Fixed protocol enums, design copy, asset names and status translations are legitimate constants; cities, cuisines, prices, totals, ordering thresholds and order data come from the backend. Tests contain controlled fixtures.

## Verification and outstanding acceptance

The preceding Phase 12 run passed 65 frontend tests and 90 backend tests, including seven MongoDB integrations. It also checked all 44 default OpenAPI paths and 94 schemas against the generated types, local media availability, environment field coverage, ignore rules, builds and code-quality checks. Fresh frontend verification is repeated before this handoff commit.

Source review establishes implemented customer paths for the backend's customer capabilities. It does not prove every browser/device/provider combination. The comprehensive [project manual](../PROJECT_MANUAL_TESTING_GUIDE.md) records the remaining first-use acceptance workflow. OAuth remains locally unconfigured. Browser cookies, accessibility, microphone/speech behavior, visual polish, scroll performance and external assistant interoperability require manual checks. Deployment and publication rights for supplied external media remain separately pending.
