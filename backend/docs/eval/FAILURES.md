# Evaluation failures and fixes

The [baseline](baseline/REPORT.md) ran all 40 supplied intents. It passed 31 and recorded zero constraint violations. Nine failures affected task completion or the choice of food. The [first rerun](verified/REPORT.md) and [final local run](final_local/REPORT.md) used fresh accounts and the same inputs. Provider responses vary between runs.

| Baseline IDs | Observation and cause | Change |
|---|---|---|
| 5 | Pune had no eligible paneer biryani. The assistant offered alternatives and the simulator stopped there, leaving the separate amount approval untested. | The simulator selects the first eligible alternative and specifies the original quantity. Genie accepts a numbered choice with a portion count and still requires both confirmations. |
| 7, 21 | The dinner searches returned no match despite 169 eligible dishes in Bengaluru and 160 in Delhi. The Delhi trace explicitly used “dinner” as a cuisine. | Meal descriptions are removed from literal dish and cuisine filters. The original diet, exclusion and price remain enforced. |
| 13, 27 | The dessert requests returned Bhel Puri and Pav Bhaji. Both met the safety limits but belonged to Street Food. | Resolve a dessert request to the catalog's Desserts cuisine. The checker independently verifies the restaurant cuisine. |
| 19 | The assistant substituted Schezwan Fried Rice for egg fried rice without asking. The selected dish passed the declared allergen checks, but the user had never chosen a substitute. | Check the original ingredient words against the user's exclusions as well as the model's dish field. Ask before adding an alternative. |
| 20 | Mumbai had no eligible dessert. The assistant offered unrelated dishes from other cuisines. | Explain the missing match. When a price ceiling alone excludes otherwise suitable dishes, report the lowest eligible total without changing the cart or ceiling. |
| 28, 35 | Both dairy-free dinner searches failed with `LLM_UNAVAILABLE` after Gemini cooldowns and failed Groq requests. | Skip repeated immediate calls on transient provider failures. A narrow local parser can still search for a recognized meal with explicit limits. It cannot place an order. |

## Checkout evidence

Intent 5 went from zero orders to one confirmed simulated order. The user selected option 1 for ten portions of Chole Bhature (Combo) at ₹409 each. The preview showed ₹4,090. A later “yes” elicited the separate ₹4,090 prompt. Only the next turn, with the exact amount, placed the order. The persisted snapshot matched the preview.

## Provider behavior

Gemini Flash produced zero valid extractions in 14 baseline attempts. Thirteen requests returned HTTP 504. The router also recorded six HTTP 503 responses, six missing-constraint responses and five unavailable calls across providers. These events remain in the original JSON even when a fallback succeeded. No baseline attempt returned HTTP 429.

## First rerun

The first rerun passed 21 of 40 with zero constraint violations. All nine baseline failures passed, but 19 other requests failed.

- Intent 8 had 23 eligible chicken biryanis in Mumbai. The trace showed a generated “Indian” cuisine filter, while the catalog classified the matches as “Biryani”. The agent now drops an inferred cuisine when a named dish was supplied without that cuisine.
- The other 18 failures returned `LLM_UNAVAILABLE`. A Groq timeout and Gemini cooldowns left the router without a usable provider. The local search grammar covered seven requests, including intent 27 after a Gemini HTTP 429. It now recognizes additional meal, quantity, allergy and named-dish phrasing. The fallback can browse and ask for a choice, and checkout still uses the ordinary consent gate.
- The unavailable requests were 10, 12, 15, 16, 17, 19, 22, 23, 24, 26, 29, 30, 31, 33, 36, 37, 38 and 40. The full run preserves the original provider failures and the rate-limited request.

## Phase 7 full run and targeted retest

The final full run passed **39/40** with zero constraint violations. All 19 failures from the first rerun passed. The local search fallback handled 19 requests. Gemini returned HTTP 429 on intents 14 and 28, and both passed.

Intent 27 requested a dessert under ₹150 in Delhi. The model supplied a minimum spice level of 3 even though the user gave no spice preference. The trace showed this unnecessary limit in the saved cart contract. It eliminated all 22 otherwise eligible desserts. Genie now requires a spice signal before using that minimum. Existing cart limits remain enforced by the shared policy.

The [targeted retest](spice_retest/REPORT.md) passed **1/1**. Gemini Flash returned HTTP 429 and Flash-Lite succeeded after a retry. The simulator chose Fruit Custard (Large) for ₹126 and confirmed the preview. The stored order matched. The complete run retains its original 39/40 result.

## Phase 9

The [first Phase 9 run](phase9/REPORT.md) passed 39 of 40. The model copied the profile's ₹400 preferred budget into the hard order limit for intent 5. The trace showed `max_total=400`, which prevented every ten-portion alternative. The agent now preserves the profile budget as a preference when the user supplies no spending ceiling. Explicit and previously saved limits still apply.

The [fresh full run](phase9_final/REPORT.md) passed 40 of 40 with zero violations. In Pune, the simulator selected ten portions of Masala Dosa (Special). The ₹2,860 preview warned about the usual budget. A later yes triggered the amount prompt and a separate acknowledgement placed the order. The independent checker verified the persisted snapshot.

## Backend audit

The [audit run](audit/REPORT.md) and [final verification](audit_verified/REPORT.md) each passed 40 of 40 intents with zero violations. The second run followed changes to group and chat audit records and relative spice edits. It used the local meal-search fallback on 15 intents after provider failures. The report records provider attempts and the checker verified the resulting carts and orders.
