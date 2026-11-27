#!/usr/bin/env python3
"""Shared Claude Code / Codex Stop hook for repository memory.

Hook contract (common to both agents):

* success: exit 0 with no stdout;
* first validation failure: write the reason to stderr and exit 2, which asks
  the agent to continue and repair memory;
* repeated Stop after that continuation: exit 0 with valid JSON carrying a UI
  warning.  This loop guard prevents a broken validator from trapping a session
  forever while still making the incomplete state explicit.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

MAX_REASON_CHARS = 6000


def read_payload() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        value = json.loads(raw) if raw.strip() else {}
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def repository_root(payload: dict[str, Any]) -> Path:
    candidates = [
        os.environ.get("AI_MEMORY_PROJECT_DIR"),
        os.environ.get("CLAUDE_PROJECT_DIR"),
        payload.get("cwd"),
        os.getcwd(),
    ]
    for raw in candidates:
        if not isinstance(raw, str) or not raw.strip():
            continue
        start = Path(raw).expanduser().resolve()
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=start,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                return Path(result.stdout.strip()).resolve()
        except (OSError, subprocess.SubprocessError):
            pass
        for candidate in (start, *start.parents):
            if (candidate / ".ai").is_dir():
                return candidate
    return Path.cwd().resolve()


def validator_for(root: Path) -> Path:
    local = root / "scripts" / "ai-memory" / "validate.py"
    return local if local.is_file() else Path(__file__).resolve().with_name("validate.py")


def validation_reason(root: Path) -> tuple[int, str]:
    validator = validator_for(root)
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(validator),
                "--root",
                str(root),
                "--require-installed",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, f"validator could not run: {type(exc).__name__}: {exc}"

    if result.returncode == 0:
        return 0, ""
    detail = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if not detail:
        detail = f"validator exited {result.returncode} without diagnostic output"
    if len(detail) > MAX_REASON_CHARS:
        detail = detail[:MAX_REASON_CHARS] + "\n… output truncated by Stop hook"
    return result.returncode, detail


def main() -> int:
    payload = read_payload()
    root = repository_root(payload)
    return_code, detail = validation_reason(root)
    if return_code == 0:
        # Stop requires either empty stdout or valid JSON.  Keep success silent.
        return 0

    reason = (
        "MEMORY COMPLIANCE: INCOMPLETE. Repair repository memory before claiming "
        f"completion.\n\n{detail}\n\nRequired next action: run "
        "`python3 scripts/ai-memory/validate.py --require-installed`, repair the "
        "reported items, and update .ai/SESSION_HANDOFF.md."
    )

    if payload.get("stop_hook_active") is True:
        # Claude and Codex both accept systemMessage on a successful Stop hook.
        # Valid JSON (rather than plain text) is mandatory for Codex Stop.
        print(json.dumps({"systemMessage": reason}, ensure_ascii=False))
        return 0

    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
