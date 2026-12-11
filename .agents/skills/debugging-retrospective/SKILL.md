---
name: debugging-retrospective
description: "Turn a debugging session into durable memory"
---

# debugging-retrospective

> Project: 3li-vaultwarden

Symptom → reproduction → **evidence before code changes** → hypothesis list marked confirmed/rejected → root cause (only when confirmed; a guess is a hypothesis) → smallest correct fix → regression test → verification → check whether the same pattern exists elsewhere.

Then route what you learned: reusable diagnostic → `.ai/knowledge/DEBUGGING_PLAYBOOK.md`; trap for the next agent → `.ai/knowledge/KNOWN_GOTCHAS.md`; significant bug → `.ai/history/BUG_HISTORY.md`; durable lesson → `.ai/knowledge/CRITICAL_LEARNINGS.md`; architectural change → a new ADR.

Read `AGENTS.md` at the repository root first — it carries this project's rules.
