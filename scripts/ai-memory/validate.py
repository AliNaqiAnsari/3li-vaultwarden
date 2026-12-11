#!/usr/bin/env python3
"""
AI Engineering Memory System — validator.

Turns "please remember to document" into "the workflow fails when governance is
ignored". Run it manually, from a git pre-commit hook, from a Claude/Codex hook, or in CI.

Exit codes:
    0  clean (warnings and advisories may still be printed)
    1  violations found (or, under --ci, warnings/advisories too)

Usage:
    python3 scripts/ai-memory/validate.py [--root PATH] [--staged] [--ci] [--quiet]

── THE SEVERITY CONTRACT (load-bearing — read before adding a rule) ────────────

  violation  Blocks ALWAYS. Reserved for findings with no honest reading in
             which they are fine: a committed credential, a task that claims
             completion with no verification, a flag introduced with no
             registry row.
  warning    INFORMS. Never blocks a local commit. Blocks only under --ci.
  advisory   INFORMS. Never blocks a local commit. Blocks only under --ci.

🔴 --strict IS NOW A NO-OP, ACCEPTED ONLY FOR COMPATIBILITY.

Older pre-commit hooks ran `validate.py --strict --staged`, and --strict used to
promote every warning to a violation. That single decision turned every
heuristic into a commit blocker, and produced five reproduced time bombs:

  · a SESSION_HANDOFF.md older than 7 days blocked EVERY commit in the repo —
    nobody had to do anything wrong, the calendar did it;
  · an active task older than 14 days did the same, punishing agents for keeping
    a task open for the duration of the work exactly as instructed;
  · one untracked (or .gitignored) file under .ai/ blocked every commit in the
    repository, because the secret scan walked the WORKTREE rather than the index;
  · creating your FIRST task blocked, because bootstrap ships CURRENT_WORK.md
    saying "No active task" — the documented happy path was refused;
  · the report printed "✅ MEMORY COMPLIANCE: OK" while exiting 1.

--strict remains neutralised for compatibility: it is parsed and ignored. The
current local hook runs `--require-installed --staged` and blocks objective
VIOLATIONS only. --ci is the strict gate, where a false positive costs a re-run
rather than a bricked commit.

A validator that blocks falsely teaches `git commit --no-verify`, and a bypassed
validator is a dead validator — it protects nothing from then on. So: anything
that can fire on a legitimate commit belongs in warning or advisory, never in
violation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

REQUIRED = [
    ".ai/README.md",
    ".ai/MEMORY_INDEX.md",
    ".ai/PROJECT_STATE.md",
    ".ai/CURRENT_WORK.md",
    ".ai/SESSION_HANDOFF.md",
    ".ai/PLANS.md",
    ".ai/product/BUSINESS_RULES.md",
    ".ai/architecture/SYSTEM_OVERVIEW.md",
    ".ai/decisions/DECISION_INDEX.md",
    ".ai/engineering/DEFINITION_OF_DONE.md",
    ".ai/operations/DEPLOYMENT_RUNBOOK.md",
    ".ai/integrations/INTEGRATION_REGISTRY.md",
    ".ai/knowledge/CRITICAL_LEARNINGS.md",
    ".ai/history/BUG_HISTORY.md",
    ".ai/tasks/TASK_INDEX.md",
]
# The standards registry is part of the installed spine. It tells an agent which
# global, repository and tool-specific rules apply, and — critically — what the
# repository's gates actually enforce. The canonical bootstrap creates it; an
# older tree is repaired by running bootstrap before substantive work.
REQUIRED.append(".ai/STANDARDS_REGISTRY.md")

# ``--require-installed`` is an installation audit, not merely a spine check.
# Every file emitted by the canonical bootstrap is required so a half-installed
# tree cannot claim full compliance while whole product, architecture, runbook,
# template, or audit sections are absent.
FULL_MEMORY_REQUIRED = (
    ".ai/README.md",
    ".ai/MEMORY_INDEX.md",
    ".ai/PROJECT_STATE.md",
    ".ai/CURRENT_WORK.md",
    ".ai/SESSION_HANDOFF.md",
    ".ai/PLANS.md",
    ".ai/STANDARDS_REGISTRY.md",
    ".ai/product/PRODUCT_VISION.md",
    ".ai/product/PRODUCT_SCOPE.md",
    ".ai/product/BUSINESS_RULES.md",
    ".ai/product/USER_ROLES.md",
    ".ai/product/USER_JOURNEYS.md",
    ".ai/product/TERMINOLOGY.md",
    ".ai/product/OUT_OF_SCOPE.md",
    ".ai/architecture/SYSTEM_OVERVIEW.md",
    ".ai/architecture/COMPONENTS.md",
    ".ai/architecture/DATA_FLOW.md",
    ".ai/architecture/DEPENDENCIES.md",
    ".ai/architecture/INTEGRATIONS.md",
    ".ai/architecture/DEPLOYMENT.md",
    ".ai/architecture/SECURITY_MODEL.md",
    ".ai/architecture/PERFORMANCE_MODEL.md",
    ".ai/decisions/README.md",
    ".ai/decisions/DECISION_INDEX.md",
    ".ai/engineering/CODING_STANDARDS.md",
    ".ai/engineering/REPOSITORY_MAP.md",
    ".ai/engineering/API_STANDARDS.md",
    ".ai/engineering/DATABASE_STANDARDS.md",
    ".ai/engineering/FRONTEND_STANDARDS.md",
    ".ai/engineering/BACKEND_STANDARDS.md",
    ".ai/engineering/TESTING_STANDARDS.md",
    ".ai/engineering/ERROR_HANDLING.md",
    ".ai/engineering/OBSERVABILITY.md",
    ".ai/engineering/DEFINITION_OF_DONE.md",
    ".ai/operations/ENVIRONMENTS.md",
    ".ai/operations/DEPLOYMENT_RUNBOOK.md",
    ".ai/operations/ROLLBACK_RUNBOOK.md",
    ".ai/operations/INCIDENT_RESPONSE.md",
    ".ai/operations/BACKUP_RECOVERY.md",
    ".ai/operations/SECRETS_POLICY.md",
    ".ai/integrations/README.md",
    ".ai/integrations/INTEGRATION_REGISTRY.md",
    ".ai/integrations/AUTHENTICATION_METHODS.md",
    ".ai/integrations/WEBHOOKS.md",
    ".ai/integrations/RATE_LIMITS.md",
    ".ai/knowledge/CRITICAL_LEARNINGS.md",
    ".ai/knowledge/KNOWN_GOTCHAS.md",
    ".ai/knowledge/REJECTED_APPROACHES.md",
    ".ai/knowledge/DEBUGGING_PLAYBOOK.md",
    ".ai/knowledge/PERFORMANCE_LEARNINGS.md",
    ".ai/history/CHANGELOG.md",
    ".ai/history/BUG_HISTORY.md",
    ".ai/history/INCIDENT_HISTORY.md",
    ".ai/history/MIGRATION_HISTORY.md",
    ".ai/history/RELEASE_HISTORY.md",
    ".ai/tasks/TASK_INDEX.md",
    ".ai/tasks/active/.gitkeep",
    ".ai/tasks/completed/.gitkeep",
    ".ai/tasks/abandoned/.gitkeep",
    ".ai/templates/ADR_TEMPLATE.md",
    ".ai/templates/TASK_TEMPLATE.md",
    ".ai/templates/BUG_TEMPLATE.md",
    ".ai/templates/INCIDENT_TEMPLATE.md",
    ".ai/templates/EXEC_PLAN_TEMPLATE.md",
    ".ai/templates/SESSION_HANDOFF_TEMPLATE.md",
    ".ai/templates/DISCUSSION_TEMPLATE.md",
    ".ai/discussion/README.md",
    ".ai/discussion/DISCUSSION_INDEX.md",
    ".ai/discussion/open/.gitkeep",
    ".ai/discussion/resolved/README.md",
    ".ai/audits/MEMORY_AUDIT.md",
    ".ai/audits/DOCUMENTATION_GAPS.md",
    ".ai/audits/TECHNICAL_DEBT.md",
    ".ai/audits/SECURITY_FINDINGS.md",
)

# 2026.11.16.01: repository-relative paths are compared in POSIX form (Windows 365 is the main machine; backslash
# paths broke every prefix rule, e.g. the format-documentation allowance and the scripts/ai-memory scan exclusion).
ENGINE_VERSION = "2026.12.05.01"
ENGINE_FILES = (
    "bootstrap.py",
    "check-staleness.py",
    "hook-session-start.py",
    "hook-stop.py",
    "install-hooks.py",
    "session-close.py",
    "validate.py",
)

# These files turn a `.ai/` folder into an installation that Claude Code and
# Codex can actually discover and enforce. They are required only for the
# explicit installation audit; ordinary validation remains usable in legacy
# branches where the system is absent or intentionally partial.
INSTALL_REQUIRED = (
    "CLAUDE.md",
    "AGENTS.md",
    ".claude/settings.json",
    ".codex/config.toml",
    ".codex/hooks.json",
    ".agents/skills/project-bootstrap/SKILL.md",
    ".agents/skills/task-lifecycle/SKILL.md",
    ".agents/skills/debugging-retrospective/SKILL.md",
    ".agents/skills/memory-maintenance/SKILL.md",
    "scripts/ai-memory/engine-manifest.json",
) + tuple(f"scripts/ai-memory/{name}" for name in ENGINE_FILES)

# Secret-shaped strings must never land in .ai/. Coverage is driven by the
# credential formats these repositories actually handle — an OpenAI-only scanner
# is a scanner that does not work here.
SECRET_PATTERNS = [
    (r"\bsk-[A-Za-z0-9_\-]{16,}", "OpenAI-style secret key"),
    (r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}", "Stripe secret/restricted key"),
    (r"\bwhsec_[A-Za-z0-9_\-]{16,}", "webhook signing secret"),
    (r"\bxox[baprs]-[A-Za-z0-9\-]{10,}", "Slack token"),
    (r"\bgh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\bpat-[a-z0-9]+-[A-Za-z0-9-]{20,}\b", "HubSpot private-app token"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
    (r"\bAIza[0-9A-Za-z_\-]{35}\b", "Google API key"),
    # 🔴 Telegram bot ids are NOT capped at 10 digits — 11-digit ids have been
    # minted for years, and the old \d{8,10} bound silently skipped every one of
    # them. Telegram is this platform's primary channel; that was the single most
    # likely credential to be pasted into a note here, and it was invisible.
    (r"\b\d{6,14}:AA[A-Za-z0-9_\-]{30,}\b", "Telegram bot token"),
    (r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}", "JSON Web Token"),
    # 🔴 An EMPTY username is the canonical Redis AUTH form — redis://:pass@host —
    # and is legal for the others too. Requiring at least one username character
    # missed the exact shape the docs for this stack tell you to write.
    (r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|rediss?|amqps?)://"
     r"[^\s:/@]*:[^\s@/]{6,}@", "connection string with inline password"),
    # Azure Storage connection string — this platform stores all media in Azure
    # Blob Storage, and its account key was previously invisible to the scanner.
    (r"(?i)AccountKey\s*=\s*[A-Za-z0-9+/]{40,}={0,2}", "Azure Storage account key"),
    (r"(?i)SharedAccessSignature\s*=\s*[^\s;'\"]{20,}", "Azure SAS token"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key block"),
    (r"\bBearer\s+[A-Za-z0-9._\-]{30,}", "bearer token"),
    (r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*"
     r"['\"][^'\"\s]{8,}['\"]", "inline credential assignment"),
    (r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*"
     r"[A-Za-z0-9/+_\-]{20,}\b", "inline credential assignment"),
]

# 🔴 Raw key material with no recognisable vendor prefix used to ship clean — the
# scanner only knew prefixes. That included a PEM private key pasted WITHOUT its
# "-----BEGIN" header line, which is exactly what arrives when somebody copies the
# middle of a key file.
#
# Thresholds are chosen so ordinary documentation survives:
#   · hex ≥ 64 — a full 40-char git SHA stays legal, a 32-byte key does not;
#   · base64 ≥ 44 (= 32 raw bytes) AND mixed case AND a digit, so a long
#     hyphen-free word, a file path, or a wrapped sentence can never reach it.
HIGH_ENTROPY_PATTERNS = [
    (re.compile(r"\b[0-9a-fA-F]{64,}\b"), "long hex string (possible raw key material)"),
    (re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{44,}={0,2}(?![A-Za-z0-9+/])"),
     "long base64 blob (possible raw key material)"),
]


def _looks_random(token: str) -> bool:
    """Mixed-class and long enough that it cannot be prose, a path, or a hash id."""
    return (len(token) >= 44
            and any(c.islower() for c in token)
            and any(c.isupper() for c in token)
            and any(c.isdigit() for c in token))


# ── Placeholder recognition ───────────────────────────────────────────────────
#
# Documenting a secret's NAME is required and must not trip the scanner. The
# suppression is applied to the MATCHED VALUE, never to the whole line — a
# line-level allow-list is a hole, not a feature, because
#     "From 1Password: ghp_<a real token>"
# would then never be scanned at all.
#
# 🔴 And as of this revision a placeholder word must characterise the WHOLE
# value rather than merely appear inside it. The old allow-list held bare
# substrings ("example", "sample", "redacted", "dummy", "fake", "xxxxxx") matched
# anywhere in the value, so
#     ghp_exampleR4tY8uInB2kQ7xZv1nR4tY8uI
# was waved through: the word "example" sat inside a live-shaped token and
# suppressed it. Structural placeholders (${VAR}, <angle>, xxxx, ****) still
# suppress on sight — they cannot BE a credential. Word placeholders now have to
# survive a residue test: strip the word and the vendor prefix, and if a long
# mixed-class run remains, it is a credential wearing a costume.
STRUCTURAL_PLACEHOLDER = re.compile(
    r"(\$\{[A-Za-z_][A-Za-z0-9_]*\}|\$[A-Za-z_][A-Za-z0-9_]*|<[^>]{2,40}>|"
    r"x{6,}|X{6,}|\*{4,}|\.{3,}|…)"
)
WORD_PLACEHOLDER = re.compile(
    r"(?i)(your[_-]?|change[_-]?me|placeholder|example|redacted|dummy|fake|sample|"
    r"not[_-]?a[_-]?real|never committed|not committed|insert[_-]?|replace[_-]?)"
)
# Vendor prefixes are structure, not entropy — they must not count as "random".
KNOWN_PREFIX = re.compile(
    r"(?i)^(sk-|sk_live_|sk_test_|rk_live_|rk_test_|whsec_|xox[baprs]-|gh[pousr]_|"
    r"AKIA|AIza|Bearer\s+|eyJ|AccountKey\s*=\s*|SharedAccessSignature\s*=\s*)"
)


def is_placeholder_value(value: str) -> bool:
    """True when the match is a reference or an obvious stand-in, not a credential."""
    if STRUCTURAL_PLACEHOLDER.search(value):
        return True
    if not WORD_PLACEHOLDER.search(value):
        return False
    residue = WORD_PLACEHOLDER.sub(" ", KNOWN_PREFIX.sub("", value))
    for run in re.findall(r"[A-Za-z0-9]{16,}", residue):
        classes = sum((any(c.islower() for c in run),
                       any(c.isupper() for c in run),
                       any(c.isdigit() for c in run)))
        if len(run) >= 20 and classes >= 2:
            return False          # a placeholder word pasted next to a real token
    return True


# The two directories that exist to document integration and operational
# credentials, where an example of a credential's SHAPE is the point of the file.
FORMAT_DECLARATION = re.compile(
    r"(?i)\b(format|shape|looks like|will look|of the form|e\.?g\.?|example|examples|"
    r"sample|pattern|syntax|template)\b"
)
SHAPE_DOC_PREFIXES = (".ai/integrations/", ".ai/operations/")

# Binary-ish payloads are skipped by extension, then by a NUL sniff. Everything
# else under .ai/ is scanned: a pasted .json API response, a .env sample, a .sql
# dump, a .yml fixture and a .log excerpt hold credentials just as readily as a
# .md file, and scanning only Markdown left every one of them unguarded.
SCAN_SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf",
    ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
    ".mp3", ".mp4", ".mov", ".wav", ".avi", ".webm",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".so", ".dylib", ".dll", ".exe", ".bin", ".class", ".jar", ".pyc", ".pyo",
    ".db", ".sqlite", ".sqlite3", ".pack", ".idx", ".lock",
}
# Runtime worktrees and dependency/build output are not agent-authored memory.
# Prune them while walking, rather than filtering after rglob has already paid to
# enumerate hundreds of thousands of files.
SCAN_SKIP_DIR_NAMES = {
    "node_modules", "vendor", "third_party", "dist", "build", "out", "coverage",
    "__pycache__", ".venv", "venv", "site-packages", "target", ".gradle",
    ".terraform", ".cache", ".vite", ".next", ".nuxt", ".output", ".turbo",
    ".svelte-kit", ".parcel-cache", ".pytest_cache", ".mypy_cache", ".ruff_cache",
}
SCAN_SKIP_PREFIXES = (".claude/worktrees/",)
MAX_SCAN_BYTES = 2_000_000

# Agent-facing memory and wiring are credential boundaries too. Deliberately
# exclude scripts/ai-memory/: regex source and synthetic tests contain secret
# shapes by design and are reviewed/tested separately.
AGENT_SCAN_ROOT_FILES = ("AGENTS.md", "CLAUDE.md")
AGENT_SCAN_PREFIXES = (".ai/", ".claude/", ".codex/", ".agents/skills/")

HANDOFF_WARN_DAYS = 7
HANDOFF_FAIL_DAYS = 30
TASK_STALE_DAYS = 14

TASK_REQUIRED_FIELDS = ["Task ID", "Status", "Agent", "Objective"]

# ── Work lifecycle (Ali, 2026-10-16; Brain SOP kb/sops/work-lifecycle.md) ─────
# Every task started on/after LIFECYCLE_SINCE carries a "## Lifecycle" table:
#   research → plan → build → QA → fixes → memory → sync, each with a status and evidence.
# Unambiguous breaches BLOCK (Stop hook + pre-commit): a later stage marked done while an earlier one is
# open (a skipped step), a missing table, and a task claiming completion with any stage open, QA not
# "passed", or a done stage with no evidence. Tasks started before the cutover are never re-litigated.
LIFECYCLE_SINCE = 20261016
LIFECYCLE_STAGES = ("research", "plan", "build", "qa", "fixes", "memory", "sync")
LIFECYCLE_LABEL = {"research": "Research", "plan": "Plan", "build": "Build", "qa": "QA", "fixes": "Fixes",
                   "memory": "Memory", "sync": "Sync"}
LIFECYCLE_CLOSED = {"done", "passed", "n/a", "na"}
LIFECYCLE_PLACEHOLDER = re.compile(r"^\s*(|-+|—|–|tbd|todo|\.\.\.|…|n/?a|none|\(.*\))\s*$", re.I)
TASK_ID_DATE_RE = re.compile(r"TASK-(\d{8})-\d{4}")
LIFECYCLE_TABLE_HELP = (
    "## Lifecycle\n| # | Stage | Status | Evidence |\n|---|---|---|---|\n| 1 | Research | todo | |\n"
    "| 2 | Plan | todo | |\n| 3 | Build | todo | |\n| 4 | QA | todo | |\n| 5 | Fixes | todo | |\n"
    "| 6 | Memory | todo | |\n| 7 | Sync | todo | |"
)


def lifecycle_era(name: str, text: str) -> bool:
    """True for tasks started on/after the lifecycle cutover (by the date in the Task ID / file name)."""
    m = TASK_ID_DATE_RE.search(name) or TASK_ID_DATE_RE.search(text)
    return bool(m) and int(m.group(1)) >= LIFECYCLE_SINCE


def parse_lifecycle(text: str) -> dict[str, tuple[str, str]] | None:
    """Stage → (status, evidence) from the '## Lifecycle' table, or None if the section is absent."""
    sec = markdown_section(text, "Lifecycle")
    if sec is None:
        return None
    out: dict[str, tuple[str, str]] = {}
    for raw in sec.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if cells[0].rstrip(".").isdigit():
            cells = cells[1:]
        stage = re.sub(r"[^a-z]", "", cells[0].lower())
        if stage not in LIFECYCLE_STAGES:
            continue
        status = re.sub(r"[`*_✅☑✔🟢❌]", "", cells[1]).strip().lower().split(" ")[0] if cells[1].strip() else ""
        evidence = cells[2] if len(cells) > 2 else ""
        out[stage] = (status, evidence)
    return out


def check_lifecycle(r: "Result", name: str, text: str, completing: bool) -> None:
    """Enforce the order of the work lifecycle and its completion. See LIFECYCLE_SINCE."""
    stages = parse_lifecycle(text)
    if stages is None:
        r.fail(f"task {name} has no '## Lifecycle' section — every task started on/after "
               f"{LIFECYCLE_SINCE} records research → plan → build → QA → fixes → memory → sync "
               f"(Brain SOP kb/sops/work-lifecycle.md). Add:\n{LIFECYCLE_TABLE_HELP}")
        return
    missing = [LIFECYCLE_LABEL[s] for s in LIFECYCLE_STAGES if s not in stages]
    if missing:
        r.fail(f"task {name}: the Lifecycle table is missing stage(s) {', '.join(missing)}")
        return
    closed = lambda s: stages[s][0] in LIFECYCLE_CLOSED  # noqa: E731
    for i, s in enumerate(LIFECYCLE_STAGES):
        status, evidence = stages[s]
        if status in LIFECYCLE_CLOSED and status in ("n/a", "na") and LIFECYCLE_PLACEHOLDER.match(evidence or ""):
            r.fail(f"task {name}: stage {LIFECYCLE_LABEL[s]} is n/a with no reason — write why in Evidence")
        started = status in LIFECYCLE_CLOSED or status in ("doing", "failed", "passed")
        if not started:
            continue
        for e in LIFECYCLE_STAGES[:i]:
            if closed(e):
                continue
            if s == "fixes" and e == "qa" and stages["qa"][0] == "failed":
                continue  # the fix loop: QA failed → fixes → QA again
            if s == "qa" and e == "fixes":
                continue
            r.fail(f"task {name}: stage {LIFECYCLE_LABEL[s]} is '{status}' while {LIFECYCLE_LABEL[e]} is "
                   f"'{stages[e][0] or 'empty'}' — stages cannot be skipped (research → plan → build → QA → "
                   f"fixes → memory → sync)")
            break
    if stages["qa"][0] in ("done",):
        r.fail(f"task {name}: QA must be recorded as 'passed' or 'failed', not 'done' — say what the QA concluded")
    if not completing:
        return
    open_ = [LIFECYCLE_LABEL[s] for s in LIFECYCLE_STAGES if not closed(s)]
    if open_:
        r.fail(f"task {name} claims completion but lifecycle stage(s) {', '.join(open_)} are not finished — "
               f"a task is done only when research, plan, build, QA (passed), fixes, memory and sync are all closed")
        return
    if stages["qa"][0] not in ("passed", "n/a", "na"):
        r.fail(f"task {name} claims completion but QA is '{stages['qa'][0]}' — QA must have passed")
    empty = [LIFECYCLE_LABEL[s] for s in LIFECYCLE_STAGES
             if stages[s][0] in ("done", "passed") and LIFECYCLE_PLACEHOLDER.match(stages[s][1] or "")]
    if empty:
        r.fail(f"task {name} claims completion but stage(s) {', '.join(empty)} have no evidence — link or "
               f"summarise what was actually done (files, commands, results, reviewer)")
CURRENT_NO_ACTIVE_RE = re.compile(
    r"(?im)^\s*(?:>\s*)?(?:[-*]\s*)?(?:\*\*)?Status"
    r"(?:(?:\*\*)\s*:|:\s*(?:\*\*)?)\s*(?:\*\*)?No active task\b"
)

INLINE_MARKDOWN_LINK_RE = re.compile(
    r"(?<!!)\[[^\]\n]+\]\((?P<target><[^>\n]+>|[^)\n]+)\)"
)
FENCED_CODE_RE = re.compile(r"(?ms)^\s*```.*?^\s*```\s*$")

# ── Critical paths → the memory document that should move with them ───────────
#
# Used ONLY to raise an ADVISORY (see Result.advise). These are the areas where
# an undocumented change is most expensive to rediscover: schema, third-party
# ingress/egress, and authn/authz. The patterns are written to be inert in a
# repository that does not have these directories, because this engine is shared
# across every repo.
CRITICAL_PATHS: list[tuple[str, tuple[str, ...], str]] = [
    (r"^migrations?/"
     r"|(^|/)(?:db|database|prisma|supabase|drizzle|knex|sequelize|typeorm|"
     r"server|api|backend)/migrations?/"
     r"|(^|/)alembic/versions/",
     (".ai/history/MIGRATION_HISTORY.md", ".ai/PROJECT_STATE.md", ".ai/architecture/"),
     "database migration"),
    (r"(^|/)(db/)?schema\.(ts|sql|prisma)$",
     (".ai/architecture/", ".ai/PROJECT_STATE.md", ".ai/history/MIGRATION_HISTORY.md"),
     "database schema"),
    (r"(^|/)routes/webhooks/",
     (".ai/integrations/",),
     "webhook ingress"),
    (r"(^|/)services/[A-Za-z0-9]+Client(Factory)?\.(ts|js|py)$",
     (".ai/integrations/",),
     "third-party API client"),
    (r"(^|/)providers/(channels|crm)/",
     (".ai/integrations/", ".ai/architecture/"),
     "channel/CRM provider"),
    (r"(^|/)middleware/(auth|permissions|webhook-verify)\.(ts|js|py)$",
     (".ai/architecture/SECURITY_MODEL.md", ".ai/decisions/", ".ai/architecture/"),
     "authentication / authorization"),
]

# Any staged file under these counts as "documentation was reviewed" for the
# advisory above. CLAUDE.md / AGENTS.md are included deliberately: in repos that
# declare one of them the single source of truth, updating it IS the documentation
# step, and refusing to accept it would make the rule wrong on its own terms.
DOC_EVIDENCE_PREFIXES = (".ai/", "docs/")
DOC_EVIDENCE_FILES = ("CLAUDE.md", "AGENTS.md", "README.md")

# Below this many changed lines across critical files, a change is assumed to be
# a typo/rename/log tweak and the advisory stays silent.
CRITICAL_DIFF_LINES = 20

# Headings that can carry the verification record of a completed task.
VERIFICATION_HEADINGS = ("Tests executed", "Final verification")

# A section containing only these is empty in substance. "Not run" is NOT here —
# see check 6d: an explicit "Not run" is an honest, auditable answer and the
# system's own template says so. Failing it would teach agents to invent tests.
PLACEHOLDER_TOKENS = {
    "", "-", "—", "–", "tbd", "todo", "t.b.d", "n/a", "na", "none", "nil",
    "...", "…", "?", "x", "pending", "todo:", "xxx",
}


class Result:
    def __init__(self) -> None:
        self.violations: list[str] = []
        self.warnings: list[str] = []
        self.advisories: list[str] = []
        self.info: list[str] = []

    def fail(self, msg: str) -> None:
        """Blocks ALWAYS. Only for findings with no honest benign reading."""
        self.violations.append(msg)

    def warn(self, msg: str) -> None:
        """Informs. Blocks only under --ci — never a local commit."""
        self.warnings.append(msg)

    def advise(self, msg: str) -> None:
        """Informs. Blocks only under --ci — never a local commit."""
        self.advisories.append(msg)

    def note(self, msg: str) -> None:
        self.info.append(msg)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hook_commands(value: object, event: str) -> list[str]:
    """Return executable command+args strings for one hook event."""
    if not isinstance(value, dict):
        return []
    hooks = value.get("hooks")
    groups = hooks.get(event) if isinstance(hooks, dict) else None
    if not isinstance(groups, list):
        return []
    commands: list[str] = []
    for group in groups:
        handlers = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(handlers, list):
            continue
        for handler in handlers:
            if not isinstance(handler, dict) or handler.get("type") != "command":
                continue
            command = handler.get("command")
            args = handler.get("args")
            parts = [command] if isinstance(command, str) else []
            if isinstance(args, list):
                parts.extend(arg for arg in args if isinstance(arg, str))
            if parts:
                commands.append("\n".join(parts))
    return commands


def validate_json_wiring(root: Path, rel: str, required_events: dict[str, str], r: Result) -> None:
    path = root / rel
    if not path.is_file():
        return
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        r.fail(f"{rel} is not valid JSON: {exc}")
        return
    for event, script in required_events.items():
        commands = hook_commands(value, event)
        if not commands or not any(script in command for command in commands):
            r.fail(
                f"{rel} does not wire {script} as an executable {event} command — "
                "lifecycle memory enforcement is inert"
            )


def validate_skill_frontmatter(root: Path, rel: str, r: Result) -> None:
    path = root / rel
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.match(r"\A---\s*\n(?P<body>.*?)\n---\s*(?:\n|\Z)", text, re.DOTALL)
    if not match:
        r.fail(f"{rel} has no valid YAML frontmatter — Codex will not discover the skill")
        return
    body = match.group("body")
    if not re.search(r"(?m)^name:\s*\S+", body):
        r.fail(f"{rel} frontmatter is missing a non-empty name")
    if not re.search(r"(?m)^description:\s*\S+", body):
        r.fail(f"{rel} frontmatter is missing a non-empty description")


def validate_installed_wiring(root: Path, r: Result) -> None:
    """Validate files that make an installed memory tree executable by both agents."""
    validate_json_wiring(
        root,
        ".claude/settings.json",
        {"SessionStart": "hook-session-start.py", "Stop": "hook-stop.py"},
        r,
    )
    validate_json_wiring(
        root,
        ".codex/hooks.json",
        {"SessionStart": "hook-session-start.py", "Stop": "hook-stop.py"},
        r,
    )

    codex_config = root / ".codex/config.toml"
    if codex_config.is_file():
        text = codex_config.read_text(encoding="utf-8", errors="replace")
        features = re.search(
            r"(?ms)^\s*\[features\]\s*$\n(?P<body>.*?)(?=^\s*\[|\Z)", text
        )
        if not features or not re.search(
            r"(?m)^\s*hooks\s*=\s*true\s*(?:#.*)?$", features.group("body")
        ):
            r.fail(".codex/config.toml does not enable the documented [features] hooks = true")

    for rel in INSTALL_REQUIRED:
        if rel.startswith(".agents/skills/"):
            validate_skill_frontmatter(root, rel, r)

    manifest_path = root / "scripts/ai-memory/engine-manifest.json"
    if not manifest_path.is_file():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        r.fail(f"scripts/ai-memory/engine-manifest.json is invalid: {exc}")
        return
    files = manifest.get("files") if isinstance(manifest, dict) else None
    version = manifest.get("engine_version") if isinstance(manifest, dict) else None
    if not isinstance(version, str) or not version.strip():
        r.fail("scripts/ai-memory/engine-manifest.json has no engine_version")
    elif version != ENGINE_VERSION:
        r.fail(
            f"vendored engine version is {version!r}; validator requires {ENGINE_VERSION!r} — "
            "rerun the canonical bootstrap"
        )
    if not isinstance(files, dict):
        r.fail("scripts/ai-memory/engine-manifest.json has no files map")
        return
    expected_names = set(ENGINE_FILES)
    manifest_names = set(files)
    if manifest_names != expected_names:
        missing = sorted(expected_names - manifest_names)
        extra = sorted(manifest_names - expected_names)
        r.fail(
            "engine manifest file set is wrong"
            + (f"; missing: {', '.join(missing)}" if missing else "")
            + (f"; unexpected: {', '.join(extra)}" if extra else "")
        )
    for name in sorted(expected_names & manifest_names):
        expected = files.get(name)
        path = root / "scripts/ai-memory" / name
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            r.fail(f"engine manifest has an invalid SHA-256 for {name}")
        elif path.is_file():
            actual = sha256_file(path)
            if actual != expected:
                r.fail(
                    f"vendored engine drift: scripts/ai-memory/{name} differs from "
                    "engine-manifest.json — rerun canonical bootstrap or merge a local change manually"
                )


def markdown_section(text: str, heading: str) -> str | None:
    """Body of a '## <heading>' section, up to the next heading of any level."""
    m = re.search(rf"(?im)^\#{{1,6}}\s*{re.escape(heading)}\s*:?\s*$", text)
    if not m:
        return None
    rest = text[m.end():]
    nxt = re.search(r"(?m)^\#{1,6}\s+\S", rest)
    return rest[:nxt.start()] if nxt else rest


def memory_markdown_files(root: Path) -> list[Path]:
    """Return agent-owned Markdown whose relative links affect navigation."""
    paths: set[Path] = set()
    for rel in ("AGENTS.md", "CLAUDE.md"):
        path = root / rel
        if path.is_file():
            paths.add(path)
    for rel in (".ai", ".claude/rules", ".agents/skills"):
        base = root / rel
        if base.is_dir():
            paths.update(path for path in base.rglob("*.md") if path.is_file())
    return sorted(paths)


def broken_relative_markdown_links(root: Path) -> list[tuple[str, str]]:
    """Find file links that resolve nowhere, ignoring URLs, anchors and web routes.

    This deliberately checks file existence, not heading anchors.  Anchor syntax
    differs across renderers and an anchor-only gate would produce false failures.
    """
    findings: list[tuple[str, str]] = []
    for path in memory_markdown_files(root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        text = FENCED_CODE_RE.sub("", text)
        for match in INLINE_MARKDOWN_LINK_RE.finditer(text):
            raw = match.group("target").strip()
            if raw.startswith("<") and ">" in raw:
                target = raw[1:raw.index(">")]
            else:
                target = raw.split(maxsplit=1)[0]
            target = unquote(target.replace(r"\ ", " ")).strip()
            if (
                not target
                or target.startswith(("#", "/"))
                or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target)
                or any(marker in target for marker in ("{", "}", "*"))
            ):
                continue
            target = target.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            candidate = path.parent / target
            if not candidate.exists():
                findings.append((path.relative_to(root).as_posix(), target))
    return findings


def has_substance(section: str) -> bool:
    """True when a section says something a reviewer could act on.

    Deliberately generous. The cost of a false 'empty' is an agent fabricating a
    test result to get past the gate; the cost of a false 'substantive' is one
    weak task file. The first is far worse.
    """
    for raw in section.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Unedited parenthetical guidance carried down from the template.
        if line.startswith("(") and line.endswith(")"):
            continue
        # Markdown table separator, horizontal rule, or an all-punctuation row.
        if re.fullmatch(r"[|\s:\-—–_*>+]+", line):
            continue
        stripped = line.lstrip("*-+>|` ").rstrip("|` ").strip().strip("*_`").strip()
        if stripped.lower().rstrip(".:") in PLACEHOLDER_TOKENS:
            continue
        if stripped:
            return True
    return False


def is_agent_scan_path(rel: str) -> bool:
    return rel in AGENT_SCAN_ROOT_FILES or rel.startswith(AGENT_SCAN_PREFIXES)


def is_scan_excluded(rel: str) -> bool:
    """Return true for runtime/generated paths that are not agent-owned sources."""
    normalized = rel.strip("/")
    if normalized == ".claude/worktrees" or normalized.startswith(SCAN_SKIP_PREFIXES):
        return True
    return any(is_skip_dir_part(part) for part in Path(normalized).parts)


def is_skip_dir_part(part: str) -> bool:
    """A directory name that is never agent-authored memory.

    ``*.nosync`` is the iCloud Drive opt-out suffix: on a Mac whose checkout lives in the
    synced tree, ``node_modules`` is a symlink to ``node_modules.nosync`` and the git dir is
    ``<repo>.git.nosync`` (MimiDesk ADR-0121). A walker that only knows the literal name
    ``node_modules`` follows the real directory and reports every Prisma/Node env flag it
    finds there as an undocumented feature flag — which blocked a docs-only commit on
    2026-09-11. The suffix rule catches the whole family; the literal names stay for
    everything else.
    """
    return part in SCAN_SKIP_DIR_NAMES or part.endswith(".nosync")


def git_ignored(root: Path, candidates: list[Path]) -> set[Path]:
    """Which of these paths git is configured to ignore.

    ═══ 🔴 A FILE GIT IGNORES CANNOT BE COMMITTED, SO IT CANNOT LEAK THROUGH THE REPOSITORY ═══

    `iter_scan_targets` already makes this argument for --staged mode. It was never extended to the
    worktree walk, and on 2026-08-27 that gap stopped every agent Stop hook in a repository: six
    findings in `.agents/skills/clerk-custom-ui/`, a **vendored third-party skill matched by
    `.gitignore`**, whose documentation shows example sign-in code. Nothing was wrong, nothing the
    agent could change would fix it, and `--staged` passed the whole time — so commits worked and only
    session-end failed, which is a confusing place to learn about it.

    ⚠️ IGNORED, NOT UNTRACKED. A new `.ai/` file that nobody has added yet is untracked and *will* be
    committed, so it must still be scanned. `git check-ignore` answers the narrower question, which is
    the one that matters.

    ⚠️ IT FAILS OPEN — no git, a non-repository, or a failed call means an empty set and everything is
    scanned, exactly as before. A missing tool must never be able to silence a secret scan.

    One batched call. Per-path invocation on a large `.ai/` tree costs seconds.
    """
    if not candidates:
        return set()
    try:
        payload = "\0".join(str(p) for p in candidates).encode() + b"\0"
        result = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "--stdin", "-z"],
            input=payload, capture_output=True, timeout=30,
        )
    except Exception:
        return set()
    # 0 = some ignored, 1 = none ignored, 128 = not a repository. Only 0 carries output.
    if result.returncode not in (0, 1):
        return set()
    out = set()
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        name = raw.decode("utf-8", errors="ignore")
        out.add(Path(name) if Path(name).is_absolute() else (root / name))
    return out


def iter_worktree(ai: Path, root: Path):
    """Every plausibly-textual agent-owned memory/wiring file."""
    candidates: set[Path] = {root / rel for rel in AGENT_SCAN_ROOT_FILES}
    for rel in (".ai", ".claude", ".codex", ".agents/skills"):
        base = root / rel
        if base.is_dir():
            for current, directories, filenames in os.walk(base):
                current_path = Path(current)
                directories[:] = sorted(
                    name
                    for name in directories
                    if not is_scan_excluded((current_path / name).relative_to(root).as_posix())
                )
                candidates.update(current_path / name for name in filenames)
    ordered = sorted(candidates)
    ignored = git_ignored(root, [p for p in ordered if p.is_file()])
    for path in ordered:
        if not path.is_file() or path.suffix.lower() in SCAN_SKIP_SUFFIXES:
            continue
        if path in ignored:      # see git_ignored: it cannot be committed, so it cannot leak
            continue
        try:
            if path.stat().st_size > MAX_SCAN_BYTES:
                continue
            raw = path.read_bytes()
        except Exception:
            continue
        if b"\0" in raw[:8192]:          # NUL byte ⇒ binary, whatever the extension
            continue
        yield path.relative_to(root).as_posix(), raw.decode("utf-8", errors="ignore")


def iter_scan_targets(root: Path, ai: Path, staged: list[str] | None):
    """What the secret scan should read.

    🔴 In --staged mode this reads the INDEX, not the worktree.

    The scan used to rglob the working tree unconditionally. A pre-commit hook
    answers exactly one question — "may this commit land?" — so walking the
    worktree meant a single UNTRACKED scratch file under .ai/ (or even a
    .gitignored one, which can never be committed at all) permanently blocked
    EVERY commit in the repository, including commits that touched nothing near
    it. Nothing the developer staged was wrong, and nothing they could stage
    would fix it — the only exit was --no-verify.
    """
    if staged is None:
        yield from iter_worktree(ai, root)
        return
    for rel in staged:
        if not is_agent_scan_path(rel):
            continue
        if is_scan_excluded(rel):
            continue
        if Path(rel).suffix.lower() in SCAN_SKIP_SUFFIXES:
            continue
        text = staged_content(root, rel)
        if not text or "\0" in text[:8192]:
            continue
        yield rel, text


def secret_findings(text: str) -> list[tuple[int, str, str]]:
    """(line_no, label, context) for every credential-shaped value that is not a placeholder.

    `context` is the matched line plus the two lines above it. A format
    declaration and its example are routinely on different lines —
        The bot token format is `<bot_id>:<35 chars>`, for example
        `8123456789:AAH…`
    — so a line-scoped test for the declaration would have reported the second
    line as an unqualified credential and blocked the file this directory exists
    to hold. The window is only ever consulted for .ai/integrations/ and
    .ai/operations/ (see the caller); everywhere else the finding is a violation
    regardless of what the neighbouring lines say.
    """
    out: list[tuple[int, str, str]] = []
    lines = text.splitlines()
    for line_no, line in enumerate(lines, 1):
        hit: str | None = None
        for pat, label in SECRET_PATTERNS:
            m = re.search(pat, line)
            if m and not is_placeholder_value(m.group(0)):
                hit = label
                break
        if hit is None:
            for rx, label in HIGH_ENTROPY_PATTERNS:
                for m in rx.finditer(line):
                    tok = m.group(0)
                    if is_placeholder_value(tok):
                        continue
                    if label.startswith("long base64") and not _looks_random(tok):
                        continue
                    hit = label
                    break
                if hit:
                    break
        if hit:
            context = "\n".join(lines[max(0, line_no - 3):line_no])
            out.append((line_no, hit, context))
    return out


def staged_paths(root: Path) -> list[str]:
    """Staged paths, NUL-separated so a path containing a space stays one path."""
    try:
        out = subprocess.run(["git", "diff", "--cached", "--name-only", "-z"], cwd=root,
                             capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return []
    return [p for p in out.split("\0") if p]


def staged_content(root: Path, rel: str) -> str:
    """Content as it will be COMMITTED, not as it sits in the worktree."""
    try:
        out = subprocess.run(["git", "show", f":{rel}"], cwd=root,
                             capture_output=True, text=True, timeout=20)
        if out.returncode == 0:
            return out.stdout
    except Exception:
        pass
    return ""


def repo_root(start: Path) -> Path:
    """The project root for `start`.
    A folder that the enclosing Git repository IGNORES (e.g. client folders inside the workspace index repository) is its
    own project: never climb into the enclosing repository's root (2026.10.16.02 — before this, installing memory into
    a non-Git client folder silently targeted the workspace root instead)."""
    top = None
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                             capture_output=True, text=True, timeout=15).stdout.strip()
        top = Path(out).resolve() if out else None
    except Exception:
        top = None
    if top is not None and top != start:
        try:
            rel = start.relative_to(top).as_posix().rstrip("/") + "/"
            ignored = subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=top, timeout=15).returncode == 0
        except Exception:
            ignored = False
        if not ignored:
            return top
        # Ignored by the enclosing repository: the nearest installed memory BELOW that repository's root, else start.
        for candidate in (start, *start.parents):
            if candidate == top:
                break
            if (candidate / ".ai").is_dir():
                return candidate
        return start
    if top is not None:
        return top
    # Document/client workspaces may intentionally have no Git repository.
    # Resolve the nearest installed memory root so a nested invocation cannot
    # validate or bootstrap the wrong directory.
    for candidate in (start, *start.parents):
        if (candidate / ".ai").is_dir():
            return candidate
    return start


def has_structured_task_field(text: str, field: str) -> bool:
    """Require a real Markdown field or section, not an incidental prose word."""
    escaped = re.escape(field)
    table = re.search(
        rf"(?im)^\s*\|\s*(?:\*\*)?{escaped}(?:\*\*)?\s*\|\s*([^|\n]+?)\s*\|",
        text,
    )
    if table and table.group(1).strip().lower() != "value" and has_substance(table.group(1)):
        return True
    definition = re.search(
        rf"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?{escaped}(?:\*\*)?\s*:\s*(\S.*)$",
        text,
    )
    if definition and has_substance(definition.group(1)):
        return True
    section = markdown_section(text, field)
    return section is not None and has_substance(section)


def in_merge_like_state(root: Path) -> str | None:
    """The name of an in-progress merge/squash/rebase/cherry-pick, if any.

    🔴 A squash-merge is committed by someone who did not author the change. The
    coupling rules then ask that person to record state they never wrote — a
    migration that arrived from a feature branch, a flag somebody else introduced
    — and there is nothing they can honestly do at merge time except bypass the
    hook. Those rules therefore stand down here; they already applied (or should
    have) on the commits that actually made the change.
    """
    try:
        git_dir = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=root,
                                 capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return None
    if not git_dir:
        return None
    g = Path(git_dir) if Path(git_dir).is_absolute() else (root / git_dir)
    for marker, label in (("MERGE_HEAD", "merge"), ("SQUASH_MSG", "squash-merge"),
                          ("MERGE_MSG", "merge"), ("CHERRY_PICK_HEAD", "cherry-pick"),
                          ("REVERT_HEAD", "revert"), ("rebase-merge", "rebase"),
                          ("rebase-apply", "rebase")):
        if (g / marker).exists():
            return label
    return None


def file_age_days(path: Path) -> float | None:
    """Age from the trailing '_Last updated: YYYY-MM-DD_' marker, else mtime."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
        # NEWEST marker, not the last one in file order: a handoff updated today
        # that quotes an older date further down ("superseded 2026-01-04") was
        # judged by that quotation and reported as stale.
        marks = re.findall(r"_?Last updated:\s*(\d{4}-\d{2}-\d{2})", text)
        dates = []
        for s in marks:
            try:
                dates.append(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc))
            except ValueError:
                continue
        if dates:
            return (datetime.now(timezone.utc) - max(dates)).total_seconds() / 86400
        mt = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        return (datetime.now(timezone.utc) - mt).total_seconds() / 86400
    except Exception:
        return None


# ── What counts as "code changed" ─────────────────────────────────────────────
#
# 🔴 Treating everything that is not .md/.txt as code made this rule fire on work
# that has no design to record: a lockfile bump, a .gitignore tweak, a generated
# bundle, a vendored dependency — and, most absurdly, the system's OWN documented
# install step, `cp ~/.claude/ai-memory/*.py scripts/ai-memory/`, which stages
# five .py files and was then told to go write a task file first.
LOCKFILE_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json",
    "poetry.lock", "Pipfile.lock", "uv.lock", "Cargo.lock", "Gemfile.lock",
    "composer.lock", "go.sum", "go.work.sum", "bun.lockb", "flake.lock",
    "mix.lock", "pubspec.lock", "packages.lock.json", "gradle.lockfile",
}
GENERATED_DIR_SEGMENTS = {
    "node_modules", "vendor", "third_party", "dist", "build", "out", ".next",
    ".nuxt", ".output", "coverage", "__pycache__", ".venv", "venv", "target",
    "generated", "__generated__", ".terraform", "site-packages", ".mypy_cache",
    ".pytest_cache", ".turbo", ".svelte-kit",
}
GENERATED_SUFFIXES = (".min.js", ".min.css", ".map", ".snap", ".generated.ts",
                      ".generated.js", ".pb.go", "_pb2.py", ".lock")
# The memory engine's own vendored copies. Installing or repairing the system is
# not a feature that needs a task file to describe it.
SELF_PATH_PREFIXES = ("scripts/ai-memory/", ".claude/hooks/", "validators/")


def is_code_path(p: str) -> bool:
    """Real code movement: outside the documentation trees, not prose, not machinery."""
    if not p or p.startswith((".ai/", "docs/")):
        return False
    if p.endswith((".md", ".txt", ".rst", ".adoc")):
        return False
    if p.startswith(SELF_PATH_PREFIXES):
        return False
    parts = p.split("/")
    name = parts[-1]
    if name in LOCKFILE_NAMES:
        return False
    # Dotfiles and dot-directories are configuration or tooling, not the feature
    # under work: .gitignore, .env.example, .github/, .vscode/.
    if any(seg.startswith(".") for seg in parts):
        return False
    if any(seg in GENERATED_DIR_SEGMENTS or seg.endswith('.nosync') for seg in parts[:-1]):
        return False
    if name.endswith(GENERATED_SUFFIXES):
        return False
    return True


def changed_paths(root: Path) -> list[str]:
    """All staged, unstaged, and untracked paths in the current worktree.

    Separate NUL-delimited Git plumbing commands avoid the quoting and rename
    ambiguities of parsing ``git status --porcelain`` by slicing fixed columns.
    The union is also what lifecycle validation needs: an uncommitted move from
    ``tasks/active`` to ``tasks/completed`` must count before it is staged.
    """
    commands = (
        ("git", "diff", "--name-only", "-z", "--"),
        ("git", "diff", "--cached", "--name-only", "-z", "--"),
        ("git", "ls-files", "--others", "--exclude-standard", "-z"),
    )
    paths: set[str] = set()
    try:
        for command in commands:
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=20)
            if result.returncode != 0:
                return []
            paths.update(path for path in result.stdout.split("\0") if path)
    except Exception:
        return []
    return sorted(paths)


def changed_code_files(root: Path, staged: list[str] | None = None) -> list[str]:
    """Changed code files.

    🔴 With `staged` supplied (pre-commit), this judges THE COMMIT. It used to
    read `git status --porcelain` unconditionally, which reports untracked and
    unstaged files too — so an unrelated scratch file sitting in the worktree
    failed an honest documentation-only commit that touched no code at all.
    """
    if staged is not None:
        return [p for p in staged if is_code_path(p)]
    return [p for p in changed_paths(root) if is_code_path(p)]


def added_paths(root: Path) -> set[str]:
    """Paths ADDED (or renamed into place) by this commit, not merely edited."""
    try:
        out = subprocess.run(["git", "diff", "--cached", "--name-status", "-z"], cwd=root,
                             capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return set()
    fields = [f for f in out.split("\0") if f]
    added: set[str] = set()
    i = 0
    while i < len(fields):
        status = fields[i]
        if status.startswith("R") or status.startswith("C"):
            # rename/copy: <status>\0<src>\0<dst>  — the destination is what lands
            if i + 2 < len(fields):
                added.add(fields[i + 2])
            i += 3
            continue
        if i + 1 < len(fields):
            if status.startswith("A"):
                added.add(fields[i + 1])
            i += 2
            continue
        break
    return added


def added_lines_for(root: Path, rel: str) -> int:
    """Added lines for one staged path, ignoring pure-whitespace edits.

    🔴 Checking only that .ai/PROJECT_STATE.md APPEARS in the staged list let a
    trailing-newline edit discharge the migration-coupling rule: `git add` on a
    file untouched in substance satisfied a rule whose entire purpose is that
    somebody wrote down what the migration does.

    -w alone is NOT enough and that is easy to get wrong: it ignores whitespace
    WITHIN a line, but an appended line containing only spaces is still an added
    line, so `printf '   \\n' >> PROJECT_STATE.md` sailed through. Measured
    directly: plain → "1 0", -w → "1 0", -w --ignore-blank-lines → no output.
    Both flags together make whitespace count as nothing, which is what it is.
    """
    try:
        out = subprocess.run(["git", "diff", "--cached", "--numstat",
                              "-w", "--ignore-blank-lines", "--", rel],
                             cwd=root, capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return 0
    total = 0
    for row in out.splitlines():
        parts = row.split("\t")
        if len(parts) >= 3 and parts[0].isdigit():
            total += int(parts[0])
    return total


# ── Feature-flag detection ────────────────────────────────────────────────────
#
# 🔴 ENABLE_* and *_ENFORCE recognised barely any of the flags this platform
# actually runs. From the live registry: RATE_LIMIT_PROACTIVE_HOLD,
# CIRCUIT_BREAKER_ENABLED, HTTP_SAVE_SUCCESS_ONLY, HTTP_RETRY_ENABLED,
# STRICT_ACCOUNT_LINKING, RETENTION_DRY_RUN, SUNSHINE_REQUIRE_SECRET,
# ENFORCE_AI_INTENT_OPT_IN, FLOW_REENGAGE_ON_ENDED_SESSION and
# RESOLVE_SESSION_ON_BOT_SOLVE — every one of them missed. A rule that does not
# recognise the things it was written for is decoration.
#
# The token is now any SCREAMING_SNAKE identifier carrying a flag-ish word.
#
# TRADE, stated plainly: a non-flag environment variable whose name happens to
# contain one of these words (USE_TLS, ALLOW_ORIGIN) will be asked for a registry
# row. That is a one-line documentation cost on a variable arguably worth
# documenting, and it is the price of not missing ten real flags. A blanket
# SCREAMING_SNAKE match was rejected: it would demand a row for DATABASE_URL and
# NODE_ENV, and that noise is what kills validators.
FLAG_WORDS = {
    "ENABLE", "ENABLED", "DISABLE", "DISABLED", "ENFORCE", "ENFORCED",
    "FEATURE", "FLAG", "FLAGS", "ALLOW", "REQUIRE", "REQUIRED", "STRICT",
    "ONLY", "TOGGLE", "ROLLOUT", "CANARY", "EXPERIMENT", "BETA", "DARK",
    "ON", "OFF", "USE", "SKIP", "DRY",
}
FLAG_TOKEN = r"(?:[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)"


# The second signal, and the one that needs no vocabulary at all: a BOOLEAN
# default or comparison at the introduction site.
#
# 🔴 Some real flag names carry no lexical marker whatsoever —
# RATE_LIMIT_PROACTIVE_HOLD is a live production flag and not one of its four
# words says "flag". Widening FLAG_WORDS until it caught that name would have
# meant adding "LIMIT" and "HOLD", which then demand a registry row for
# MAX_UPLOAD_LIMIT. Shape is the better evidence than spelling: an environment
# variable read with a boolean literal beside it IS a toggle, whatever it is
# called, and one read with '5000000' or 'production' beside it is not.
BOOLEAN_LITERAL = re.compile(r"(?<![A-Za-z0-9_])(?:'|\"|`)?(?:true|false)(?:'|\"|`)?(?![A-Za-z0-9_])",
                             re.IGNORECASE)


def _is_flag_name(name: str) -> bool:
    segs = name.split("_")
    if len(segs) < 2 or len(name) < 6:
        return False
    return any(s in FLAG_WORDS for s in segs)


# A flag is INTRODUCED where it is defined or read from the environment. Merely
# naming one — in a comment, a log string, a test description — is not.
FLAG_INTRO_PATTERNS = [
    re.compile(rf"(?:optional|required|getenv|get_env|env)\s*\(\s*['\"]({FLAG_TOKEN})['\"]"),
    re.compile(rf"process\.env\.({FLAG_TOKEN})\b"),
    re.compile(rf"process\.env\[\s*['\"]({FLAG_TOKEN})['\"]\s*\]"),
    re.compile(rf"os\.environ(?:\.get)?\s*[\[(]\s*['\"]({FLAG_TOKEN})['\"]"),
    re.compile(rf"^\s*(?:export\s+)?({FLAG_TOKEN})\s*[=:]"),
]
COMMENT_PREFIXES = ("//", "#", "*", "/*", "<!--", "--")
PROSE_SUFFIXES = (".md", ".mdx", ".txt", ".rst", ".adoc")


def introduced_flags(diff: str) -> set[str]:
    """Feature flags genuinely INTRODUCED by a staged diff.

    🔴 Two separate false positives lived here.

    First, the rule matched the flag NAME anywhere on an added line, so a test
    file whose only reference was a comment demanded a registry row for a flag the
    commit did not introduce. Requiring a definition or an environment read fixed
    that.

    Second — live until now — the definition pattern `^(export )?FLAG[=:]` matches
    ordinary MARKDOWN. A documentation line reading
        ENABLE_SOMETHING: true
    inside a fenced block, or a row in the flag registry itself, looked exactly
    like a shell export. A docs-only commit could therefore be told it had
    introduced a flag it was merely describing — and the fix it was told to make
    was the thing it had just done. The diff is now split per file and prose files
    are not searched for flag definitions at all.

    Third — found by running the system's OWN install commit through the hook. The
    bare-assignment pattern `^(export )?FLAG[=:]` also matches an ordinary ALL_CAPS
    module constant in any real language. Staging this very file made the validator
    demand registry rows for its own internals (FLAG_TOKEN, SCAN_SKIP_SUFFIXES,
    TASK_REQUIRED_FIELDS...), which BLOCKS the documented installation commit:
    bootstrap -> populate -> validate -> COMMIT THE SYSTEM -> install hook. That
    commit necessarily stages scripts/ai-memory/*.py.

    Two guards. The memory engine's own source is tooling, not application config,
    so it is never scanned for flag introductions. And a bare assignment only counts
    in a file where it genuinely means an environment variable — a .env, a shell
    script, a compose/Dockerfile. In Python or TypeScript, `NAME = value` at module
    scope is a constant; a feature flag there is introduced by READING THE
    ENVIRONMENT, which the other four patterns already catch.
    """
    found: set[str] = set()
    skip_file = False
    env_file = False
    # Files where a bare `NAME=value` really is an environment variable.
    ENVISH = (".env", ".env.example", ".env.sample", ".sh", ".bash", ".zsh")
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            current = raw[4:].strip()
            if current.startswith(("b/", "a/")):
                current = current[2:]
            base = current.rsplit("/", 1)[-1]
            skip_file = (current == "/dev/null"
                         or current.endswith(PROSE_SUFFIXES)
                         or current.startswith((".ai/", "docs/"))
                         # the engine itself — never app configuration
                         or "scripts/ai-memory/" in current
                         or "/.claude/ai-memory/" in current)
            env_file = (base.startswith(".env")
                        or current.endswith(ENVISH)
                        or base.startswith("docker-compose")
                        or base == "Dockerfile")
            continue
        if skip_file or not raw.startswith("+") or raw.startswith("+++"):
            continue
        line = raw[1:]
        if line.lstrip().startswith(COMMENT_PREFIXES):
            continue
        boolean_site = BOOLEAN_LITERAL.search(line) is not None
        for idx, pat in enumerate(FLAG_INTRO_PATTERNS):
            # idx 4 is the bare `NAME=value` form — only meaningful in an env-ish
            # file, or where the assigned value is a boolean literal.
            if idx == 4 and not (env_file or boolean_site):
                continue
            for m in pat.finditer(line):
                name = m.group(1)
                if _is_flag_name(name) or boolean_site:
                    found.add(name)
    return found


def has_registry_row(registry: str, flag: str) -> bool:
    """True only for an actual REGISTRY ROW, not any mention of the name.

    🔴 The old check was `flag not in registry_text` — a raw substring search. Any
    occurrence anywhere satisfied it, INCLUDING a sentence asserting the exact
    opposite of a registry row:
        "ENABLE_FOO was removed in June and no longer exists."
    That line made the validator certify the flag as documented. A registry row is
    a structured statement — a table row, a heading, or a definition line — and
    that is what is now required.
    """
    esc = re.escape(flag)
    for raw in registry.splitlines():
        if flag not in raw:
            continue
        s = raw.strip()
        if s.startswith("|") and s.count("|") >= 3:
            return True                                    # markdown table row
        if re.match(rf"^#{{1,6}}\s+[`*_]*{esc}[`*_]*\b", s):
            return True                                    # heading
        if re.match(rf"^(?:[-*+]\s+|\d+\.\s+)?[`*_]*{esc}[`*_]*\s*[:=—–-]", s):
            return True                                    # bullet / definition line
    return False


# ── Database migrations ───────────────────────────────────────────────────────
#
# 🔴 Matching any `/migrations/` outside docs/ caught directories that have
# nothing to do with database schema: `web/src/state/migrations/`, a Redux-persist
# migration, a stored-UI-shape migration. Those commits were told to move
# PROJECT_STATE.md to record a schema change they had not made. The location is
# now a whitelist of real DB-migration layouts. A whitelist misses an exotic
# layout, and a miss is silence — the correct direction to be wrong in.
DB_MIGRATION_RE = re.compile(
    r"^migrations?/"
    r"|(^|/)(?:db|database|prisma|supabase|drizzle|knex|sequelize|typeorm|"
    r"server|api|backend)/migrations?/"
    r"|(^|/)alembic/versions/"
)
FRONTEND_SEGMENTS = {"web", "webapp", "frontend", "front-end", "client", "ui",
                     "mobile", "ios", "android", "desktop"}


def is_migration_path(p: str) -> bool:
    """A real schema migration — not documentation, not a front-end state migration."""
    if p.startswith(("docs/", ".ai/")) or p.endswith((".md", ".txt")):
        return False
    if any(seg in FRONTEND_SEGMENTS for seg in p.split("/")[:-1]):
        return False
    return DB_MIGRATION_RE.search(p) is not None


# ── Completed-task status vocabulary ──────────────────────────────────────────
#
# 🔴 The old regex accepted only (completed|done|verified), immediately after
# "Status:", with no markdown allowed in between — but the system's OWN
# TASK_TEMPLATE.md offers "In progress | Blocked | Complete | Abandoned". The
# single most likely value a compliant agent writes, "Complete", did not match,
# and neither did "**Status:** Completed" or "✅ Completed", because emphasis and
# emoji sat in the way. The rule with the sharpest teeth in the file was toothless
# against the vocabulary the template teaches.
TASK_DONE_RE = re.compile(
    r"(?im)^[\s>|*_\-]*\**\s*Status\s*\**\s*[:|]\s*"
    r"[\s|*_`]*(?:✅|☑|✔|🟢|\[x\])?\s*[\s|*_`]*"
    r"(complete|completed|done|verified|shipped|finished|closed|resolved)\b"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--strict", action="store_true",
                    help="NO-OP, accepted for compatibility with already-installed hooks. "
                         "It used to promote warnings to violations, which made every "
                         "heuristic a commit blocker — see the module docstring.")
    ap.add_argument("--ci", action="store_true",
                    help="the strict gate: warnings AND advisories become blocking "
                         "(PR gate only — NEVER in a git hook)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--staged", action="store_true",
                    help="judge the STAGED commit: scan the index, apply commit-coupling rules")
    ap.add_argument("--require-installed", action="store_true",
                    help="fail when .ai/ is absent or the full installation is incomplete "
                         "(used by installation audits, installed agent Stop hooks, and the "
                         "conditional staged git pre-commit hook)")
    args = ap.parse_args()

    root = repo_root(Path(args.root).resolve())
    ai = root / ".ai"
    r = Result()

    # 1 ── system present ─────────────────────────────────────────────────────
    #
    # 🔴 A repository (or branch, or worktree) WITHOUT the system must NEVER be
    # blocked. Git hooks live in the SHARED .git/hooks directory, so a hook
    # installed from one worktree runs in every worktree and on every branch of
    # that repo — including branches that predate the system. Returning 1 here
    # bricked every commit in a real repository on 2026-07-20, with no visible way
    # out. "Not installed" is not a governance violation; it is nothing to
    # validate. Use --require-installed for an explicit installation audit.
    if not ai.is_dir():
        if args.require_installed:
            print("MEMORY COMPLIANCE: NOT INSTALLED")
            print("  Missing: .ai/ directory — the memory system is not installed here.")
            print("  Required next action: python3 ~/.claude/ai-memory/bootstrap.py")
            return 1
        if not args.quiet:
            print("AI memory system not installed in this tree (no .ai/) — nothing to validate.")
            print("  To install: python3 ~/.claude/ai-memory/bootstrap.py")
        return 0

    # 1a ── required files ────────────────────────────────────────────────────
    #
    # A PARTIAL install is a state to REPORT, not a reason to stand between an
    # engineer and their commit. It blocks only under --require-installed, the
    # explicit audit that exists for exactly this question.
    required_paths = list(REQUIRED)
    if args.require_installed:
        required_paths = list(FULL_MEMORY_REQUIRED) + list(INSTALL_REQUIRED)
    missing = [rel for rel in required_paths if not (root / rel).exists()]
    if missing:
        shown = ", ".join(missing[:4]) + (f" (+{len(missing) - 4} more)" if len(missing) > 4 else "")
        msg = (f"incomplete install — {len(missing)}/{len(required_paths)} required file(s) missing: "
               f"{shown}. Repair with: python3 ~/.claude/ai-memory/bootstrap.py")
        (r.fail if args.require_installed else r.advise)(msg)
    if args.require_installed:
        validate_installed_wiring(root, r)

    # 1a2 ── one instruction file (2026.12.05.01) ─────────────────────────────
    #
    # Codex, Cursor and every other tool read AGENTS.md only. Text that lives only in a
    # CLAUDE.md that does not import AGENTS.md is invisible to them, and an identical
    # copy is read twice by Claude. Advisory: the fix needs project knowledge.
    claude_md, agents_md = root / "CLAUDE.md", root / "AGENTS.md"
    if claude_md.is_file() and agents_md.is_file() and not claude_md.is_symlink():
        try:
            ctext = claude_md.read_text(encoding="utf-8", errors="replace")
            atext = agents_md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            ctext = atext = ""
        if ctext and not re.search(r"(?m)^@AGENTS\.md\s*$", ctext):
            if ctext == atext:
                r.advise("CLAUDE.md is a copy of AGENTS.md — run python3 ~/.claude/ai-memory/bootstrap.py "
                         "to make CLAUDE.md import AGENTS.md (one instruction file)")
            else:
                r.advise("CLAUDE.md and AGENTS.md differ and CLAUDE.md does not import AGENTS.md — other AI "
                         "tools never see CLAUDE.md-only text. Merge it into AGENTS.md, then make CLAUDE.md the "
                         "import (`@AGENTS.md`; Claude-only notes may stay below it)")

    # 1b ── duplicated / conflicted copies ────────────────────────────────────
    #
    # Finder copies and cloud-sync conflicts produce "SESSION_HANDOFF 2.md" beside
    # "SESSION_HANDOFF.md". TWO DIVERGENT COPIES OF A MEMORY FILE IS WORSE THAN
    # ONE MISSING FILE: the next agent reads whichever it happens to open and acts
    # on stale state, with nothing signalling the conflict.
    #
    # 🔴 But the bare suffix pattern also matched ordinary names — "Phase 2.md",
    # "ADR-0007 rev 2.md", "Wave 3/". Those are titles, not conflicts. A real
    # Finder duplicate has one distinguishing property: the ORIGINAL sits beside
    # it. Requiring the sibling to exist makes the rule mean what its message
    # says, and "Phase 2.md" is safe unless a "Phase.md" really is next to it.
    DUP_RE = re.compile(r"^(?P<base>.+?)(?: (?:[2-9]|[1-9]\d)| copy| \(\d+\))$", re.IGNORECASE)
    dups = []
    for rel_root in (".ai", ".claude", ".codex", ".agents"):
        scan_root = root / rel_root
        if not scan_root.is_dir():
            continue
        for path in scan_root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if is_scan_excluded(rel):
                continue
            name = path.stem if path.suffix else path.name
            match = DUP_RE.match(name)
            if not match:
                continue
            sibling = path.with_name(match.group("base") + path.suffix)
            if sibling.exists():
                dups.append(rel)
    duplicate_finding = r.fail if args.require_installed else r.warn
    for d in sorted(dups)[:8]:
        duplicate_finding(
            f"duplicate/conflicted agent-owned copy: {d} — merge its unique content into "
            "the canonical file and remove the copy; divergent copies silently mislead agents"
        )
    if len(dups) > 8:
        duplicate_finding(f"... and {len(dups) - 8} more duplicate/conflicted agent-owned copies")

    # 1c ── broken local navigation ──────────────────────────────────────────
    # A memory system that points at missing evidence is structurally incomplete.
    # During ordinary work this is a warning (a multi-file edit can be briefly
    # between states); an explicit installation audit requires a coherent tree.
    link_finding = r.fail if args.require_installed else r.warn
    broken_links = broken_relative_markdown_links(root)
    for rel, target in broken_links[:12]:
        link_finding(f"broken relative Markdown link in {rel}: {target}")
    if len(broken_links) > 12:
        link_finding(f"... and {len(broken_links) - 12} more broken relative Markdown links")

    # Staged paths drive the scan and the coupling rules below.
    staged = staged_paths(root) if args.staged else []

    # 2 ── secrets must never appear ──────────────────────────────────────────
    # The one rule with no proportionality escape hatch: a committed credential is
    # not undone by a later commit.
    for rel, text in iter_scan_targets(root, ai, staged if args.staged else None):
        for line_no, label, context in secret_findings(text):
            # Documenting a credential's SHAPE is the stated purpose of
            # .ai/integrations/ and .ai/operations/. Blocking a line that reads
            # "format: <a realistic-looking token>" refuses the system's own job,
            # and no convincing example can be written that satisfies it.
            #
            # TRADE, stated plainly: this downgrade could hide a real credential
            # pasted after the word "example" in those two directories. It is not
            # silenced — it prints on every run and blocks under --ci, where a
            # human reviews it. The alternative, blocking locally, teaches
            # --no-verify, which disables the scanner everywhere at once.
            shape_doc = (rel.startswith(SHAPE_DOC_PREFIXES)
                         and FORMAT_DECLARATION.search(context) is not None)
            if shape_doc:
                r.warn(f"possible {label} in {rel}:{line_no}, on a line documenting a format — "
                       f"if this is an example, mask it (e.g. 'ghp_xxxxxxxxxxxx'); "
                       f"if it is real, remove it and rotate it now")
            else:
                r.fail(f"possible {label} in {rel}:{line_no} — secrets must never be stored in "
                       f"agent-owned memory/wiring (store the NAME and its location; the value "
                       f"belongs in the secret manager)")

    # 3 ── session handoff freshness ──────────────────────────────────────────
    #
    # 🔴 WARNING, never a violation, at BOTH thresholds. Staleness is measured by
    # the calendar, so a violation here blocks every commit in the repository
    # without anyone having done anything wrong — a pure time bomb, and the most
    # effective way there is to teach a team to bypass the hook. There is an
    # honest reading in which a 40-day-old handoff is fine: the commit in front of
    # you fixes a typo. --ci still holds the line, where the cost is a re-run.
    handoff = root / ".ai/SESSION_HANDOFF.md"
    if handoff.exists():
        age = file_age_days(handoff)
        if age is not None:
            if age > HANDOFF_FAIL_DAYS:
                r.warn(f"SESSION_HANDOFF.md is {age:.0f} days stale (>{HANDOFF_FAIL_DAYS}) — "
                       f"continuity is broken; rewrite it before the next handoff")
            elif age > HANDOFF_WARN_DAYS:
                r.warn(f"SESSION_HANDOFF.md is {age:.0f} days stale (>{HANDOFF_WARN_DAYS})")

    # 4 ── task hygiene ───────────────────────────────────────────────────────
    active_dir = ai / "tasks/active"
    # README.md documents the directory; it is not a task. Demanding task fields
    # of it produces four guaranteed false failures in every repo.
    active_tasks = ([p for p in active_dir.glob("*.md") if p.name.lower() != "readme.md"]
                    if active_dir.is_dir() else [])
    for t in active_tasks:
        text = t.read_text(encoding="utf-8", errors="ignore")
        for field in TASK_REQUIRED_FIELDS:
            if not has_structured_task_field(text, field):
                r.fail(f"task {t.name} is missing required field '{field}'")
        if lifecycle_era(t.name, text):
            check_lifecycle(r, t.name, text, completing=bool(TASK_DONE_RE.search(text)))
        if TASK_DONE_RE.search(text):
            r.fail(f"task {t.name} is marked complete but still in tasks/active/ — "
                   f"move it to tasks/completed/ (a finished task left in active/ makes "
                   f"every parallel agent believe the work is still in flight)")
        age = file_age_days(t)
        # 🔴 Warning, never a violation. The system ASKS an agent to keep one task
        # file open for the duration of the work; failing it after 14 days punishes
        # exactly the behaviour it mandates, and blocks every commit in the repo
        # until somebody games the timestamp.
        if age is not None and age > TASK_STALE_DAYS:
            r.warn(f"task {t.name} has not been updated in {age:.0f} days")

    # 4b ── completed tasks of the lifecycle era must have finished every stage ─
    done_dir = ai / "tasks/completed"
    for t in (sorted(done_dir.glob("*.md")) if done_dir.is_dir() else []):
        if t.name.lower() == "readme.md":
            continue
        text = t.read_text(encoding="utf-8", errors="ignore")
        if lifecycle_era(t.name, text):
            check_lifecycle(r, f"completed/{t.name}", text, completing=True)

    # 5 ── code changed without an active task ────────────────────────────────
    #
    # A task being CLOSED OUT satisfies this rule: the canonical close-out commit
    # moves the file from tasks/active/ to tasks/completed/, leaving zero active
    # tasks — so this used to refuse the very commit the system asks for.
    lifecycle_paths = staged if args.staged else changed_paths(root)
    code = changed_code_files(root, lifecycle_paths)
    completing = [s for s in lifecycle_paths
                  if re.search(r"(^|/)\.ai/tasks/completed/.+\.md$", "/" + s)
                  and Path(s).name.lower() != "readme.md"]
    if code and not active_tasks and not completing:
        r.warn(f"{len(code)} changed code file(s) but no active task in .ai/tasks/active/ "
               f"(e.g. {', '.join(code[:3])})")

    # 6 ── explicit evidence gaps ─────────────────────────────────────────────
    # A placeholder is acceptable; a DISHONEST placeholder is not. "Not yet
    # documented" with no statement of what evidence would complete it reads as
    # coverage while being empty — worse than a missing file.
    #
    # 🔴 The exemption used to be FILE-WIDE: one "Evidence needed:" anywhere in
    # the file licensed unlimited bare markers in it, and the phrase appearing in
    # unrelated prose disabled the check for that file entirely. The test is now
    # per occurrence — each marker must carry its own statement of what would
    # complete it, on its own line or within the two lines beneath it.
    evidence_gap_docs = []
    for path in ai.rglob("*.md"):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = path.relative_to(root).as_posix()
        lines = text.splitlines()
        has_placeholder = False
        for n, line in enumerate(lines, 1):
            # Only a placeholder DECLARATION is governed here. A section heading
            # ("## Not yet documented") groups several honest gaps, while prose
            # may quote the phrase to explain this policy. Treating either as a
            # status marker creates false violations in the very audit files that
            # document the gaps. Real markers are a Status declaration or a bare
            # placeholder line.
            if not re.search(
                r"(?i)^\s*(?:>\s*)?(?:(?:[-*]\s*)?(?:\*\*)?Status"
                r"(?:(?:\*\*)\s*:|:\s*(?:\*\*)?)\s*)?"
                r"Not yet documented\b",
                line,
            ) or re.match(r"^\s*#{1,6}\s+", line):
                continue
            has_placeholder = True
            # A short honest answer is still an answer — an earlier undocumented
            # 15-character floor rejected "Not yet documented — needs a trace."
            # and then reported it as stating NO evidence at all, which was simply
            # false. Only a BARE marker, with nothing after it and nothing beneath
            # it, is the dishonest case.
            if re.search(r"Not yet documented\s*[—:\-–]\s*\S{2,}", line):
                continue
            window = "\n".join([line] + lines[n:n + 2])
            if re.search(r"(?i)evidence (needed|required)|to complete this file", window):
                continue
            r.fail(f"{rel}:{n} — bare placeholder: add what would complete it, "
                   f"e.g. 'Not yet documented — Evidence needed: <what to capture>'")
        if has_placeholder:
            evidence_gap_docs.append(rel)
    if evidence_gap_docs:
        r.note(f"{len(evidence_gap_docs)} document(s) contain explicit evidence gaps")

    # 6b ── commit coupling (--staged) ────────────────────────────────────────
    # The drift this system exists to stop happens at COMMIT time: a migration
    # lands without the state file moving, or a feature flag is introduced with no
    # registry row. Both are unambiguous, so both block.
    if args.staged and staged:
        merge_state = in_merge_like_state(root)
        if merge_state:
            r.note(f"{merge_state} in progress — commit-coupling rules stood down "
                   f"(the merger did not author these changes)")
        else:
            state_added = added_lines_for(root, ".ai/PROJECT_STATE.md")
            if any(is_migration_path(s) for s in staged) and state_added == 0:
                r.fail("a migration is staged but .ai/PROJECT_STATE.md gains no content — "
                       "schema changes must move the recorded state in the SAME commit "
                       "(staging the file with no substantive edit does not count)")

            try:
                diff = subprocess.run(["git", "diff", "--cached", "-U0"], cwd=root,
                                      capture_output=True, text=True, timeout=30).stdout
            except Exception:
                diff = ""
            added_flags = introduced_flags(diff)
            if added_flags:
                registry = ""
                for cand in ("CLAUDE.md", "AGENTS.md", ".ai/PROJECT_STATE.md"):
                    p = root / cand
                    if p.exists():
                        registry += p.read_text(encoding="utf-8", errors="ignore") + "\n"
                undocumented = sorted(f for f in added_flags if not has_registry_row(registry, f))
                if undocumented:
                    # Name them ALL. Truncating at five told an engineer to go
                    # document five flags, they did, and the next run named the
                    # rest — a fix-and-retry loop with no end in sight.
                    r.fail("feature flag(s) introduced with no registry row: "
                           + ", ".join(undocumented)
                           + " — every flag needs a documented row (table row, heading or "
                             "definition line) stating its VERIFIED prod value")

        # File COUNT is a poor proxy for significance. A formatter run, a
        # `lint --fix`, or a mechanical rename touches dozens of files and needs no
        # task file at all — so this advises rather than blocks. Check 5 above
        # already carries the real "code without a task" rule.
        code_staged = [s for s in staged if is_code_path(s)]
        if len(code_staged) >= 10 and not active_tasks and not completing:
            r.advise(f"{len(code_staged)} code files staged with no task file in "
                     f".ai/tasks/active/ — if this is a feature rather than a mechanical "
                     f"sweep (formatter, lint --fix, rename), track it so parallel agents "
                     f"do not collide")

        # 6c ── critical area changed with no documentation staged (ADVISORY)
        #
        # Schema, third-party ingress/egress and authn/authz are where an
        # undocumented change costs the most to rediscover. But a one-line log
        # tweak inside a webhook file needs no doc at all, so this can NEVER
        # block. Two guards keep it quiet: a size floor, and a broad notion of
        # what counts as documentation.
        doc_staged = [s for s in staged
                      if s.startswith(DOC_EVIDENCE_PREFIXES) or s in DOC_EVIDENCE_FILES]
        if not doc_staged:
            try:
                numstat = subprocess.run(["git", "diff", "--cached", "--numstat"], cwd=root,
                                         capture_output=True, text=True, timeout=20).stdout
            except Exception:
                numstat = ""
            churn: dict[str, int] = {}
            for row in numstat.splitlines():
                parts = row.split("\t")
                if len(parts) < 3:
                    continue
                add, rem, path = parts[0], parts[1], parts[-1]
                if add == "-" or rem == "-":      # binary file
                    continue
                try:
                    churn[path] = int(add) + int(rem)
                except ValueError:
                    continue
            hits: dict[str, tuple[list[str], tuple[str, ...]]] = {}
            for path in staged:
                for pattern, expected, label in CRITICAL_PATHS:
                    if re.search(pattern, path):
                        files, _ = hits.setdefault(label, ([], expected))
                        files.append(path)
                        break
            for label, (files, expected) in sorted(hits.items()):
                lines_changed = sum(churn.get(f, 0) for f in files)
                if lines_changed < CRITICAL_DIFF_LINES:
                    continue          # too small to plausibly change behaviour
                r.advise(
                    f"{label}: {len(files)} file(s), {lines_changed} changed line(s) staged "
                    f"(e.g. {files[0]}) with no documentation staged — "
                    f"review {expected[0]}. Advisory only; ignore it for a "
                    f"refactor or rename that changes no documented behaviour."
                )

        # 6d ── a completed task must record its verification ──────────────────
        #
        # An EMPTY verification section on a task claiming completion is the most
        # dangerous state this system can hold: it reads as done, and every later
        # agent trusts it. That is unambiguous, so it BLOCKS.
        #
        # It fires only when the task is ARRIVING in tasks/completed/ in this
        # commit — added, or renamed in from tasks/active/ — by the agent who can
        # fix it in one line. Task files already sitting in completed/ from an
        # earlier era are never re-litigated.
        arriving = added_paths(root)
        for path in staged:
            if not re.search(r"(^|/)\.ai/tasks/completed/.+\.md$", "/" + path):
                continue
            if Path(path).name.lower() == "readme.md":
                continue
            if path not in arriving:
                continue          # pre-existing completed task, merely edited
            text = staged_content(root, path)
            if not text.strip():
                continue
            sections = {h: markdown_section(text, h) for h in VERIFICATION_HEADINGS}
            present = {h: s for h, s in sections.items() if s is not None}
            if not present:
                # A differently-shaped task file (hand-written, imported from
                # another system). Not unambiguous — advise, do not block.
                r.advise(f"{path} is being completed but has no "
                         f"'## {VERIFICATION_HEADINGS[0]}' section to record verification in")
                continue
            if any(has_substance(s) for s in present.values()):
                continue
            r.fail(
                f"{path} is being moved to completed with an empty "
                f"'## {VERIFICATION_HEADINGS[0]}' section — a task that claims completion "
                f"with no verification record is a false 'done'. Record what you actually "
                f"ran and what it returned. If nothing was run, "
                f"'Not run — <reason>' is an accepted and expected answer."
            )

    # 7 ── current work must be coherent with task files ──────────────────────
    #
    # 🔴 This refused the system's documented first step. bootstrap.py ships
    # CURRENT_WORK.md containing "**Status:** No active task.", and the very next
    # instruction given to an agent is "create a task file in .ai/tasks/active/".
    # The moment it did, this rule blocked every commit — the happy path, refused
    # by the tool that teaches it. Two changes: it stands down when CURRENT_WORK.md
    # is itself being updated in this commit (the agent is fixing it right now),
    # and otherwise it warns rather than blocks. Real incoherence is still
    # surfaced, and --ci still holds the line.
    cw = root / ".ai/CURRENT_WORK.md"
    cw_text = cw.read_text(encoding="utf-8", errors="ignore") if cw.exists() else ""
    if cw.exists() and ".ai/CURRENT_WORK.md" not in staged:
        if active_tasks and CURRENT_NO_ACTIVE_RE.search(cw_text):
            r.warn(f"CURRENT_WORK.md still says 'no active task' but "
                   f"{len(active_tasks)} task file(s) exist in tasks/active/ — "
                   f"point it at the task you are actually working on")

    task_index_path = root / ".ai/tasks/TASK_INDEX.md"
    task_index_text = (
        task_index_path.read_text(encoding="utf-8", errors="ignore")
        if task_index_path.exists()
        else ""
    )
    for task in active_tasks:
        task_id = task.stem
        if cw_text and task_id not in cw_text and ".ai/CURRENT_WORK.md" not in staged:
            r.warn(
                f"active task {task_id} is not referenced by CURRENT_WORK.md — "
                "parallel agents cannot see who owns the work"
            )
        if task_index_text and task_id not in task_index_text and ".ai/tasks/TASK_INDEX.md" not in staged:
            r.warn(
                f"active task {task_id} is not referenced by TASK_INDEX.md — "
                "register it when the task starts, not only when it closes"
            )

    # ── verdict, computed BEFORE it is reported ───────────────────────────────
    #
    # 🔴 The report used to print "✅ MEMORY COMPLIANCE: OK" whenever there were no
    # violations, and only THEN derive the exit code from warnings — so under the
    # old --strict the developer was told everything was fine and had the commit
    # refused in the same breath, with nothing indicating which line caused it. A
    # report that contradicts its own exit code is worse than no report at all.
    blocking: list[tuple[str, str]] = [("violation", v) for v in r.violations]
    if args.ci:
        blocking += [("warning", w) for w in r.warnings]
        blocking += [("advisory", a) for a in r.advisories]
    exit_code = 1 if blocking else 0

    if not args.quiet:
        print(f"AI memory validation — {root}")
        for i in r.info:
            print(f"  · {i}")
        if r.advisories:
            print("\n  ADVISORIES (blocking: --ci gate)" if args.ci
                  else "\n  ADVISORIES (never block a commit — judgement is yours):")
            for a in r.advisories:
                print(f"    · {a}")
        if r.warnings:
            print("\n  WARNINGS (blocking: --ci gate):" if args.ci
                  else "\n  WARNINGS (informational — these do NOT block your commit):")
            for w in r.warnings:
                print(f"    ! {w}")
        if r.violations:
            print("\n  VIOLATIONS:")
            for v in r.violations:
                print(f"    ✗ {v}")

        if exit_code:
            kinds = sorted({k for k, _ in blocking})
            plural = "" if len(blocking) == 1 else "s"
            print(f"\nMEMORY COMPLIANCE: INCOMPLETE — this run will exit 1 "
                  f"({len(blocking)} blocking {'/'.join(kinds)}{plural})")
            print("  Blocking this run:")
            for kind, msg in blocking:
                print(f"    ✗ [{kind}] {msg}")
            print("\n  Required next action: fix the items listed above.")
        else:
            extra = []
            if r.warnings:
                extra.append(f"{len(r.warnings)} warning(s)")
            if r.advisories:
                extra.append(f"{len(r.advisories)} advisory/advisories")
            print("\n  ✅ MEMORY COMPLIANCE: OK — exit 0"
                  + (f"  ({' + '.join(extra)} above, non-blocking)" if extra else ""))

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
