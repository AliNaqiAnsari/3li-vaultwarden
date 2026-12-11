#!/usr/bin/env python3
"""Manual end-of-session audit.

Lifecycle hooks use ``hook-stop.py`` because agents require exit-2/JSON semantics.
This CLI is for humans and scripts, so it returns the validator's ordinary 0/1.
"""
from __future__ import annotations
import subprocess, sys
from pathlib import Path

def repo_root() -> Path:
    start = Path.cwd().resolve()
    try:
        out = subprocess.run(["git","rev-parse","--show-toplevel"], capture_output=True,
                             text=True, timeout=15).stdout.strip()
        if out:
            return Path(out)
    except Exception:
        pass
    for candidate in (start, *start.parents):
        if (candidate / ".ai").is_dir():
            return candidate
    return start

def main() -> int:
    root = repo_root()
    print("Session close — memory sync check\n")
    validator = root/"scripts/ai-memory/validate.py"
    if not validator.is_file():
        validator = Path(__file__).resolve().with_name("validate.py")
    rc = subprocess.run([
        sys.executable,
        str(validator),
        "--root",
        str(root),
        "--require-installed",
    ]).returncode
    active = list((root/".ai/tasks/active").glob("*.md")) if (root/".ai/tasks/active").is_dir() else []
    print(f"\n  active task file(s): {len(active)}")
    for t in active:
        print(f"    - {t.name}")
    print("\n  Before stopping, confirm:")
    print("    [ ] active task file updated (progress, commands, discoveries, remaining work)")
    print("    [ ] .ai/SESSION_HANDOFF.md rewritten with the exact next action")
    print("    [ ] .ai/discussion/DISCUSSION_INDEX.md read; reply posted if you were named")
    print("    [ ] PROJECT_STATE / CRITICAL_LEARNINGS / BUG_HISTORY / ADR updated if applicable")
    print("    [ ] verified tasks moved to .ai/tasks/completed/")
    return rc

if __name__ == "__main__":
    sys.exit(main())
