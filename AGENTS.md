# 3li-vaultwarden

<!-- 3li-brain:start -->
## 3LI Brain: read this first

This project is on ali-workstation and follows the 3LI Brain: repo `3liGlobal/brain`, on the VM
`~/Workspace/3LI GLOBAL/01-Operating-System/Brain` (`$AI_BRAIN`). Before any work, read in this order:

1. `core/AGENTS-BODY.md`: the hard rules. They win over anything in this file.
2. `rules/RULES_INDEX.md`: which `kb/` SOP fits the task. Read that SOP before acting.
3. `memory/MEMORY.md`, then `memory/projects/3li-vaultwarden/INDEX.md`.
4. This file (project rules below), then `.ai/`: MEMORY_INDEX, PROJECT_STATE, CURRENT_WORK, SESSION_HANDOFF.
   Client work: read `CUSTOMER_BRAIN.md` first when the customer folder has one.

Coding is GLM-first (Ali, 11 Dec 2026). Check `ali-ai glm status`, then run the work with
`ali-ai glm run <project> <task> "<brief>"` (questions: `ali-ai glm ask <project> "<question>"`).
If GLM is at its limit or logged out, stop and ask Ali. Never use Claude for heavy work without Ali's yes for that task.
Save lasting company facts in the Brain memory, project facts in this project's `.ai/`.
Cloud threads (claude.ai) read the Brain from the attached `3liGlobal/brain` repo and never push to it
(`kb/sops/claude-projects-brain.md`).
<!-- 3li-brain:end -->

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
