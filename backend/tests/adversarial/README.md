# Adversarial tests

The adversarial cases run with the normal test suite. [Catalog tests](../unit/test_seed.py) check flagged descriptions and raw-text exclusion. [Consent tests](../unit/test_consent.py) reject ambiguous approval. [Checkout tests](../integration/test_commerce_mongodb.py) exercise races and stale previews. [MCP tests](../integration/test_mcp_http.py) check forged identity, closed restaurants and cross-account access. [OAuth and approval tests](../integration/test_approvals_oauth.py) exercise replay, revocation and client isolation.
