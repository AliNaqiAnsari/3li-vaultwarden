#!/usr/bin/env python3
"""Install the AI memory pre-commit gate without corrupting existing hooks.

The installer resolves Git's effective hooks path (including linked worktrees
and ``core.hooksPath``), owns only a recognisable managed hook, and refuses to
rewrite an unrelated hook.  That refusal is intentional: appending shell to an
arbitrary Python/Node hook, or after an unconditional ``exit``, is silent data
loss disguised as integration.
"""
from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

BEGIN = "# >>> ai-memory-system >>>"
END = "# <<< ai-memory-system <<<"
MANAGED_SIGNATURE = "# Managed-AI-Memory-Hook: v2"

HOOK = f"""#!/usr/bin/env bash
{MANAGED_SIGNATURE}
# Installed by ~/.claude/ai-memory/install-hooks.py. Re-run the installer to update.
set -u

{BEGIN}
_ai_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"

if [ "${{AI_MEMORY_SKIP:-0}}" = "1" ]; then
  echo "⚠  AI_MEMORY_SKIP=1 — memory validation bypassed for this commit."
  echo "   The governance findings still stand. Fix them in your next commit."
elif [ -d "$_ai_root/.ai" ]; then
  _ai_validator=""
  for _candidate in \
    "$_ai_root/scripts/ai-memory/validate.py" \
    "$HOME/.claude/ai-memory/validate.py"
  do
    if [ -f "$_candidate" ]; then
      _ai_validator="$_candidate"
      break
    fi
  done

  if [ -z "$_ai_validator" ]; then
    echo "✗ AI memory is present but no validator is available." >&2
    echo "  Repair with: python3 ~/.claude/ai-memory/bootstrap.py" >&2
    exit 1
  fi

  if ! python3 "$_ai_validator" --root "$_ai_root" --require-installed --staged; then
    echo "" >&2
    echo "✗ AI memory validation failed — commit blocked." >&2
    echo "  Fix the findings, or bypass once with AI_MEMORY_SKIP=1 git commit ..." >&2
    exit 1
  fi

  if [ -f "$_ai_root/validators/memory-validate.mts" ] &&
     ! grep -q "AI_MEMORY_PYTHON_BRIDGE" "$_ai_root/validators/memory-validate.mts"; then
    if ! command -v npx >/dev/null 2>&1; then
      echo "✗ validators/memory-validate.mts exists but npx is unavailable." >&2
      exit 1
    fi
    if ! (cd "$_ai_root" && npx tsx validators/memory-validate.mts); then
      echo "✗ Repository memory validator failed — commit blocked." >&2
      exit 1
    fi
  fi
fi
{END}
"""


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=20,
    )


def git_root(start: Path) -> Path | None:
    result = run_git(start, "rev-parse", "--show-toplevel")
    return Path(result.stdout.strip()).resolve() if result.returncode == 0 else None


def hooks_dir(root: Path) -> Path:
    """Resolve the path Git itself uses for hooks.

    ``git rev-parse --git-path hooks`` honours both linked-worktree layout and
    ``core.hooksPath``.  Reimplementing those rules with ``root/.git`` is wrong
    whenever `.git` is a file or the hook directory is redirected.
    """
    result = run_git(root, "rev-parse", "--git-path", "hooks")
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(result.stderr.strip() or "git did not return a hooks path")
    path = Path(result.stdout.strip()).expanduser()
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(raw_tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.chmod(0o755)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def remove_legacy_block(existing: str) -> str:
    """Remove one old marker block while preserving all unrelated hook text."""
    pre, rest = existing.split(BEGIN, 1)
    _, post = rest.split(END, 1)
    return (pre.rstrip() + "\n" + post.lstrip("\n")).strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    root = git_root(Path(args.root).resolve())
    if root is None:
        print("Not a git repository — nothing to install.", file=sys.stderr)
        return 2
    try:
        hook_dir = hooks_dir(root)
    except RuntimeError as exc:
        print(f"Cannot resolve Git hooks directory: {exc}", file=sys.stderr)
        return 2
    hook = hook_dir / "pre-commit"

    if hook.is_symlink():
        print(
            f"Refusing to replace symlinked hook: {hook}. Integrate the validator "
            "in the symlink target explicitly.",
            file=sys.stderr,
        )
        return 1
    existing = hook.read_text(encoding="utf-8", errors="replace") if hook.exists() else ""

    if args.uninstall:
        if existing == HOOK:
            hook.unlink()
            print(f"removed managed hook {hook}")
            return 0
        if MANAGED_SIGNATURE in existing:
            print(
                f"Refusing to remove locally modified managed hook: {hook}. "
                "Review its custom content and remove it manually.",
                file=sys.stderr,
            )
            return 1
        if BEGIN in existing and END in existing:
            cleaned = remove_legacy_block(existing)
            if cleaned.strip() in ("#!/usr/bin/env bash", "#!/bin/sh", ""):
                hook.unlink()
                print(f"removed legacy hook {hook}")
            else:
                atomic_write(hook, cleaned)
                print(f"removed legacy AI-memory block from {hook}; unrelated hook preserved")
            return 0
        print("AI-memory hook not present — nothing to remove.")
        return 0

    if existing and existing != HOOK:
        label = "locally modified managed" if MANAGED_SIGNATURE in existing else "unmanaged"
        print(
            f"Refusing to alter existing {label} pre-commit hook: {hook}\n"
            "Integrate `python3 scripts/ai-memory/validate.py --require-installed "
            "--staged` in that hook's native framework, or move it aside deliberately "
            "and rerun this installer.",
            file=sys.stderr,
        )
        return 1

    action = "updated" if existing else "created"
    atomic_write(hook, HOOK)
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"pre-commit hook {action}: {hook}")
    print("  runs: validate.py --require-installed --staged")
    print("  bypass once: AI_MEMORY_SKIP=1 git commit ...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
