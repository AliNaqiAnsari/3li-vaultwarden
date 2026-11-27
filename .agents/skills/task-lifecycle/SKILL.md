---
name: task-lifecycle
description: "Start, maintain and close a task correctly"
---

# task-lifecycle

> Project: 3li-vaultwarden

Every agent or subagent assigned substantive repository analysis or edits creates its own unique `.ai/tasks/active/TASK-YYYYMMDD-HHMM-slug.md` before work. A parent task listing subagents is not a substitute. The orchestrating agent must create or verify each claim before delegation. Carry **Task ID, Status, Agent, Objective** — the validator fails without them. Record the agent identity and branch so parallel agents can detect collisions. The validator checks recorded tasks but cannot discover an unrecorded runtime agent.

Keep scope, assumptions, risks, plan, commands, tests, discoveries and remaining work current **as you work**, not afterwards. Update `.ai/CURRENT_WORK.md`.

To close: verify, sync the affected memory documents, update `.ai/SESSION_HANDOFF.md`, then move the task file to `.ai/tasks/completed/`.

Read `AGENTS.md` at the repository root first — it carries this project's rules.
