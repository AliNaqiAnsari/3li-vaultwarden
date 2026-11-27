---
name: project-bootstrap
description: "Install or repair the AI Engineering Memory System"
---

# project-bootstrap

> Project: 3li-vaultwarden

Run `python3 ~/.claude/ai-memory/bootstrap.py`, then populate every created file from verified repository evidence, then run `python3 scripts/ai-memory/validate.py --require-installed`.

Never invent content. A file may say `Status: Not yet documented`, but it must state the evidence required to complete it.

If the repository is under version control, install the git hook **last**, only after the memory system is committed — `.git/hooks` is shared across every branch and worktree, so a hook installed too early blocks the very commit that would fix it.

Read `AGENTS.md` at the repository root first — it carries this project's rules.
