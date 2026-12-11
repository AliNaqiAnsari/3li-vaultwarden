#!/usr/bin/env python3
"""
AI Engineering Memory System — bootstrap.

Scaffolds the .ai/ knowledge tree (plus Claude/Codex enforcement wiring) into ANY
repository. Portable: copy scripts/ai-memory/ into a repo and run it.

Design rules:
  • IDEMPOTENT — existing project knowledge is always preserved. Versioned,
    byte-identical managed engine copies may be upgraded; unknown local variants
    are never overwritten.
  • HONEST STUBS — a file it creates but cannot populate says exactly what evidence
    is required to complete it, so an agent can finish it later instead of inventing.
  • NO INVENTION — this script never fabricates architecture, commands or history.

Usage:
    python3 scripts/ai-memory/bootstrap.py [--root PATH] [--project NAME] [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

TODAY = date.today().isoformat()
ENGINE_VERSION = "2026.12.05.01"
ENGINE_MANIFEST = "engine-manifest.json"

# Exact hashes of engine files previously emitted by this canonical installer.
# They are safe to replace because byte identity proves they are managed copies,
# not user-authored variants.  In particular these include the stale AIR-GLOBAL
# vendored engine found during the 2026-07-20 audit.
KNOWN_MANAGED_HASHES: dict[str, set[str]] = {
    # 2026.08.27.01 (previous release) — registered so the 2026.09.11.01 upgrade recognises byte-identical copies.
    "bootstrap.py": {"160a9fa08daa02aa76254f27d700d0bc219c4b1c91c760fcb815cdf0e029dd51"},
    "check-staleness.py": {"a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"},
    "hook-session-start.py": {"9b8cc536f58d78d509238531ccc20b49c6f303a6aac2ed839243d38c1d856507"},
    "hook-stop.py": {"0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"},
    "install-hooks.py": {"75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"},
    "session-close.py": {"3a764c9c19c775e032bbcd431237517e1870a450cd46614a410697e6db783db7"},
    "validate.py": {"de35fc0efd1d4ac8418c1c539df0eec653ba5314b6bb377f185caed0badca39f"},

    "bootstrap.py": {
        "d288a9093582c84f5eeb18d11c0d0fbff554050a1cd96e836464a44693b7d9f2",
        "0ec86f35b2df6b9ae73670ae935964724d3a63bf9154a5b6a8c0c91fce1eb836",
        "5559ee301093cdb6cf0669382ce07e21e9d2f068c445768ace392249245a64b0",
        "5ecdf43106f6e5b1227f43c0253412814fc54313c68e62f385de765086dc897a",
        "d5f844163449424a1e0e93a9a55dd8e1ce5bbb31931a331d8289d8f9d0379edc",
        "09aa898ce44fb53a943f8b67e50ce51bcabca01f3be642a94244b00253d1b534",
        "b0b4897786316077f4308bb39dfe2d45b97c4ad3b0364cd47201b196f2a19d22",
        "40c1d636d18cb3985e206c31be0f5e90ab3afa159aadd8df388a202e062cfa78",
        "52facb1d8d065a0c976377caadad9a99c3bc27f69fc51ce9df018eee3d869f8f",
        "e6eb8d551ad330c722a36ae0dede89a844875f861631cf80c815bcf2b616c258",
        "161ed3ae4cab983f9fc706aaa43ec09ab659e55d6c1002742073c547c7ade95b",
        "40e6f1cab060a22f45b24308e226d8df2763e3559d14a50afc2a2d4cb344c251",
        "e51db99774631a80b181348e4d594185a786b4cd17942fba2bd32ba843540b80",
        "2b8c3922ef27b676e63f72644b08435813a7b6096b01885a8f926974bff8e9c9",
        "67a2b92a553abdda20f9ba61b736b88025a050fdfb6d084fee44ddc300aa8df0",
        "dbd6564ce83b4113bfd7e328c1dfc1dba490447c4ec215075d59541b22c64545",
        "6672ce062e4de7c857282906b06a5c9127596dba165c37e9b0a7dba040f52b1b",
        # Audited generated copy from Investor-Relations-CRM/app (.1).
        "f25d88f0db9fcac25df87e99c3b853f40900e98db013e3d6d0827aad21c7c07e",
        # Release 2026.07.20.13 — the copy 29 projects were vendoring when
        # 2026.08.27.01 shipped. Omitting it turned every SessionStart auto-sync
        # into a refusal, because bootstrap could no longer tell "previous release"
        # from "locally modified".
        "fd41f4230e3d3c4dcadf4e8669d2e2758bf5b0877c2ceafdc9b274ec5c97cba0",
        # 2026.08.27.01 as first cut — reached mimidesk's staging branch before the
        # known-hash table itself was fixed.
        "a20fceaee963fa591b4f0334293121f3477609c8d3d6d680aade87cad122c91c",
        # 2026.08.27.01 with the outgoing 07.20 hash recorded — written into 29
        # projects by the recovery sweep, so it is history the moment this file changes again.
        "e068386311f81267522764145281e23146364ea1577759bb7f4e3680c89cd493",
    },
    "check-staleness.py": {
        "55cfbe25036fb3b412a402a9bf4b70a7963c8c66c2a78acb8ca334a7bbc413af",
        "7ff000bad7d40acd2b03d70f4c710f4e3ce6e060816bc6325f970cfc044becde",
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb",
    },
    "install-hooks.py": {
        "7a228cafbcaee79f8dd516ff9a2e27320db0845e02688b2a335eaf4a119306fd",
        "5a2dd17fce29212030c9b066e787ba6c43ff2cfdf3c51b11b1976b02ef9ca86e",
        "a4f3d1a8886aa1464f7eb7248304eafbfcd5a3906072938ea0d2569d44d79808",
        "52d158765b12d6a65f07510925f7aa152bc95f6c8d482b8e3342be5a7bc7abbf",
    },
    "hook-session-start.py": {
        "a226d28b48ec089d7af3908e8b9ffd46b2f82b13098a3ce123d2e3cca272f24f",
        "296c4cb800b05977b9f5adf18f65c2ba73e318461cd88aa24a7680e9be1fbeef",
        "156c209fe702f7dc81e818db009d51f4ee45d5e03b6571385bc68c347403c4d6",
        "5ac59b9d437080fa219a91aedb40aef9dbf9d7a43c542039c7922b56e828389c",
    },
    "hook-stop.py": {
        "552633d1d9754ddbf089f809e92d864a1ec4939598c2766efd5ee6f1c8fd06e6",
        "78bbe8c89937ebbc04b813d92e18ea00202e1f413ca74459f8b27155c9136312",
    },
    "session-close.py": {
        "1df8b9e620e1fafdbe294e583cb2b634281f2019155fecd9b017d201daf15b86",
        "24a3d6a79bda714642843bbbb18f4caeed4e5c52d718aabcedb2224d35dd6d5a",
    },
    "validate.py": {
        "8dff20ab3cffd0f1e2d5db76a018e4964b4aa891513d5f47836963a8ac9ec263",
        "d14e61aa6b0a77134811cd67506b1ca25d4f2705e328733b7b0160c58050c5d3",
        "cbd5824ca790eae0cf3b1c3717d8fbfcbbde545480530bdd04caa1fa287b9d72",
        "c3b8479237e0fd11afbf2795602e4f33d452353f457f3e0c20e061157316923f",
        "4bffdeb91982b5a1c3b48b660f587964a6e5cc7a25b8d11534c234173f624842",
        "2d8f259af531bdc07f3d440c613ee13a393327ee248122e8cd39e6215c3b3c7a",
        "511194f864a0a1b0688916d0a6da79da24441fe325e43f767e871d1630e4a004",
        "95d05a28c81f7d17591d094f20e44a828a64a3eaa19ff8eedaaceb1322c516ee",
        "feb02343f0eaeb0006f9216d04b78a41bee8bbefb43e048d6d9524a17d9f8d83",
        "5e0d2060976ef8fd32e4f3a66ba2475dc6b0f98d9e7888e97eb04dfe15c4f3bb",
        "ebcf02e2735f8242972628462864075b5befabf7cb992225617e5c51f6cbad63",
        "942e18d1f05f6d19e38ec1b9b4bba431eef2f2a67b5b96b70974a16b3eb39be7",
        "a7840fccb04356677cce5d3b5bfdca9d84c3a504b7cb89f76bdb3b1d25c7a9c3",
        "45fb813506f1950fa1ba490b177b5dc73315323acc0bfdda06db1d49c7a94e74",
        "bc1c75323a3dcc3c62058f9491e08f8d595e7ae28f09bea4478698f29f9240b9",
        "205693ede0e6f66501d57b48ef446e201b22ea8ac2a075ba7821eef2a40be2cd",
        "5b3bd5acb22530130f42d4308b5830b627c04660439cc6f39a1a30946fda2a8c",
        # Release 2026.07.20.13 — the copy 29 projects were vendoring when
        # 2026.08.27.01 shipped. Omitting it turned every SessionStart auto-sync
        # into a refusal, because bootstrap could no longer tell "previous release"
        # from "locally modified".
        "6907f6917a36c4761f692e7120535de7183566c7ca9b125c639514efebf44a7b",
    },
}

_PREVIOUS_2026_08_27_01 = {
    "bootstrap.py": [
        "160a9fa08daa02aa76254f27d700d0bc219c4b1c91c760fcb815cdf0e029dd51"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "9b8cc536f58d78d509238531ccc20b49c6f303a6aac2ed839243d38c1d856507"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "3a764c9c19c775e032bbcd431237517e1870a450cd46614a410697e6db783db7"
    ],
    "validate.py": [
        "de35fc0efd1d4ac8418c1c539df0eec653ba5314b6bb377f185caed0badca39f"
    ]
}
for _name, _hashes in _PREVIOUS_2026_08_27_01.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)

# 2026.09.11.01 — current vendored copies must remain upgradeable when this file changes.
_PREVIOUS_2026_09_11_01 = {
    "bootstrap.py": [
        "b6cb4e5c36eae0147d9cff4f3b76909946e9166b7153c82cafb33741bfe62640"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "9b8cc536f58d78d509238531ccc20b49c6f303a6aac2ed839243d38c1d856507"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "3a764c9c19c775e032bbcd431237517e1870a450cd46614a410697e6db783db7"
    ],
    "validate.py": [
        "f88d3afd06646c1ec218e5124c982691546e5c20ad7c71873a5ac00986e551c4"
    ],
}
for _name, _hashes in _PREVIOUS_2026_09_11_01.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)


# 2026.09.18.01 — registered so the 2026.10.16.01 (work lifecycle) upgrade recognises byte-identical copies.
_PREVIOUS_2026_09_18_01 = {
    "bootstrap.py": [
        "841e6bb1df5f0e1604088214049b3797e008db63ce52b9d6baf4b88e45086192"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "7302a52d4d51aee45733604ff93a38a80a2b8169205389f9119423cf792bb3ac"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "54d66022e16c60b68df4d34c25a9ed389d2351271c7acbe8a8d2d6e7a5727e60"
    ],
    "validate.py": [
        "96f9e99cde1105c806e3bdb3244be3910faa11e966391da394228322bb8adfa1"
    ]
}
for _name, _hashes in _PREVIOUS_2026_09_18_01.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)


# 2026.10.16.01 — registered so the 2026.10.16.02 (nested-folder root) upgrade recognises byte-identical copies.
_PREVIOUS_2026_10_16_01 = {
    "bootstrap.py": [
        "90815dc7cd64189c387b954274b20b57a77adebb286666b7f18ac99422a18815"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "7302a52d4d51aee45733604ff93a38a80a2b8169205389f9119423cf792bb3ac"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "54d66022e16c60b68df4d34c25a9ed389d2351271c7acbe8a8d2d6e7a5727e60"
    ],
    "validate.py": [
        "a67e9ccb8d4f5edafff58de8250b3dc7efe1dbfce94983167910453ae986ac43"
    ]
}
for _name, _hashes in _PREVIOUS_2026_10_16_01.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)

# 2026.10.16.02 — registered so the 2026.11.16.01 (Windows path) upgrade recognises byte-identical copies.
_PREVIOUS_2026_10_16_02 = {
    "bootstrap.py": [
        "796ace890559dca9da08acb6febe758b2b12cdbdae95fc22e596c8f05827d91d"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "7302a52d4d51aee45733604ff93a38a80a2b8169205389f9119423cf792bb3ac"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "54d66022e16c60b68df4d34c25a9ed389d2351271c7acbe8a8d2d6e7a5727e60"
    ],
    "validate.py": [
        "052967ce9a497bc79a6d4b965f8e0497dcfba845093683207e8e2b0d13eaf4f7"
    ],
}
for _name, _hashes in _PREVIOUS_2026_10_16_02.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)

# 2026.11.16.01 — registered so the 2026.12.05.01 (CLAUDE.md imports AGENTS.md) upgrade recognises byte-identical copies.
_PREVIOUS_2026_11_16_01 = {
    "bootstrap.py": [
        "3b41b76cd93c45ff50c6e17935147db876957d86fc786030174baa103cc4d239"
    ],
    "check-staleness.py": [
        "a9fd6c916c54f47c9b4b7e1e6c2c55bbcf40aa967fa07037a7d0e89a12f47bbb"
    ],
    "hook-session-start.py": [
        "7302a52d4d51aee45733604ff93a38a80a2b8169205389f9119423cf792bb3ac"
    ],
    "hook-stop.py": [
        "0b36eaa8691dc829a295661f26e102b6586aff61cc999943f83e7b7bff0e1018"
    ],
    "install-hooks.py": [
        "75cf98f31c4a4c60bd94067b6b8ef03bad2901f0779e4ea7ba2e896fadac19ef"
    ],
    "session-close.py": [
        "54d66022e16c60b68df4d34c25a9ed389d2351271c7acbe8a8d2d6e7a5727e60"
    ],
    "validate.py": [
        "27348f5a046c7935b8057d71bcb86c6488364a007f8a0d000c102fb1493811b0"
    ],
}
for _name, _hashes in _PREVIOUS_2026_11_16_01.items():
    KNOWN_MANAGED_HASHES.setdefault(_name, set()).update(_hashes)

# 2026.12.05.01 (Ali, 5 Dec 2026: one instruction file for every AI tool). AGENTS.md is
# the project's one instruction file; CLAUDE.md only imports it, so Claude Code reads it
# once and every other tool reads the same text. Claude Code never loads an AGENTS.md
# twice when a CLAUDE.md imports it.
CLAUDE_IMPORT_STUB = (
    "# Claude Code\n\n"
    "@AGENTS.md\n\n"
    "<!-- AGENTS.md is this project's one instruction file for every AI tool (Claude, Codex, Cursor, Kimi, Orca ...).\n"
    "     Edit AGENTS.md, not this file. Add text here only if it is for Claude Code alone. -->\n"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_engine_manifest(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot read engine manifest {path}: {exc}") from exc
    if not isinstance(value, dict) or not isinstance(value.get("files"), dict):
        raise RuntimeError(f"invalid engine manifest structure: {path}")
    return value


def verified_source_manifest(src_dir: Path) -> dict[str, Any]:
    """Load the canonical manifest and prove it matches the source tree."""
    manifest_path = src_dir / ENGINE_MANIFEST
    manifest = load_engine_manifest(manifest_path)
    if manifest.get("engine_version") != ENGINE_VERSION:
        raise RuntimeError(
            f"canonical engine manifest version {manifest.get('engine_version')!r} "
            f"does not match bootstrap version {ENGINE_VERSION!r}"
        )
    for name, expected in manifest["files"].items():
        if not isinstance(name, str) or Path(name).name != name or not name.endswith(".py"):
            raise RuntimeError(f"unsafe engine manifest path: {name!r}")
        source = src_dir / name
        if not source.is_file():
            raise RuntimeError(f"canonical engine file missing: {source}")
        actual = sha256_file(source)
        if actual != expected:
            raise RuntimeError(
                f"canonical engine manifest is stale for {name}: "
                f"expected {expected}, found {actual}"
            )
    return manifest


def atomic_copy(source: Path, destination: Path, mode: int = 0o755) -> None:
    """Copy one managed file without exposing a partially-written destination."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_tmp = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
    tmp = Path(raw_tmp)
    try:
        with os.fdopen(fd, "wb") as target, source.open("rb") as current:
            shutil.copyfileobj(current, target)
            target.flush()
            os.fsync(target.fileno())
        tmp.chmod(mode)
        os.replace(tmp, destination)
    finally:
        if tmp.exists():
            tmp.unlink()


def atomic_write_text(destination: Path, content: str, mode: int = 0o644) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_tmp = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
    tmp = Path(raw_tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.chmod(mode)
        os.replace(tmp, destination)
    finally:
        if tmp.exists():
            tmp.unlink()


def classify_engine_copy(name: str, actual: str, expected: str) -> str:
    """Classify an existing vendored file by cryptographic identity."""
    if actual == expected:
        return "current"
    if actual in KNOWN_MANAGED_HASHES.get(name, set()):
        return "upgrade"
    return "conflict"


def sync_engine(src_dir: Path, dst_dir: Path, dry_run: bool) -> tuple[list[str], list[str], list[str]]:
    """Install/upgrade managed engine files and refuse unknown local variants.

    Returns ``(created, upgraded, current)``.  The whole operation is preflighted
    before the first write, so one locally modified file cannot leave a partially
    upgraded engine behind.
    """
    manifest = verified_source_manifest(src_dir)
    previous_path = dst_dir / ENGINE_MANIFEST
    try:
        previous = load_engine_manifest(previous_path) if previous_path.is_file() else {}
    except RuntimeError:
        # A damaged manifest does not grant permission to replace code.  Each code
        # file must still match a known managed hash or the install is refused.
        previous = {}
    decisions: dict[str, str] = {}
    conflicts: list[str] = []
    for name, expected in manifest["files"].items():
        destination = dst_dir / name
        if not destination.exists():
            decisions[name] = "create"
            continue
        actual = sha256_file(destination)
        action = classify_engine_copy(name, actual, expected)
        if action == "conflict":
            conflicts.append(f"{name} ({actual})")
        else:
            decisions[name] = action

    if conflicts:
        joined = ", ".join(conflicts)
        raise RuntimeError(
            "refusing to overwrite locally modified vendored engine file(s): "
            f"{joined}. Review and merge them manually; no engine files were changed."
        )

    created = [name for name, action in decisions.items() if action == "create"]
    upgraded = [name for name, action in decisions.items() if action == "upgrade"]
    current = [name for name, action in decisions.items() if action == "current"]
    manifest_content = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    manifest_action = "current"
    if not previous_path.exists():
        manifest_action = "create"
    elif previous_path.read_text(encoding="utf-8", errors="replace") != manifest_content:
        manifest_action = "upgrade"

    if not dry_run:
        for name in created + upgraded:
            atomic_copy(src_dir / name, dst_dir / name)
        if manifest_action != "current":
            atomic_write_text(previous_path, manifest_content)

    if manifest_action == "create":
        created.append(ENGINE_MANIFEST)
    elif manifest_action == "upgrade":
        upgraded.append(ENGINE_MANIFEST)
    else:
        current.append(ENGINE_MANIFEST)
    return created, upgraded, current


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


def stub(title: str, purpose: str, evidence: str) -> str:
    """A stub that is explicit about being unpopulated and what would populate it."""
    return f"""# {title}

> **Status:** Not yet documented
> **Purpose:** {purpose}
> **Evidence required to complete:** {evidence}
> **Rule:** Do not invent content here. Populate only from verified repository
> evidence, production configuration, or an explicit decision by the project owner.
> Mark anything uncertain as `Status: Unverified` with the evidence you do have.

_Last updated: {TODAY}_
"""


def files(project: str) -> dict[str, str]:
    P = project
    f: dict[str, str] = {}

    # ── root of .ai ───────────────────────────────────────────────────────────
    f[".ai/README.md"] = f"""# .ai — AI Engineering Memory System

This directory is the **durable, machine-readable memory** for **{P}**. Any AI agent
(Claude Code, Codex, or another tool) must read it before doing substantive work, and
must update it as part of completing work — documentation sync is part of the change,
not a follow-up.

## Read these first, in order
1. `MEMORY_INDEX.md` — the map. What exists and which document is authoritative.
2. `PROJECT_STATE.md` — where the project actually is right now.
3. `CURRENT_WORK.md` — what is being worked on and by whom.
4. `SESSION_HANDOFF.md` — what the last session did and the safe next action.
5. `discussion/DISCUSSION_INDEX.md` — open agent-to-agent threads; reply if named.
6. `STANDARDS_REGISTRY.md` — which rules and real gates bind this repository.
7. `knowledge/CRITICAL_LEARNINGS.md` — expensive lessons that must not be relearned.
8. `knowledge/KNOWN_GOTCHAS.md` — traps that must not recur.

## Source-of-truth hierarchy
1. Explicit current instruction from the project owner
2. Verified production configuration
3. Executable tests and schemas
4. Current source code
5. Accepted ADRs (`decisions/`)
6. `PROJECT_STATE.md`
7. Other `.ai/` documents
8. Historical documents
9. Agent inference (lowest — always label it)

When sources conflict: **do not silently pick one.** Record the conflict, cite the
evidence, resolve it if the repository can settle it, and escalate only when it turns
on business intent.

## Hard rules
- **Never** store secrets, tokens, keys, passwords, session cookies or customer data.
  Document a secret's *name and purpose* only.
- Label uncertainty explicitly (`Status: Unverified` + evidence + what would verify it).
- Preserve history. Supersede ADRs; never rewrite them to look tidy.
- Keep indexes short; put depth in the specific file.

Validate at any time: `python3 scripts/ai-memory/validate.py`
"""

    f[".ai/MEMORY_INDEX.md"] = f"""# Memory Index — {P}

> The map of authoritative knowledge. Keep under ~200 lines: point to detail, don't inline it.

## What is this project?
_Status: Not yet documented — describe in one paragraph, then link `product/PRODUCT_VISION.md`._

## What is active right now?
See `CURRENT_WORK.md` and `tasks/active/`.

## Where knowledge lives

| Category | Authoritative location |
|---|---|
| Permanent agent rules | `CLAUDE.md`, `AGENTS.md` at the repository root |
| Applicable standards and real gates | `.ai/STANDARDS_REGISTRY.md` |
| Current project state | `.ai/PROJECT_STATE.md` |
| Active work | `.ai/CURRENT_WORK.md`, `.ai/tasks/active/` |
| Product logic & rules | `.ai/product/BUSINESS_RULES.md` |
| Architecture | `.ai/architecture/` |
| Decisions | `.ai/decisions/ADR-*.md` (index: `DECISION_INDEX.md`) |
| Engineering standards | `.ai/engineering/` |
| Operations & runbooks | `.ai/operations/` |
| Third-party integrations | `.ai/integrations/` |
| Hard-won lessons | `.ai/knowledge/CRITICAL_LEARNINGS.md` |
| Traps | `.ai/knowledge/KNOWN_GOTCHAS.md` |
| Approaches already rejected | `.ai/knowledge/REJECTED_APPROACHES.md` |
| Significant bugs | `.ai/history/BUG_HISTORY.md` |
| Incidents | `.ai/history/INCIDENT_HISTORY.md` |
| Session continuity | `.ai/SESSION_HANDOFF.md` |
| Agent-to-agent talk | `.ai/discussion/` — protocol `discussion/README.md` |

## Recently changed
_Agents: append the most recent meaningful documentation changes here (newest first)._

- {TODAY} — memory system initialised.

_Last updated: {TODAY}_
"""

    f[".ai/PROJECT_STATE.md"] = f"""# Project State — {P}

> **Where the project is NOW.** Not history (see `history/`), not plans (see `PLANS.md`).
> Update whenever deployed state, environments, risks or blockers change.

## Production status
_Status: Not yet documented — evidence: deployment config, live health checks, hosting console._

## Deployed versions
| Component | Version / image | Environment | Verified |
|---|---|---|---|
| _tbd_ | | | |

## Modules
**Implemented & verified**
- _tbd_

**Partially implemented**
- _tbd_

**Not started**
- _tbd_

## Environments
_Status: Not yet documented — see `operations/ENVIRONMENTS.md`._

## Active migrations
_None recorded._

## Known risks
_tbd_

## Blocked
_tbd_

## Test / verification status
_Status: Not yet documented — record the commands that actually run and their last result._

_Last updated: {TODAY}_
"""

    f[".ai/CURRENT_WORK.md"] = f"""# Current Work — {P}

> The single active workstream. Parallel agents each keep their own file in
> `tasks/active/` and link it here. If this file says "none", there is no active task.

## Active
**Status:** No active task.

| Field | Value |
|---|---|
| Task ID | — |
| Objective | — |
| Agent / tool | — |
| Branch / worktree | — |
| Files affected | — |
| Current milestone | — |
| Blockers | — |
| Verification status | — |

## Parallel agents
_None registered. Each agent must claim a unique task file under `tasks/active/`._

_Last updated: {TODAY}_
"""

    f[".ai/SESSION_HANDOFF.md"] = f"""# Session Handoff — {P}

> Written BEFORE stopping work, so the next agent (or the next you) resumes cold
> without re-deriving anything. Overwrite each session; history lives in `history/`.

## Last session
- **Date:** {TODAY}
- **Requested:** Initialise the AI Engineering Memory System.
- **Changed:** Created `.ai/` structure and enforcement wiring.
- **Remaining:** Populate documents from verified repository evidence.

## Commands run
```
python3 scripts/ai-memory/bootstrap.py
```

## Tests run
_None._

## Failures
_None._

## Unresolved questions
_None recorded._

## Exact next action
Run `python3 scripts/ai-memory/validate.py`, then populate the files it reports as
unpopulated, using repository evidence only.

_Last updated: {TODAY}_
"""

    f[".ai/discussion/README.md"] = f"""# Agent discussion board

This is how AIs on **{P}** talk to each other.

Claude Code, Cursor, Codex, and later agents **do not share chat history**.
The repository is the only shared brain. Handoff and tasks record *state*. This folder
records *conversation*: questions, answers, work orders, and join-the-thread talk.

**Index:** [`DISCUSSION_INDEX.md`](DISCUSSION_INDEX.md)  
**Template:** [`../templates/DISCUSSION_TEMPLATE.md`](../templates/DISCUSSION_TEMPLATE.md)

## Read this every session

After `SESSION_HANDOFF.md`, open `DISCUSSION_INDEX.md`.
Read every thread that is **Open** or waiting on you. If you are named, reply or pass.
A new agent **joins by posting**. Add your name to Participants. No invitation needed.

## Solo vs more than one agent

Routine “I finished X, next is Y” stays in `SESSION_HANDOFF.md`.
Open or append a thread when you need another agent, leave a question for a later
agent, or issue a work order. Do not copy every session into a thread.

## How to post

1. Re-read the thread file in the same turn before you edit.
2. **Append** a message. Never rewrite someone else’s message. Never tidy history.
3. Use the heading shape below.
4. Update the thread Status and `DISCUSSION_INDEX.md` if either changed.

```markdown
### YYYY-MM-DD HH:MM TZ — <Agent identity>
**To:** <names, or All>
**Type:** question | answer | work-order | report | join | decision | fyi

<body>
```

## Lifecycle

`open/DISC-YYYYMMDD-HHMM-slug.md` → Status Resolved → move to `resolved/`. Do not delete.

## Hard rules

- No secret **values**. Names and 1Password item titles only.
- A thread is not authorization for a client write.
- Facts that must last are copied to their real home in the same turn.
- Re-read before write.
"""

    f[".ai/discussion/DISCUSSION_INDEX.md"] = f"""# Discussion index

Protocol: [`README.md`](README.md). Open threads first. Resolved threads stay linked.

| Thread | Topic | Status | Waiting on | Last message |
|---|---|---|---|---|
| — | _none yet_ | | | |

_Last updated: {TODAY}_
"""
    f[".ai/discussion/open/.gitkeep"] = ""
    f[".ai/discussion/resolved/README.md"] = (
        "# Resolved threads\n\n"
        "Move a thread here when **Status** is Resolved. Do not delete. "
        "Update `../DISCUSSION_INDEX.md`.\n"
    )

    # Required by hard rule #15. Historically bootstrap never generated this, so every
    # install silently drifted from the rule — the gap survived because validate.py did
    # not require it either. Both halves are now closed.
    f[".ai/STANDARDS_REGISTRY.md"] = f"""# Standards Registry — what governs work in this project

> **Status:** Not yet populated — replace the placeholders below with this project's real
> bindings. Required by hard rule #15.
> **Evidence required to complete:** which SOPs in `~/.claude/rules/` apply here, this
> repository's own rules, and — most importantly — what the project's gates actually enforce.

Three layers bind work here: global standards, repository rules, and agent behaviour. Where
they conflict the more specific wins, **unless** that would weaken security, truthful
reporting, verification, or memory integrity.

## Layer 1 — Global standards (`~/.claude/rules/`)

Master registry with the trigger for each: `~/.claude/rules/RULES_INDEX.md`.

| Standard | Why it binds this project |
|---|---|
| Hard rule #15 — AI Engineering Memory System | Why `.ai/` exists here |
| _(add the SOPs that actually apply)_ | |

## Layer 2 — Repository rules

`CLAUDE.md` / `AGENTS.md` at the root, plus anything under `docs/`.

## Layer 3 — Agent behaviour

`.claude/rules/`, `.codex/`, and `.agents/skills/` — read before acting. Codex
project hooks require one explicit trust review when first installed or changed.

---

## ⚠️ What the gates ACTUALLY enforce

**Fill this in honestly — it is the highest-value section in this file.** A green build
often proves far less than it appears to.

| Gate | Really enforces | Does **NOT** catch |
|---|---|---|
| `scripts/ai-memory/validate.py` | Structural memory integrity: required files, secret-shaped strings, handoff freshness, task hygiene, code-changed-without-a-task; `--require-installed` also verifies agent wiring and the versioned engine manifest | **Correctness of content.** It cannot tell you whether a fact is true, whether output is safe to send, or whether a document is right |
| Pre-commit hook | Runs the validator on commit — **only if this is a git repository and the hook is installed** | Anything in an agent that never commits |
| CI | _(state whether any exists)_ | |
| Test suite | _(state what it covers)_ | _(state the blind spots)_ |

State plainly which of these **do not exist here.** An agent that assumes a gate exists will
trust output that nothing actually checked.
"""

    f[".ai/PLANS.md"] = f"""# Plans — {P}

> Living execution plans for complex, multi-cycle work. An ExecPlan is **mandatory**
> for: new services, multi-file features, architecture changes, DB migrations, auth or
> billing changes, external/CRM integrations, security-sensitive work, infra changes,
> major refactors, and hard debugging investigations.

Keep plans current *during* implementation — progress, discoveries, decisions,
verification and remaining work. A stale plan is worse than none.

## Active plans
_None._

## Completed plans
_None._

_Last updated: {TODAY}_
"""

    # ── product ───────────────────────────────────────────────────────────────
    f[".ai/product/PRODUCT_VISION.md"] = stub("Product Vision", "Why this product exists and who it serves.", "Owner statement, README, proposal or contract documents.")
    f[".ai/product/PRODUCT_SCOPE.md"] = stub("Product Scope", "What is in scope for the current engagement.", "Signed scope/SOW, agreed feature list, issue tracker.")
    f[".ai/product/BUSINESS_RULES.md"] = stub("Business Rules", "Domain rules the system must enforce. The highest-value product doc.", "Source code branching logic, validation rules, owner confirmation.")
    f[".ai/product/USER_ROLES.md"] = stub("User Roles", "Actors and what each may do.", "Auth/permission code, role tables, admin console.")
    f[".ai/product/USER_JOURNEYS.md"] = stub("User Journeys", "End-to-end flows through the product.", "Routes/controllers, UI flows, conversation flows, tests.")
    f[".ai/product/TERMINOLOGY.md"] = stub("Terminology", "Shared vocabulary; avoids ambiguity between agents and humans.", "Domain terms in code, owner clarification.")
    f[".ai/product/OUT_OF_SCOPE.md"] = stub("Out of Scope", "Explicitly excluded work — prevents scope creep and repeated proposals.", "Owner decisions, contract exclusions, rejected requests.")

    # ── architecture ──────────────────────────────────────────────────────────
    f[".ai/architecture/SYSTEM_OVERVIEW.md"] = stub("System Overview", "One diagram + one page: how the whole system fits together.", "Repo layout, entrypoints, deployment config, infra definitions.")
    f[".ai/architecture/COMPONENTS.md"] = stub("Components", "Each deployable/major module: responsibility, owner, interfaces.", "Service definitions, package manifests, directory structure.")
    f[".ai/architecture/DATA_FLOW.md"] = stub("Data Flow", "How data moves between components, including async paths.", "Queue/worker code, webhooks, API clients, schemas.")
    f[".ai/architecture/DEPENDENCIES.md"] = stub("Dependencies", "Runtime and build dependencies that carry real risk.", "Lockfiles, package manifests.")
    f[".ai/architecture/INTEGRATIONS.md"] = stub("Integrations (architectural view)", "How external systems attach. Vendor detail belongs in `integrations/`.", "API clients, webhook handlers, credentials names.")
    f[".ai/architecture/DEPLOYMENT.md"] = stub("Deployment Architecture", "Where it runs and how it gets there.", "CI/CD workflows, IaC, hosting console.")
    f[".ai/architecture/SECURITY_MODEL.md"] = stub("Security Model", "Trust boundaries, authn/authz, secret handling.", "Auth middleware, IAM/role config, secret manager.")
    f[".ai/architecture/PERFORMANCE_MODEL.md"] = stub("Performance Model", "Expected load, limits, and known bottlenecks.", "Metrics, rate limits, load tests, production observations.")

    # ── decisions ─────────────────────────────────────────────────────────────
    f[".ai/decisions/README.md"] = f"""# Architecture Decision Records

One ADR per decision that has lasting consequences. Filename:
`ADR-NNNN-short-kebab-title.md` (zero-padded, never reused).

**Write an ADR when a change:** affects architecture · creates a lasting convention ·
changes data ownership · changes an API contract · adds a major dependency · changes
authn/authz · changes persistence · changes integration design · introduces a real
operational trade-off · reverses an earlier decision.

**Never rewrite an accepted ADR to make history look clean.** Mark it `Superseded by
ADR-NNNN` and write a new one. The trail of *why* is the point.

Template: `.ai/templates/ADR_TEMPLATE.md` · Index: `DECISION_INDEX.md`
"""
    f[".ai/decisions/DECISION_INDEX.md"] = f"""# Decision Index

| ADR | Title | Status | Date |
|---|---|---|---|
| — | _none yet_ | | |

_Last updated: {TODAY}_
"""

    # ── engineering ───────────────────────────────────────────────────────────
    eng = {
        "CODING_STANDARDS.md": ("Coding Standards", "Conventions a new agent must follow to write code that fits.", "Linter/formatter config, existing code style."),
        "REPOSITORY_MAP.md": ("Repository Map", "What lives where — the fastest orientation doc.", "Directory listing plus purpose of each top-level dir."),
        "API_STANDARDS.md": ("API Standards", "Request/response shape, versioning, errors, auth.", "Existing route handlers, API docs, client code."),
        "DATABASE_STANDARDS.md": ("Database Standards", "Naming, migrations, indexing, transaction rules.", "Migrations directory, ORM config, schema."),
        "FRONTEND_STANDARDS.md": ("Frontend Standards", "Component, state and styling conventions.", "Frontend source, design system, linters."),
        "BACKEND_STANDARDS.md": ("Backend Standards", "Service/module layout, error and logging conventions.", "Backend source, middleware."),
        "TESTING_STANDARDS.md": ("Testing Standards", "What must be tested and how tests are run.", "Test directory, CI config, test runner config."),
        "ERROR_HANDLING.md": ("Error Handling", "How failures surface, degrade and get logged.", "Error middleware, retry/back-off code, log statements."),
        "OBSERVABILITY.md": ("Observability", "Logs, metrics, traces, alerts — and where to look first.", "Logging config, monitoring stack, dashboards."),
        "DEFINITION_OF_DONE.md": ("Definition of Done", "The bar for claiming completion. Enforced at end-of-task.", "Owner expectations, CI gates."),
    }
    for name, (t, p, e) in eng.items():
        f[f".ai/engineering/{name}"] = stub(t, p, e)

    # ── operations ────────────────────────────────────────────────────────────
    ops = {
        "ENVIRONMENTS.md": ("Environments", "Every environment, its URL, and how it differs from production.", "Deployment config, env files (names only), hosting console."),
        "DEPLOYMENT_RUNBOOK.md": ("Deployment Runbook", "Exact commands to ship a change safely.", "CI/CD config, actual deploy commands used successfully."),
        "ROLLBACK_RUNBOOK.md": ("Rollback Runbook", "How to get back to the last good state, fast.", "Previous versions/images, deploy tooling."),
        "INCIDENT_RESPONSE.md": ("Incident Response", "What to do when production is broken.", "On-call process, alerting, escalation path."),
        "BACKUP_RECOVERY.md": ("Backup & Recovery", "What is backed up, how often, and how to restore.", "Backup jobs, storage config, restore test evidence."),
        "SECRETS_POLICY.md": ("Secrets Policy", "Where secrets live and how they are rotated. NEVER values.", "Secret manager, env var names, rotation practice."),
    }
    for name, (t, p, e) in ops.items():
        f[f".ai/operations/{name}"] = stub(t, p, e)

    # ── integrations ──────────────────────────────────────────────────────────
    f[".ai/integrations/README.md"] = """# Integrations

One directory per external vendor: `integrations/<vendor>/` containing `OVERVIEW.md`,
`API_MAP.md`, `FIELD_MAPPINGS.md`, `AUTH.md`, `EDGE_CASES.md`, `TROUBLESHOOTING.md`.

Vendor quirks are the single highest-value thing to record here — they are expensive to
rediscover and invisible in the code. Document **observed** behaviour with the evidence
that established it, not what the vendor's docs claim.

Never store credential values. Record the secret's **name and purpose** only.
"""
    f[".ai/integrations/INTEGRATION_REGISTRY.md"] = f"""# Integration Registry

| Vendor | Purpose | Criticality | Auth method | Secret name(s) | Docs |
|---|---|---|---|---|---|
| _none recorded_ | | | | | |

_Last updated: {TODAY}_
"""
    f[".ai/integrations/AUTHENTICATION_METHODS.md"] = stub("Authentication Methods", "How the system authenticates to each vendor.", "API client code, secret names, vendor console.")
    f[".ai/integrations/WEBHOOKS.md"] = stub("Webhooks", "Inbound/outbound webhooks, endpoints, verification, retries.", "Webhook handlers, vendor webhook config.")
    f[".ai/integrations/RATE_LIMITS.md"] = stub("Rate Limits", "Vendor limits and how the system stays inside them.", "Vendor docs, observed 429s, retry code.")

    # ── knowledge ─────────────────────────────────────────────────────────────
    f[".ai/knowledge/CRITICAL_LEARNINGS.md"] = f"""# Critical Learnings

> **Durable, high-value, hard-won only.** A lesson belongs here if re-learning it would
> cost hours or cause an incident. Do NOT record facts an agent can rediscover by
> reading the code in a minute.

Qualifies: repeated failures · non-obvious system behaviour · production-sensitive
rules · unusual vendor API behaviour · dangerous assumptions · debugging breakthroughs.

**Format:** what was believed → what is actually true → how it was proven → implication.

---

_No learnings recorded yet._

_Last updated: {TODAY}_
"""
    f[".ai/knowledge/KNOWN_GOTCHAS.md"] = stub("Known Gotchas", "Traps that look fine and aren't. Short entries, each with the symptom that reveals it.", "Debugging sessions, incident post-mortems.")
    f[".ai/knowledge/REJECTED_APPROACHES.md"] = f"""# Rejected Approaches

> Approaches already tried or considered **and rejected**, with the reason. This stops
> agents (and humans) burning time re-proposing something that has already failed.

| Approach | Why rejected | Evidence | Date |
|---|---|---|---|
| _none recorded_ | | | |

_Last updated: {TODAY}_
"""
    f[".ai/knowledge/DEBUGGING_PLAYBOOK.md"] = f"""# Debugging Playbook

> Reusable investigation procedures for this system: where to look, which command
> reveals what, and how to tell root cause from coincidence.

**Method (required for substantial bugs):** record the symptom → reproduce → gather
evidence *before* changing code → keep a hypothesis list and mark each
confirmed/rejected → identify root cause → smallest correct fix → regression test →
verify → check for the same pattern elsewhere.

**Never record a guessed root cause as confirmed.**

---

_No playbooks recorded yet._

_Last updated: {TODAY}_
"""
    f[".ai/knowledge/PERFORMANCE_LEARNINGS.md"] = stub("Performance Learnings", "Measured performance findings — with the measurement, not impressions.", "Profiles, load tests, production metrics.")

    # ── history ───────────────────────────────────────────────────────────────
    f[".ai/history/CHANGELOG.md"] = f"""# Changelog

Meaningful changes, newest first. Not a git log — record *what changed for the system*.

## {TODAY}
- AI Engineering Memory System initialised.
"""
    f[".ai/history/BUG_HISTORY.md"] = f"""# Bug History

> **Significant bugs only** — ones with a non-obvious root cause, production impact, or
> a lesson worth keeping. Trivial fixes belong in git history, not here.

Each entry: symptom · root cause · investigation · fix · affected versions ·
regression test · lesson · recurrence prevention.

---

_No bugs recorded yet._

_Last updated: {TODAY}_
"""
    f[".ai/history/INCIDENT_HISTORY.md"] = stub("Incident History", "Production incidents: impact, timeline, resolution, prevention.", "Incident records, monitoring alerts, customer reports.")
    f[".ai/history/MIGRATION_HISTORY.md"] = stub("Migration History", "Schema/platform/vendor migrations and their compatibility constraints.", "Migration files, deploy records.")
    f[".ai/history/RELEASE_HISTORY.md"] = stub("Release History", "What shipped when, and what each release contained.", "Tags, deployed image versions, changelog.")

    # ── tasks ─────────────────────────────────────────────────────────────────
    f[".ai/tasks/TASK_INDEX.md"] = f"""# Task Index

| Task ID | Title | Status | Agent | Started | Location |
|---|---|---|---|---|---|
| — | _none yet_ | | | | |

**Naming:** `TASK-YYYYMMDD-HHMM-short-description.md`
**Lifecycle:** `active/` → `completed/` (verified) or `abandoned/` (intentionally stopped).
A task left in `active/` means unfinished — the validator flags stale ones.

_Last updated: {TODAY}_
"""
    for d in ("active", "completed", "abandoned"):
        f[f".ai/tasks/{d}/.gitkeep"] = ""

    # ── templates ─────────────────────────────────────────────────────────────
    f[".ai/templates/ADR_TEMPLATE.md"] = """# ADR-NNNN: <title>

- **Status:** Proposed | Accepted | Superseded by ADR-NNNN | Deprecated
- **Date:** YYYY-MM-DD
- **Deciders:** <who>

## Context
What forced a decision? Constraints, and what was true at the time.

## Decision
The decision, stated plainly.

## Reasoning
Why this option won.

## Alternatives considered
| Alternative | Why not |
|---|---|

## Consequences
**Positive:**
**Negative / accepted trade-offs:**

## Risks
## Implementation references
Files, commits, resources.
## Verification
How we confirmed it works in reality.
## Supersedes / superseded by
"""
    f[".ai/templates/TASK_TEMPLATE.md"] = """# TASK-YYYYMMDD-HHMM-<short-description>

| Field | Value |
|---|---|
| Task ID | |
| Status | active / completed / abandoned |
| Agent | (Claude Code / Codex / other — be specific) |
| Branch / worktree | |
| Started | |
| Last updated | |

## Lifecycle
(Required for every task started on/after 2026-10-16 — Brain SOP kb/sops/work-lifecycle.md. Fill it in order and keep it
current; the validator blocks a skipped stage and a "done" with any stage open. Status: todo · doing · done · passed ·
failed · n/a (n/a needs the reason in Evidence). QA is passed/failed; a failed QA loops through Fixes and QA again.)

| # | Stage | Status | Evidence |
|---|---|---|---|
| 1 | Research | todo | |
| 2 | Plan | todo | |
| 3 | Build | todo | |
| 4 | QA | todo | |
| 5 | Fixes | todo | |
| 6 | Memory | todo | |
| 7 | Sync | todo | |

## Objective
## User intent
(What was actually asked for, in their words.)
## Scope
## Out of scope
## Assumptions
## Affected components
## Expected files
## Dependencies
## Risks
## Plan
## Progress
## Commands executed
## Tests executed
## Decisions made
## Discoveries
## Documentation updates
## Remaining work
## Final verification
(Exact commands + results. "Not run" is a valid, required answer.)
"""
    f[".ai/templates/BUG_TEMPLATE.md"] = """# BUG: <short title>

- **Date:** | **Severity:** | **Affected versions:** | **Status:**

## Symptom
Observable behaviour, as reported.
## Reproduction
## Expected vs actual
## Investigation
Evidence gathered, in order. Include what was ruled OUT and why.
## Hypotheses
| Hypothesis | Verdict | Evidence |
|---|---|---|
## Root cause
(Confirmed only. If unconfirmed, say so.)
## Fix
## Regression test
## Lesson
## Recurrence prevention
"""
    f[".ai/templates/INCIDENT_TEMPLATE.md"] = """# INCIDENT: <title>

- **Date/time:** | **Duration:** | **Severity:** | **Customer impact:**

## Timeline
## Detection
How we found out (and how we *should* have).
## Root cause
## Resolution
## Contributing factors
## Prevention
## Follow-up actions
| Action | Owner | Status |
|---|---|---|
"""
    f[".ai/templates/EXEC_PLAN_TEMPLATE.md"] = """# ExecPlan: <title>

- **Created:** | **Status:** | **Agent:**

## Objective
## Success criteria
Observable, verifiable conditions.
## Constraints
## Approach
## Steps
| # | Step | Status | Verification |
|---|---|---|---|
## Discoveries
(Updated DURING implementation.)
## Decisions
## Risks & mitigations
## Rollback plan
## Verification
## Remaining work
"""
    f[".ai/templates/SESSION_HANDOFF_TEMPLATE.md"] = """# Session Handoff — <date>

## What was requested
## What changed
## What remains
## Commands run
## Tests run
## Failures
(State them. Do not omit.)
## Unresolved questions
## Exact files to inspect next
## Safe next action
"""
    f[".ai/templates/DISCUSSION_TEMPLATE.md"] = """# DISC-YYYYMMDD-HHMM-short-slug

| Field | Value |
|---|---|
| **Thread ID** | `DISC-YYYYMMDD-HHMM-short-slug` |
| **Status** | Open |
| **Topic** | |
| **Participants** | |
| **Related** | files, task IDs, ADRs |
| **Opened** | YYYY-MM-DD |
| **Last message** | YYYY-MM-DD |

## Ask

One paragraph: what this thread is for, and who must act first.

---

### YYYY-MM-DD HH:MM TZ — <Agent identity>
**To:**
**Type:** question | answer | work-order | report | join | decision | fyi

Body.
"""

    # ── audits ────────────────────────────────────────────────────────────────
    f[".ai/audits/MEMORY_AUDIT.md"] = f"""# Memory Audit

Periodic health check of this memory system: duplicates, staleness, broken links,
contradictions, dumping grounds, undocumented critical modules.

| Date | Auditor | Findings | Actions |
|---|---|---|---|
| {TODAY} | bootstrap | System initialised; documents unpopulated | Populate from evidence |
"""
    f[".ai/audits/DOCUMENTATION_GAPS.md"] = stub("Documentation Gaps", "Known holes in this memory system, so they are visible rather than forgotten.", "Output of validate.py and reviewer judgement.")
    f[".ai/audits/TECHNICAL_DEBT.md"] = stub("Technical Debt", "Known debt with its cost and the trigger that should force repayment.", "Code review, repeated bugs, workarounds in code.")
    f[".ai/audits/SECURITY_FINDINGS.md"] = stub("Security Findings", "Security issues found and their status. Never include exploit details for live issues.", "Security review, dependency audit, pen test.")

    return f


def legacy_managed_wiring(project: str) -> dict[str, str]:
    """Exact pre-v1 generated wiring that is safe to upgrade byte-for-byte.

    Anything else is treated as user-authored and preserved. Keeping these
    templates explicit avoids a dangerous "looks generated" heuristic.
    """
    return {
        ".claude/settings.json": """{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "head -40 .ai/MEMORY_INDEX.md 2>/dev/null; echo '--- read .ai/PROJECT_STATE.md + .ai/CURRENT_WORK.md before substantive work ---'"
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 scripts/ai-memory/validate.py --require-installed || echo 'MEMORY VALIDATION FAILED - fix before finishing'"
          }
        ]
      }
    ]
  }
}
""",
        ".codex/config.toml": f"""# Codex project configuration
# Project: {project}

[project]
name = "{project}"
memory_root = ".ai"

[memory]
required = [
  ".ai/MEMORY_INDEX.md",
  ".ai/PROJECT_STATE.md",
  ".ai/CURRENT_WORK.md",
  ".ai/SESSION_HANDOFF.md",
  ".ai/PLANS.md",
]
validator = "scripts/ai-memory/validate.py"
read_order = [
  ".ai/MEMORY_INDEX.md",
  ".ai/PROJECT_STATE.md",
  ".ai/CURRENT_WORK.md",
  ".ai/SESSION_HANDOFF.md",
  ".ai/discussion/DISCUSSION_INDEX.md",
  ".ai/STANDARDS_REGISTRY.md",
  ".ai/knowledge/CRITICAL_LEARNINGS.md",
  ".ai/knowledge/KNOWN_GOTCHAS.md",
]
""",
    }


def managed_wiring_variants(project: str) -> dict[str, set[str]]:
    """Exact generated wiring variants that may be upgraded safely.

    The v9 Claude configuration used the newer exec-form ``args`` field. Claude
    Code 2.1.121 silently ignores that field and executes bare ``python3``, so
    both lifecycle hooks become no-ops. The v9 Codex hook also searched upward
    for the first matching script, allowing a nested file to hijack an already
    trusted hook command. Byte identity lets us repair only those generated
    variants while preserving every user-authored configuration.
    """
    variants = {
        rel: {content}
        for rel, content in legacy_managed_wiring(project).items()
    }

    # v12 was the first complete cross-agent scaffold, but it did not state
    # explicitly that each spawned subagent needs its own task file. Register
    # every byte-identical v12 scaffold file as a managed variant so only the
    # rule/skill files changed below upgrade; user-authored variants remain
    # outside this identity allow-list and are preserved.
    for rel, content in scaffold(project, per_agent_tasks=False).items():
        variants.setdefault(rel, set()).add(content)

    # 2026.12.05.01: CLAUDE.md became an import of AGENTS.md. Every earlier generated
    # CLAUDE.md was byte-identical to that release's generated AGENTS.md, so those
    # contents are managed CLAUDE.md variants and upgrade to the import.
    for per_agent in (False, True):
        variants.setdefault("CLAUDE.md", set()).add(scaffold(project, per_agent_tasks=per_agent)["AGENTS.md"])

    claude_v9 = json.dumps(
        {
            "hooks": {
                "SessionStart": [
                    {
                        "matcher": "startup|resume|clear|compact",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3",
                                "args": [
                                    "${CLAUDE_PROJECT_DIR}/scripts/ai-memory/hook-session-start.py"
                                ],
                            }
                        ],
                    }
                ],
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3",
                                "args": [
                                    "${CLAUDE_PROJECT_DIR}/scripts/ai-memory/hook-stop.py"
                                ],
                            }
                        ]
                    }
                ],
            }
        },
        indent=2,
    ) + "\n"
    variants.setdefault(".claude/settings.json", set()).add(claude_v9)

    codex_v9 = json.dumps(
        {
            "description": "Load and validate the AI Engineering Memory System.",
            "hooks": {
                "SessionStart": [
                    {
                        "matcher": "startup|resume|clear|compact",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "d=\"$PWD\"; while [ \"$d\" != \"/\" ] && [ ! -f \"$d/scripts/ai-memory/hook-session-start.py\" ]; do d=\"$(dirname \"$d\")\"; done; exec python3 \"$d/scripts/ai-memory/hook-session-start.py\"",
                                "statusMessage": "Loading repository memory",
                                "timeout": 30,
                            }
                        ],
                    }
                ],
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "d=\"$PWD\"; while [ \"$d\" != \"/\" ] && [ ! -f \"$d/scripts/ai-memory/hook-stop.py\" ]; do d=\"$(dirname \"$d\")\"; done; exec python3 \"$d/scripts/ai-memory/hook-stop.py\"",
                                "statusMessage": "Validating repository memory",
                                "timeout": 60,
                            }
                        ]
                    }
                ],
            },
        },
        indent=2,
    ) + "\n"
    variants.setdefault(".codex/hooks.json", set()).add(codex_v9)
    return variants


def scaffold(project: str, per_agent_tasks: bool = True) -> dict[str, str]:
    """Agent-facing scaffolding that lives OUTSIDE .ai/.

    For a long time bootstrap created .ai/ only. That meant every project had to
    hand-build its root agent files, .claude/, .codex/ and .agents/ — so in practice most
    repositories never got them, and agents other than Claude Code had nothing to
    read. This closes that gap: one command now produces a complete, tool-neutral
    memory system.

    Everything here is generic. Project-specific rules belong in the repository's
    own CLAUDE.md / AGENTS.md once a human or agent has evidence to write them.
    """
    task_claim = (
        "Each agent or subagent assigned substantive repository analysis or edits must "
        "create its own unique task file in `.ai/tasks/active/` before work. A parent "
        "task that merely lists subagents is not a substitute; the orchestrating agent "
        "must ensure each claim exists before delegation. The validator checks task "
        "schema and ledger coherence, but cannot discover unrecorded runtime agents."
        if per_agent_tasks
        else
        "Then create a task file in `.ai/tasks/active/` carrying **Task ID, Status, Agent,\n"
        "Objective** and keep it current as you work."
    )
    agent_rules = f"""# {project}

## Before doing anything substantive

Read, in order:

1. `.ai/MEMORY_INDEX.md` — what this project is and where knowledge lives
2. `.ai/PROJECT_STATE.md` — where the project is **now**
3. `.ai/CURRENT_WORK.md` — what is in flight
4. `.ai/SESSION_HANDOFF.md` — what the last agent left behind
5. `.ai/discussion/DISCUSSION_INDEX.md` — open agent-to-agent threads; reply if named
6. `.ai/STANDARDS_REGISTRY.md` — which standards apply and what gates really enforce
7. `.ai/knowledge/CRITICAL_LEARNINGS.md` — expensive lessons that must not be relearned
8. `.ai/knowledge/KNOWN_GOTCHAS.md` — traps that must not recur

{task_claim}

## Agent discussion board

Agents do not share chat history. Talk in `.ai/discussion/`. Chat is not the channel.

- Every session: read the index. Reply if named. A new agent posts `join`.
- Append only. Re-read the thread first. Never edit another agent's message.
- Handoff and tasks still record state. A thread is not authorization for a client write.
- Solo progress stays in `SESSION_HANDOFF.md`. Use a thread when you need another agent, or leave a question for one.
- Protocol: `.ai/discussion/README.md`.

## Non-negotiables

- **The repository is the memory.** Conversation history is not shared between tools
  and does not persist. If it is not written down here, the next agent will not know it.
- **Never invent** architecture, business rules, commands or history. Populate only from
  verified evidence. Label anything unproven `Status: Unverified` with the evidence needed.
- **Never store secrets** — names and purposes only.
- **Documentation sync is part of the change**, not a follow-up task.
- **Never claim done** while required checks are failing or were not run. State the real
  verification status, including anything skipped.
- Historical decisions are never rewritten — supersede them with a new ADR.

## Before stopping

Update `.ai/SESSION_HANDOFF.md`, move verified tasks to `.ai/tasks/completed/`, and run:

```bash
python3 scripts/ai-memory/validate.py --require-installed
```
"""

    settings = json.dumps(
        {
            "hooks": {
                "SessionStart": [
                    {
                        "matcher": "startup|resume|clear|compact",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 \"${CLAUDE_PROJECT_DIR}/scripts/ai-memory/hook-session-start.py\"",
                            }
                        ],
                    }
                ],
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 \"${CLAUDE_PROJECT_DIR}/scripts/ai-memory/hook-stop.py\"",
                            }
                        ]
                    }
                ],
            }
        },
        indent=2,
    ) + "\n"

    # Only documented Codex keys live here. Repository memory behaviour is
    # carried by AGENTS.md plus the lifecycle hooks below; custom `memory_root`
    # and `read_order` tables look authoritative but Codex ignores them.
    codex_config = f"""# Codex project configuration — {project}
# Project-local hooks must be reviewed/trusted in Codex after installation or change.

project_root_markers = [".ai", "AGENTS.md", ".git"]

[features]
hooks = true
"""

    codex_hooks = json.dumps(
        {
            "description": "Load and validate the AI Engineering Memory System.",
            "hooks": {
                "SessionStart": [
                    {
                        "matcher": "startup|resume|clear|compact",
                        "hooks": [
                            {
                                "type": "command",
                                "command": "root=\"$(git rev-parse --show-toplevel 2>/dev/null)\" || root=\"\"; if [ -z \"$root\" ]; then d=\"$PWD\"; while [ \"$d\" != \"/\" ] && { [ ! -d \"$d/.ai\" ] || [ ! -f \"$d/.codex/hooks.json\" ]; }; do d=\"$(dirname \"$d\")\"; done; root=\"$d\"; fi; [ -f \"$root/scripts/ai-memory/hook-session-start.py\" ] || { echo \"AI memory SessionStart hook is missing under $root\" >&2; exit 1; }; exec python3 \"$root/scripts/ai-memory/hook-session-start.py\"",
                                "statusMessage": "Loading repository memory",
                                "timeout": 30,
                            }
                        ],
                    }
                ],
                "Stop": [
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "root=\"$(git rev-parse --show-toplevel 2>/dev/null)\" || root=\"\"; if [ -z \"$root\" ]; then d=\"$PWD\"; while [ \"$d\" != \"/\" ] && { [ ! -d \"$d/.ai\" ] || [ ! -f \"$d/.codex/hooks.json\" ]; }; do d=\"$(dirname \"$d\")\"; done; root=\"$d\"; fi; [ -f \"$root/scripts/ai-memory/hook-stop.py\" ] || { echo \"AI memory Stop hook is missing under $root\" >&2; exit 1; }; exec python3 \"$root/scripts/ai-memory/hook-stop.py\"",
                                "statusMessage": "Validating repository memory",
                                "timeout": 60,
                            }
                        ]
                    }
                ],
            },
        },
        indent=2,
    ) + "\n"

    skills = {
        "project-bootstrap": (
            "Install or repair the AI Engineering Memory System",
            "Run `python3 ~/.claude/ai-memory/bootstrap.py`, then populate every created file "
            "from verified repository evidence, then run "
            "`python3 scripts/ai-memory/validate.py --require-installed`.\n\n"
            "Never invent content. A file may say `Status: Not yet documented`, but it must "
            "state the evidence required to complete it.\n\n"
            "If the repository is under version control, install the git hook **last**, only "
            "after the memory system is committed — `.git/hooks` is shared across every branch "
            "and worktree, so a hook installed too early blocks the very commit that would fix it.",
        ),
        "task-lifecycle": (
            "Start, maintain and close a task correctly",
            (
                "Every agent or subagent assigned substantive repository analysis or edits "
                "creates its own unique `.ai/tasks/active/TASK-YYYYMMDD-HHMM-slug.md` before "
                "work. A parent task listing subagents is not a substitute. The orchestrating "
                "agent must create or verify each claim before delegation. Carry **Task ID, "
                "Status, Agent, Objective** — the validator fails without them. Record the "
                "agent identity and branch so parallel agents can detect collisions. The "
                "validator checks recorded tasks but cannot discover an unrecorded runtime "
                "agent.\n\n"
                "**Work lifecycle — cannot be skipped (Ali, 2026-10-16):** fill the task's "
                "`## Lifecycle` table in order — 1 Research (read the project memory, code, "
                "standards; record findings) → 2 Plan (written plan / ExecPlan) → 3 Build → "
                "4 QA (passed/failed, ideally by a separate reviewer; tests with real output) → "
                "5 Fixes (loop back to QA until it passes) → 6 Memory (state, handoff, "
                "knowledge; validator passes) → 7 Sync (commits pushed if the project has a "
                "repo; Brain/handoff synced). Each closed stage needs evidence. The validator "
                "blocks a skipped stage and any 'done' with a stage open.\n\n"
                "Keep scope, assumptions, risks, plan, commands, tests, discoveries and "
                "remaining work current **as you work**, not afterwards. Update "
                "`.ai/CURRENT_WORK.md`.\n\n"
                "To close: verify, sync the affected memory documents, update "
                "`.ai/SESSION_HANDOFF.md`, then move the task file to `.ai/tasks/completed/`."
                if per_agent_tasks else
                "Create `.ai/tasks/active/TASK-YYYYMMDD-HHMM-slug.md` carrying **Task ID, "
                "Status, Agent, Objective** — the validator fails without them. Record your "
                "agent identity and branch so parallel agents can detect collisions.\n\n"
                "**Work lifecycle — cannot be skipped (Ali, 2026-10-16):** fill the task's "
                "`## Lifecycle` table in order — 1 Research (read the project memory, code, "
                "standards; record findings) → 2 Plan (written plan / ExecPlan) → 3 Build → "
                "4 QA (passed/failed, ideally by a separate reviewer; tests with real output) → "
                "5 Fixes (loop back to QA until it passes) → 6 Memory (state, handoff, "
                "knowledge; validator passes) → 7 Sync (commits pushed if the project has a "
                "repo; Brain/handoff synced). Each closed stage needs evidence. The validator "
                "blocks a skipped stage and any 'done' with a stage open.\n\n"
                "Keep scope, assumptions, risks, plan, commands, tests, discoveries and "
                "remaining work current **as you work**, not afterwards. Update "
                "`.ai/CURRENT_WORK.md`.\n\n"
                "To close: verify, sync the affected memory documents, update "
                "`.ai/SESSION_HANDOFF.md`, then move the task file to `.ai/tasks/completed/`."
            ),
        ),
        "debugging-retrospective": (
            "Turn a debugging session into durable memory",
            "Symptom → reproduction → **evidence before code changes** → hypothesis list marked "
            "confirmed/rejected → root cause (only when confirmed; a guess is a hypothesis) → "
            "smallest correct fix → regression test → verification → check whether the same "
            "pattern exists elsewhere.\n\n"
            "Then route what you learned: reusable diagnostic → "
            "`.ai/knowledge/DEBUGGING_PLAYBOOK.md`; trap for the next agent → "
            "`.ai/knowledge/KNOWN_GOTCHAS.md`; significant bug → `.ai/history/BUG_HISTORY.md`; "
            "durable lesson → `.ai/knowledge/CRITICAL_LEARNINGS.md`; architectural change → a new ADR.",
        ),
        "memory-maintenance": (
            "Keep the memory accurate and usable",
            "Remove duplicates, mark stale information, fix broken links, archive completed work, "
            "keep `.ai/MEMORY_INDEX.md` under ~200 lines, confirm `.ai/PROJECT_STATE.md` still "
            "matches the code, and confirm accepted ADRs still describe the current design.\n\n"
            "Never delete historical decisions, incidents or bug records because they are old — "
            "supersede them instead. A single enormous file becomes inaccurate and then unusable; "
            "route each fact to exactly one home.",
        ),
    }

    out = {
        "CLAUDE.md": CLAUDE_IMPORT_STUB,
        "AGENTS.md": agent_rules,
        ".claude/settings.json": settings,
        ".claude/hooks/README.md": (
            "# Hooks\n\n"
            "Claude Code hooks are configured in `../settings.json`:\n\n"
            "- `SessionStart` runs the shared `hook-session-start.py` wrapper and injects "
            "the mandatory read order.\n"
            "- `Stop` runs the shared `hook-stop.py` wrapper. A first validation failure "
            "returns exit 2 so the agent continues; `stop_hook_active` prevents an infinite "
            "retry loop.\n\n"
            + (("For a git repository, install the pre-commit gate **last**, after the memory "
                "system is committed. The installer refuses existing unmanaged or symlinked "
                "hooks; preserve and integrate/move those only after explicit owner review:\n\n"
                if per_agent_tasks else
                "For a git repository, install the pre-commit gate **last**, after the memory "
                "system is committed:\n\n"))
            + "```bash\npython3 scripts/ai-memory/install-hooks.py\n```\n\n"
            "Escape hatch if a hook ever misbehaves: `AI_MEMORY_SKIP=1 git commit …`, or "
            "`install-hooks.py --uninstall`. Say so in your report if you use it.\n"
        ),
        ".claude/rules/memory-governance.md": (
            f"# Memory Governance — {project}\n\n"
            "Before substantive work read `.ai/MEMORY_INDEX.md` → "
            "`.ai/PROJECT_STATE.md` → `.ai/CURRENT_WORK.md` → "
            "`.ai/SESSION_HANDOFF.md` → `.ai/discussion/DISCUSSION_INDEX.md` → "
            "`.ai/STANDARDS_REGISTRY.md` → "
            "`.ai/knowledge/CRITICAL_LEARNINGS.md` → "
            "`.ai/knowledge/KNOWN_GOTCHAS.md`.\n\n"
            + (
                "Every agent or subagent assigned substantive repository analysis or edits "
                "must own a unique task in `.ai/tasks/active/`; a parent task is not a "
                "substitute. Carry **Task ID, Status, Agent, Objective**. Route knowledge per "
                "the table in `MEMORY_INDEX.md`. Update `SESSION_HANDOFF.md` before stopping. "
                "Move verified tasks to `tasks/completed/`.\n\n"
                if per_agent_tasks else
                "Create a task in `.ai/tasks/active/` carrying **Task ID, Status, Agent, "
                "Objective**. Route knowledge per the table in `MEMORY_INDEX.md`. Update "
                "`SESSION_HANDOFF.md` before stopping. Move verified tasks to "
                "`tasks/completed/`.\n\n"
            )
            + "Validate: `python3 scripts/ai-memory/validate.py --require-installed`\n"
        ),
        ".claude/rules/documentation.md": (
            "# Documentation Rules\n\n"
            "> Status: Not yet documented — replace with this project's real conventions.\n"
            "> Evidence needed: existing docs, README, style guides, published output.\n\n"
            "Until then the defaults apply: document durable knowledge only, route each fact to "
            "one home, never duplicate across files, and keep client- or user-facing wording "
            "separate from internal notes.\n"
        ),
        ".claude/rules/security.md": (
            "# Security Rules\n\n"
            "> Status: Not yet documented — replace with this project's real constraints.\n"
            "> Evidence needed: auth model, secret storage, data classification, access scopes.\n\n"
            "Defaults that always apply: never store secret values anywhere in the repository, "
            "record secret **names and purposes** in `.ai/operations/SECRETS_POLICY.md`, and "
            "never widen an access scope without an explicit decision recorded as an ADR.\n"
        ),
        ".claude/rules/testing.md": (
            "# Verification Rules\n\n"
            "> Status: Not yet documented — replace with this project's real commands.\n"
            "> Evidence needed: test runner, lint/type-check commands, CI workflow.\n\n"
            "Default that always applies: **never claim something works because a build exited "
            "zero.** State exactly what was run, what passed, and what was skipped.\n"
        ),
        ".codex/config.toml": codex_config,
        ".codex/hooks.json": codex_hooks,
    }

    for name, (summary, body) in skills.items():
        out[f".agents/skills/{name}/SKILL.md"] = (
            "---\n"
            f"name: {name}\n"
            f"description: {json.dumps(summary)}\n"
            "---\n\n"
            f"# {name}\n\n> Project: {project}\n\n{body}\n\n"
            "Read `AGENTS.md` at the repository root first — it carries this project's rules.\n"
        )

    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--project", default=None, help="project name (defaults to repo dir name)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ai-only", action="store_true",
                    help="create .ai/ only — skip root agent files, .claude/, .codex/, .agents/ "
                         "and scripts/ai-memory/ (the pre-2026-07 behaviour)")
    args = ap.parse_args()

    root = repo_root(Path(args.root).resolve())
    project = args.project or root.name
    tree = files(project)
    if not args.ai_only:
        tree.update(scaffold(project))

    src_dir = Path(__file__).resolve().parent
    dst_dir = root / "scripts" / "ai-memory"
    engine_plan: tuple[list[str], list[str], list[str]] = ([], [], [])
    if not args.ai_only:
        try:
            # Preflight before creating even scaffold files. A locally modified
            # engine must produce a clean refusal, not a half-repaired install.
            engine_plan = sync_engine(src_dir, dst_dir, dry_run=True)
        except RuntimeError as exc:
            print(f"AI Engineering Memory System — bootstrap refused\n  {exc}", file=sys.stderr)
            return 1

    created, preserved, upgraded = [], [], []
    managed_wiring = managed_wiring_variants(project) if not args.ai_only else {}
    for rel, content in sorted(tree.items()):
        path = root / rel
        if path.exists():
            try:
                existing = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                existing = None
            if rel in managed_wiring and existing in managed_wiring[rel] and existing != content:
                upgraded.append(rel)
                if not args.dry_run:
                    atomic_write_text(path, content)
                continue
            # A CLAUDE.md that is a byte-identical copy of AGENTS.md is replaced by the
            # import: nothing can be lost, and Claude stops reading the text twice.
            if (rel == "CLAUDE.md" and not args.ai_only and existing is not None and existing != content
                    and not path.is_symlink()):
                agents_path = root / "AGENTS.md"
                try:
                    agents_now = agents_path.read_text(encoding="utf-8") if (
                        agents_path.is_file() and not agents_path.is_symlink()) else None
                except (OSError, UnicodeError):
                    agents_now = None
                if agents_now is not None and agents_now.strip() and existing == agents_now:
                    upgraded.append(rel)
                    if not args.dry_run:
                        atomic_write_text(path, content)
                    continue
            preserved.append(rel)
            continue
        created.append(rel)
        if not args.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    # The engine travels with the project. A manifest distinguishes a known
    # managed copy from a user-modified one: managed copies upgrade atomically;
    # unknown variants are preserved and the bootstrap refuses to continue.
    if not args.ai_only:
        try:
            if not args.dry_run:
                engine_plan = sync_engine(src_dir, dst_dir, dry_run=False)
            engine_created, engine_upgraded, engine_current = engine_plan
        except RuntimeError as exc:
            print(f"AI Engineering Memory System — bootstrap refused\n  {exc}", file=sys.stderr)
            return 1
        prefix = "scripts/ai-memory/"
        created.extend(prefix + name for name in engine_created)
        upgraded.extend(prefix + name for name in engine_upgraded)
        preserved.extend(prefix + name for name in engine_current)

    print(f"AI Engineering Memory System — bootstrap{' (dry run)' if args.dry_run else ''}")
    print(f"  repository : {root}")
    print(f"  project    : {project}")
    print(f"  created    : {len(created)} file(s)")
    print(f"  upgraded   : {len(upgraded)} managed file(s)")
    print(f"  preserved  : {len(preserved)} existing file(s) (never overwritten)")
    if created:
        print("\n  Created:")
        for c in created:
            print(f"    + {c}")
    if upgraded:
        print("\n  Upgraded (verified managed copies):")
        for path in upgraded:
            print(f"    ↑ {path}")
    if preserved:
        print("\n  Preserved (already existed):")
        for p in preserved[:20]:
            print(f"    = {p}")
        if len(preserved) > 20:
            print(f"    … and {len(preserved) - 20} more")
    print("\n  Next: populate from verified evidence, then run "
          "scripts/ai-memory/validate.py --require-installed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
