# Hooks

Claude Code hooks are configured in `../settings.json`:

- `SessionStart` runs the shared `hook-session-start.py` wrapper and injects the mandatory read order.
- `Stop` runs the shared `hook-stop.py` wrapper. A first validation failure returns exit 2 so the agent continues; `stop_hook_active` prevents an infinite retry loop.

For a git repository, install the pre-commit gate **last**, after the memory system is committed. The installer refuses existing unmanaged or symlinked hooks; preserve and integrate/move those only after explicit owner review:

```bash
python3 scripts/ai-memory/install-hooks.py
```

Escape hatch if a hook ever misbehaves: `AI_MEMORY_SKIP=1 git commit …`, or `install-hooks.py --uninstall`. Say so in your report if you use it.
