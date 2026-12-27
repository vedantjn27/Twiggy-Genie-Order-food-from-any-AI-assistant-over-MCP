# Twiggy Genie

An ordering system where the agent can be wrong and the user is still protected.

The backend and frontend are separate projects. The original supplied dataset is preserved in `twiggy_genie_v1/`. The detailed roadmap is in [the implementation plan](TWIGGY_GENIE_BACKEND_IMPLEMENTATION.md).

## Current status

The backend includes catalog seeding, deterministic ordering rules, browser authentication, profiles, scoped token issuance, and the commerce flow through simulated tracking and cancellation. REST, the authenticated MCP server, and Genie share the same commerce services. Genie streams chat replies, tool activity, cart updates, and previews. External clients can use bearer tokens or optional OAuth. Users can require separate web approval for MCP orders. The separate React frontend includes the cinematic landing page, Genie chat, menus, cart and checkout, profiles, voice, order history and tracking, group orders, assistant connections and approvals.

- [Backend setup](backend/README.md)
- [Preference memory, live tracking, voice and group ordering](backend/README.md#preference-memory-and-tracking)
- [Environment keys and deployment](backend/docs/SETUP.md)
- [Architecture and trust boundaries](backend/ARCHITECTURE.md)
- [Walkthrough and code references](backend/docs/WALKTHROUGH.md)
- [External MCP acceptance](backend/docs/eval/mcp-local.md)
- [Phase completion and outstanding checks](backend/docs/PHASES.md)
- [Frontend setup and implementation](frontend/README.md)
- [Manual acceptance guide](frontend/MANUAL_TESTING.md)
- [Complete first-time project testing workflow](PROJECT_MANUAL_TESTING_GUIDE.md)
- [Frontend/backend capability audit](frontend/IMPLEMENTATION_AUDIT.md)

## Local evaluation

The final local run passed **40 of 40 tasks (100%)** with **zero constraint violations** and 29 simulated orders. The baseline passed 31. The final run covered the supplied intents through the chat API and MCP server with MongoDB and the configured model providers.

| Metric | Full run |
|---|---:|
| Mean tool calls per intent | 6.35 |
| End-to-end latency, p50 / p95 | 5.688 s / 22.953 s |
| Reported input / output tokens | 16,945 / 3,791 |
| Estimated free-tier cost | US$0 |
| Standard list-price equivalent | US$0.009350 |

The full run used local search fallback for 15 intents. The reports preserve the original failures and all measured runs. [Full report](backend/docs/eval/audit_verified/REPORT.md) · [Failure analysis](backend/docs/eval/FAILURES.md) · [Reproduction steps](backend/docs/eval/README.md)

The remaining acceptance work is manual browser testing, a public GitHub repository created after brief unlock, deployment and hosted acceptance. [Deployment handoff](backend/docs/SETUP.md#render-deployment)
