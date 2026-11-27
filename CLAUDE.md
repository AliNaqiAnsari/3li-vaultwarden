# 3li-vaultwarden

## Before doing anything substantive

Read, in order:

1. `.ai/MEMORY_INDEX.md` — what this project is and where knowledge lives
2. `.ai/PROJECT_STATE.md` — where the project is **now**
3. `.ai/CURRENT_WORK.md` — what is in flight
4. `.ai/SESSION_HANDOFF.md` — what the last agent left behind
5. `.ai/STANDARDS_REGISTRY.md` — which standards apply and what gates really enforce
6. `.ai/knowledge/CRITICAL_LEARNINGS.md` — expensive lessons that must not be relearned
7. `.ai/knowledge/KNOWN_GOTCHAS.md` — traps that must not recur

Each agent or subagent assigned substantive repository analysis or edits must create its own unique task file in `.ai/tasks/active/` before work. A parent task that merely lists subagents is not a substitute; the orchestrating agent must ensure each claim exists before delegation. The validator checks task schema and ledger coherence, but cannot discover unrecorded runtime agents.

## Non-negotiables

- **The repository is the memory.** Conversation history is not shared between tools
  and does not persist. If it is not written down here, the next agent will not know it.
- **Never invent** architecture, business rules, commands or history. Populate only from
  verified evidence. Label anything unproven `Status: Unverified` with the evidence needed.
- **Never store secrets** — names and purposes only.
- **Documentation sync is part of the change**, not a follow-up task.
- **Never claim done** while required checks are failing or were not run. State the real
  verification status, including anything skipped.
- Historical decisions are never rewritten — supersede them with a new ADR.

## Before stopping

Update `.ai/SESSION_HANDOFF.md`, move verified tasks to `.ai/tasks/completed/`, and run:

```bash
python3 scripts/ai-memory/validate.py --require-installed
```
