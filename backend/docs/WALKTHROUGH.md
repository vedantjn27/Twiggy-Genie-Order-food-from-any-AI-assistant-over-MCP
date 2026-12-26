# Twiggy Genie backend walkthrough

Use a seeded local instance with a fresh evaluation token. The [setup and connection guide](../README.md) includes the commands. The [external MCP acceptance report](eval/mcp-local.md) records the client and target. All order statuses are simulated.

## Why does code hold the confirmation ID?

[Preview](../app/services/commerce.py#L401) creates a random ID and stores its digest with the cart version, profile version, expiry, price, address and ETA. [Chat persistence](../app/db/chat.py#L70) encrypts the pending ID. [Genie](../app/agent/loop.py#L166) shows the receipt and total without exposing the ID to the model or chat client.

[Placement](../app/services/commerce.py#L513) checks ownership and freshness, recomputes the snapshot and consumes the confirmation in the transaction that inserts the order and clears the cart. A cart change, new preview, price change or profile change invalidates the old approval. The unique confirmation index also protects against duplicate orders. [Indexes](../app/db/indexes.py#L47)

An external MCP client can claim that the user consented. The confirmation proves which preview the client submitted. For independent approval, enable phone approval in the web account. [The approval branch](../app/services/commerce.py#L578) records a pending request and returns `APPROVAL_PENDING`. Only the owner with a web JWT can approve or reject it. The transaction rechecks the external grant and all checkout conditions.

## When does Genie ask or act?

[Turn handling](../app/agent/loop.py#L635) asks “Which dish do you mean?” for “make it two” with an empty cart. It also asks when multiple items match an edit or a restaurant change would replace the cart. [Clarification](../app/agent/loop.py#L143) offers concrete choices after repeated ambiguity.

For a specific dish or a constrained meal, [browse](../app/agent/loop.py#L506) searches the catalog. Choosing a numbered option uses the stored dish ID and requested quantity. Genie remembers the last edited dish for follow-up requests. When there is only one displayed option, a quantity change updates the selection until the user adds it. “Yes but make it two” edits the cart and triggers a new preview. [Consent classification](../app/agent/consent.py#L22) matches the whole message. [The consent gate](../app/agent/loop.py#L205) runs before extraction and is the only place in Genie that invokes placement. The model emits a structured intent and has no placement operation.

## One measured failure and the fix

The [Phase 9 first run](eval/phase9/REPORT.md) failed intent 5. A model copied the account's ₹400 preferred budget into the order's hard limit, eliminating every ten-portion alternative. [Limit handling](../app/agent/loop.py#L347) now distinguishes a profile preference from an explicit ceiling. A previously saved hard limit still applies.

The corrected run found no paneer biryani in Pune and offered alternatives. The simulator selected ten portions of Masala Dosa (Special). The preview showed ₹2,860 and a budget warning. A later “yes” produced the separate amount prompt. A third action confirmed ₹2,860 and the persisted order matched the preview. [Failure history](eval/FAILURES.md)

## How do the checks stay independent?

[Evaluation](../scripts/eval.py#L188) creates a fresh user per intent and drives the public chat API. The [checker](../scripts/eval_check.py#L189) uses the supplied JSON to calculate feasible dishes and validate actual cart and order snapshots. It checks the consent sequence and rejects an unexplained refusal when a feasible dish exists. It imports no production policy.

[The policy](../app/domain/policy.py#L181) checks city, opening status, diet, declared allergens, spice, totals and delivery time. A dish can pass the declared tags while kitchen cross-contact remains unknown. Unknown allergens require acknowledgement. Delivery is an estimate using a city centroid when coordinates are unavailable.

## What happens when Gemini is rate limited?

[The router](../app/llm/router.py#L146) records the failure, puts the model on cooldown and tries the next configured provider. All providers receive the same structured input. If none is available, a tightly recognized meal request can use a local search. Other inputs return an availability error. A provider failure cannot replay a cart write.

[Catalog projection](../app/db/catalog.py#L10) excludes raw restaurant descriptions. Untrusted descriptions cannot set an address, close another restaurant or supply consent. The model does not receive the user's address or a tool for changing it.
