# .ai — AI Engineering Memory System

This directory is the **durable, machine-readable memory** for **3li-vaultwarden**. Any AI agent
(Claude Code, Codex, or another tool) must read it before doing substantive work, and
must update it as part of completing work — documentation sync is part of the change,
not a follow-up.

## Read these first, in order
1. `MEMORY_INDEX.md` — the map. What exists and which document is authoritative.
2. `PROJECT_STATE.md` — where the project actually is right now.
3. `CURRENT_WORK.md` — what is being worked on and by whom.
4. `SESSION_HANDOFF.md` — what the last session did and the safe next action.
5. `STANDARDS_REGISTRY.md` — which rules and real gates bind this repository.
6. `knowledge/CRITICAL_LEARNINGS.md` — expensive lessons that must not be relearned.
7. `knowledge/KNOWN_GOTCHAS.md` — traps that must not recur.

## Source-of-truth hierarchy
1. Explicit current instruction from the project owner
2. Verified production configuration
3. Executable tests and schemas
4. Current source code
5. Accepted ADRs (`decisions/`)
6. `PROJECT_STATE.md`
7. Other `.ai/` documents
8. Historical documents
9. Agent inference (lowest — always label it)

When sources conflict: **do not silently pick one.** Record the conflict, cite the
evidence, resolve it if the repository can settle it, and escalate only when it turns
on business intent.

## Hard rules
- **Never** store secrets, tokens, keys, passwords, session cookies or customer data.
  Document a secret's *name and purpose* only.
- Label uncertainty explicitly (`Status: Unverified` + evidence + what would verify it).
- Preserve history. Supersede ADRs; never rewrite them to look tidy.
- Keep indexes short; put depth in the specific file.

Validate at any time: `python3 scripts/ai-memory/validate.py`
