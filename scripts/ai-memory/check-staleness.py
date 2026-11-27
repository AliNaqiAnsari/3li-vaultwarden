#!/usr/bin/env python3
"""Report .ai/ documents that look stale, so drift is visible instead of silent.

Fresh checkout and sync tools rewrite filesystem mtimes, so an mtime-only check can
declare years-old memory "fresh".  Prefer an explicit document date, then the
file's last Git commit, and use mtime only for untracked files.
"""
from __future__ import annotations
import argparse, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

DATE_PATTERNS = (
    re.compile(
        r"(?im)^\s*(?:>\s*)?(?:[-*]\s+)?(?:\*\*)?"
        r"(?:Last updated|Last verified|Date)(?:\*\*)?\s*:\s*"
        r"(?:\*\*)?\s*(\d{4}-\d{2}-\d{2})"
    ),
    re.compile(
        r"(?im)^\s*\|\s*(?:Last updated|Last verified|Date)\s*\|\s*"
        r"(?:\*\*)?(\d{4}-\d{2}-\d{2})"
    ),
)

def repo_root(start: Path) -> Path:
    try:
        out = subprocess.run(["git","rev-parse","--show-toplevel"], cwd=start,
                             capture_output=True, text=True, timeout=15).stdout.strip()
        if out:
            return Path(out)
    except Exception:
        pass
    for candidate in (start, *start.parents):
        if (candidate / ".ai").is_dir():
            return candidate
    return start

def explicit_date(path: Path) -> datetime | None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    matches = [value for pattern in DATE_PATTERNS for value in pattern.findall(text)]
    if not matches:
        return None
    return datetime.strptime(matches[-1], "%Y-%m-%d").replace(tzinfo=timezone.utc)


def git_date(path: Path, root: Path) -> datetime | None:
    try:
        rel = path.resolve().relative_to(root.resolve())
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ct", "--", str(rel)],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=15,
        )
        value = result.stdout.strip()
        if result.returncode == 0 and value.isdigit():
            return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except Exception:
        pass
    return None


def age_days(path: Path, root: Path):
    try:
        base = explicit_date(path) or git_date(path, root)
        if base is None:
            base = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        return (datetime.now(timezone.utc) - base).total_seconds()/86400
    except Exception:
        return None

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default="."); ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args(); root = repo_root(Path(a.root).resolve()); ai = root/".ai"
    if not ai.is_dir():
        print("no .ai/ directory"); return 1
    rows = []
    for p in sorted(ai.rglob("*.md")):
        d = age_days(p, root)
        if d is not None and d > a.days:
            rows.append((d, str(p.relative_to(root))))
    rows.sort(reverse=True)
    print(f"Stale documents (> {a.days} days): {len(rows)}")
    for d, rel in rows:
        print(f"  {d:6.0f}d  {rel}")
    if not rows:
        print("  none — memory is fresh")
    return 0

if __name__ == "__main__":
    sys.exit(main())
