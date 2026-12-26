# Configuration data

`allergens.yaml` maps user wording to catalog allergen tags and records meanings the data cannot verify. `catalog.yaml` defines the light-meal heuristic, ranking weights, and when acceptance and preparation begin within simulated prep time. The domain loader validates these files before using their values. `language.yaml` defines city aliases, spoken number words and dish term normalization.

The settings in `backend/.env` control fees, taxes, delivery speed, opening-hours enforcement, high-value acknowledgement, and the simulation time scale. `consent.yaml` lists exact phrases for ordinary consent and acknowledgement of unverifiable allergies. `pricing.yaml` supplies evaluation prices and pacing limits. `catalog.yaml` also defines cuisine and ingredient aliases.
