# Frontend boundary

The frontend will be implemented separately after the backend. No frontend dependencies or demo application are installed.

Use the backend's published REST/OpenAPI and SSE contracts. Required final screens include streaming Genie chat, readable tool calls, live cart, preview/confirmation, profile/auth, browsing and order tracking. Section 16 of the root implementation plan defines the full target contract.

The backend exposes authentication, profiles, catalog, cart, checkout, order tracking and streaming chat routes. Use `/api/meta` for supported options. Keep access tokens in memory. The browser refresh cookie requires HTTPS and an explicitly allowed frontend origin. See the [Genie chat event contract](../backend/README.md#genie-chat).

The backend guide also covers [preference memory and tracking](../backend/README.md#preference-memory-and-tracking), [voice input](../backend/README.md#voice-input), [group ordering](../backend/README.md#group-ordering), and [phone approval and optional OAuth](../backend/README.md#phone-approval-and-optional-oauth). The consent page must show the registered client and requested access before the user decides.
