# Security Rules

> Status: Not yet documented — replace with this project's real constraints.
> Evidence needed: auth model, secret storage, data classification, access scopes.

Defaults that always apply: never store secret values anywhere in the repository, record secret **names and purposes** in `.ai/operations/SECRETS_POLICY.md`, and never widen an access scope without an explicit decision recorded as an ADR.
