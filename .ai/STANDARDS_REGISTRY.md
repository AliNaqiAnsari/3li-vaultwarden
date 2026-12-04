# Standards Registry — what governs work in this project

> **Status:** Not yet populated — replace the placeholders below with this project's real
> bindings. Required by hard rule #15.
> **Evidence required to complete:** which SOPs in `~/.claude/rules/` apply here, this
> repository's own rules, and — most importantly — what the project's gates actually enforce.

Three layers bind work here: global standards, repository rules, and agent behaviour. Where
they conflict the more specific wins, **unless** that would weaken security, truthful
reporting, verification, or memory integrity.

## Layer 1 — Global standards (`~/.claude/rules/`)

Master registry with the trigger for each: `~/.claude/rules/RULES_INDEX.md`.

| Standard | Why it binds this project |
|---|---|
| Hard rule #15 — AI Engineering Memory System | Why `.ai/` exists here |
| _(add the SOPs that actually apply)_ | |

## Layer 2 — Repository rules

`CLAUDE.md` / `AGENTS.md` at the root, plus anything under `docs/`.

## Layer 3 — Agent behaviour

`.claude/rules/`, `.codex/`, and `.agents/skills/` — read before acting. Codex
project hooks require one explicit trust review when first installed or changed.

---

## ⚠️ What the gates ACTUALLY enforce

**Fill this in honestly — it is the highest-value section in this file.** A green build
often proves far less than it appears to.

| Gate | Really enforces | Does **NOT** catch |
|---|---|---|
| `scripts/ai-memory/validate.py` | Structural memory integrity: required files, secret-shaped strings, handoff freshness, task hygiene, code-changed-without-a-task; `--require-installed` also verifies agent wiring and the versioned engine manifest | **Correctness of content.** It cannot tell you whether a fact is true, whether output is safe to send, or whether a document is right |
| Pre-commit hook | Runs the validator on commit — **only if this is a git repository and the hook is installed** | Anything in an agent that never commits |
| CI | _(state whether any exists)_ | |
| Test suite | _(state what it covers)_ | _(state the blind spots)_ |

State plainly which of these **do not exist here.** An agent that assumes a gate exists will
trust output that nothing actually checked.
