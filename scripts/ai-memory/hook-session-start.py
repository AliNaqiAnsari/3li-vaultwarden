#!/usr/bin/env python3
"""Shared Claude Code / Codex SessionStart hook for repository memory.

Both agents pass one JSON object on stdin and accept plain text on stdout as
additional context for SessionStart.  This hook intentionally emits paths and
instructions, not file contents: memory files can contain confidential project
context and hook output is copied into transcripts.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


READ_ORDER = (
    ".ai/MEMORY_INDEX.md",
    ".ai/PROJECT_STATE.md",
    ".ai/CURRENT_WORK.md",
    ".ai/SESSION_HANDOFF.md",
    ".ai/discussion/DISCUSSION_INDEX.md",
    ".ai/STANDARDS_REGISTRY.md",
    ".ai/knowledge/CRITICAL_LEARNINGS.md",
    ".ai/knowledge/KNOWN_GOTCHAS.md",
)


def read_payload() -> dict[str, Any]:
    """Read hook input without failing a session on malformed/empty stdin."""
    try:
        raw = sys.stdin.read()
        value = json.loads(raw) if raw.strip() else {}
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def repository_root(payload: dict[str, Any]) -> Path:
    """Resolve the project independently of the process working directory."""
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


def sync_managed_engine(root: Path) -> str | None:
    """Repair/update only manifest-owned engine and wiring files at session start.

    Project facts are always preserved by bootstrap. Unknown local engine variants
    are refused rather than overwritten, and the refusal is surfaced to the agent.
    """
    if os.environ.get("AI_MEMORY_DISABLE_AUTO_SYNC") == "1":
        return "AI-memory managed-file auto-sync disabled by AI_MEMORY_DISABLE_AUTO_SYNC=1."
    canonical = Path.home() / ".claude" / "ai-memory" / "bootstrap.py"
    if not canonical.is_file():
        return "AI-memory canonical bootstrap is unavailable; managed-file drift was not checked."
    try:
        result = subprocess.run(
            [sys.executable, str(canonical), "--root", str(root)],
            capture_output=True,
            text=True,
            timeout=90,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"AI-memory managed-file auto-sync could not run: {type(exc).__name__}: {exc}"
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        return "MEMORY COMPLIANCE: INCOMPLETE — managed-file auto-sync refused. " + detail
    upgraded = re.search(r"(?m)^\s*upgraded\s*:\s*(\d+)", result.stdout)
    created = re.search(r"(?m)^\s*created\s*:\s*(\d+)", result.stdout)
    changed = int(upgraded.group(1)) if upgraded else 0
    changed += int(created.group(1)) if created else 0
    if changed:
        return f"AI-memory managed-file auto-sync repaired/updated {changed} file(s)."
    return None


def main() -> int:
    root = repository_root(read_payload())
    if not (root / ".ai").is_dir():
        print(
            "AI Engineering Memory System is not installed in this repository. "
            "Before substantial work, run the canonical bootstrap and verify the install."
        )
        return 0

    sync_message = sync_managed_engine(root)
    missing = [rel for rel in READ_ORDER if not (root / rel).is_file()]
    print(f"AI Engineering Memory System detected at: {root}")
    if sync_message:
        print(sync_message)
    print("Before substantive work, read these repository files in order:")
    for index, rel in enumerate(READ_ORDER, 1):
        print(f"  {index}. {rel}")
    print(
        "Then check .ai/tasks/active/ for overlapping work and create your own "
        "task record before editing shared files."
    )
    if missing:
        print("MEMORY COMPLIANCE: INCOMPLETE — missing startup context: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
