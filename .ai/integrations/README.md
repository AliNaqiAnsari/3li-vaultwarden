# Integrations

One directory per external vendor: `integrations/<vendor>/` containing `OVERVIEW.md`,
`API_MAP.md`, `FIELD_MAPPINGS.md`, `AUTH.md`, `EDGE_CASES.md`, `TROUBLESHOOTING.md`.

Vendor quirks are the single highest-value thing to record here — they are expensive to
rediscover and invisible in the code. Document **observed** behaviour with the evidence
that established it, not what the vendor's docs claim.

Never store credential values. Record the secret's **name and purpose** only.
