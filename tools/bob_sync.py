#!/usr/bin/env python3
"""Sync vendored Bob core files into a project repo.

This is a practical starter implementation for the sync contract described in:
- docs/process/core-project-separation-and-sync.md

It supports:
- init
- status
- pull
- resolve
- verify

Design goals:
- Allow direct local edits in vendored files.
- Preserve project edits via 3-way merge on pull.
- Track provenance and checksums in a manifest.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

MANIFEST_PATH = Path(".bob-core/sync/manifest.json")
REPORT_PATH = Path(".bob-core/sync/report.md")
BASE_ROOT = Path(".bob-core/sync/base")
CACHE_LOCAL_ROOT = Path(".bob-core/sync/cache/local")
CACHE_UPSTREAM_ROOT = Path(".bob-core/sync/cache/upstream")

DEFAULT_SYNC_PATHS = [
    "agents",
    "docs/process",
    "templates",
    ".github/copilot-instructions.md",
]


@dataclasses.dataclass
class FileEntry:
    source: str
    target: str
    mode: str
    baseChecksum: str
    localChecksum: str
    upstreamChecksum: str
    lastMergedFrom: str
    conflict: bool


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def canonicalize_for_checksum(data: bytes) -> bytes:
    """Normalize textual content for cross-platform stable checksums.

    - For UTF-8 text files, normalize newlines to LF before hashing.
    - For binary/non-UTF8 payloads, hash raw bytes.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def content_checksum(data: bytes) -> str:
    return sha256_bytes(canonicalize_for_checksum(data))


def read_bytes(path: Path) -> bytes:
    return path.read_bytes() if path.exists() else b""


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def save_manifest(manifest: Dict[str, Any]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def iter_source_files(core_root: Path, rel_path: str) -> List[Tuple[str, Path]]:
    src = core_root / rel_path
    files: List[Tuple[str, Path]] = []
    if src.is_file():
        files.append((rel_path.replace("\\", "/"), src))
        return files
    if src.is_dir():
        for p in sorted(src.rglob("*")):
            if p.is_file():
                rel = p.relative_to(core_root).as_posix()
                files.append((rel, p))
    return files


def source_to_target(source_rel: str) -> Path:
    return Path(".bob-core") / Path(source_rel)


def source_to_base(source_rel: str) -> Path:
    return BASE_ROOT / Path(source_rel)


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def copy_with_checksum(src: Path, dst: Path) -> str:
    data = src.read_bytes()
    ensure_parent(dst)
    dst.write_bytes(data)
    return content_checksum(data)


def build_manifest(core_url: str, tracked_ref: str, resolved_commit: str, entries: List[FileEntry]) -> Dict[str, Any]:
    return {
        "coreRepo": {
            "url": core_url,
            "trackedRef": tracked_ref,
            "resolvedCommit": resolved_commit,
            "updatedAtUtc": utc_now(),
        },
        "paths": [dataclasses.asdict(e) for e in entries],
        "policy": {
            "allowDirectEdits": True,
            "failOnConflict": True,
            "requireManifestUpdate": True,
        },
    }


def run_git_merge_file(local: bytes, base: bytes, upstream: bytes) -> Tuple[bytes, bool]:
    tmp = Path(".bob-core/sync/.tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    local_f = tmp / "local.tmp"
    base_f = tmp / "base.tmp"
    upstream_f = tmp / "upstream.tmp"
    local_f.write_bytes(local)
    base_f.write_bytes(base)
    upstream_f.write_bytes(upstream)

    cmd = ["git", "merge-file", "-p", str(local_f), str(base_f), str(upstream_f)]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=False)
    except FileNotFoundError:
        # Fallback conflict marker merge if git is unavailable.
        merged = (
            b"<<<<<<< LOCAL\n"
            + local
            + b"\n=======\n"
            + upstream
            + b"\n>>>>>>> UPSTREAM\n"
        )
        return merged, True

    merged = proc.stdout
    conflict = proc.returncode != 0
    return merged, conflict


def cmd_init(args: argparse.Namespace) -> int:
    core_root = Path(args.core_path).resolve()
    if not core_root.exists():
        print(f"ERROR: core path does not exist: {core_root}")
        return 2

    entries: List[FileEntry] = []

    for rel in DEFAULT_SYNC_PATHS:
        for source_rel, source_abs in iter_source_files(core_root, rel):
            target = source_to_target(source_rel)
            base = source_to_base(source_rel)

            upstream_checksum = copy_with_checksum(source_abs, target)
            base_checksum = copy_with_checksum(source_abs, base)

            entries.append(
                FileEntry(
                    source=source_rel,
                    target=target.as_posix(),
                    mode="tracked",
                    baseChecksum=base_checksum,
                    localChecksum=upstream_checksum,
                    upstreamChecksum=upstream_checksum,
                    lastMergedFrom=args.ref,
                    conflict=False,
                )
            )

    manifest = build_manifest(
        core_url=args.core_url,
        tracked_ref=args.ref,
        resolved_commit=args.ref,
        entries=entries,
    )
    save_manifest(manifest)
    write_text(REPORT_PATH, f"# Bob Sync Report\n\n- Time: {utc_now()}\n- Action: init\n- Files tracked: {len(entries)}\n")

    print(f"Initialized sync with {len(entries)} files.")
    return 0


def cmd_status(_: argparse.Namespace) -> int:
    manifest = load_manifest()
    local_only = []
    conflicts = []

    for e in manifest.get("paths", []):
        target = Path(e["target"])
        current = content_checksum(read_bytes(target))
        if current != e.get("localChecksum", ""):
            local_only.append(e["target"])
        if e.get("conflict", False):
            conflicts.append(e["target"])

    print("Bob sync status")
    print(f"- tracked files: {len(manifest.get('paths', []))}")
    print(f"- local edits: {len(local_only)}")
    print(f"- unresolved conflicts: {len(conflicts)}")

    if local_only:
        print("\nLocal edits:")
        for p in local_only:
            print(f"  - {p}")

    if conflicts:
        print("\nConflicts:")
        for p in conflicts:
            print(f"  - {p}")

    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    core_root = Path(args.core_path).resolve()
    if not core_root.exists():
        print(f"ERROR: core path does not exist: {core_root}")
        return 2

    manifest = load_manifest()
    conflict_count = 0
    merged_count = 0

    for e in manifest.get("paths", []):
        source = core_root / e["source"]
        target = Path(e["target"])
        base = source_to_base(e["source"])

        if not source.exists():
            print(f"WARN: missing upstream source, skipping: {source}")
            continue

        local_b = read_bytes(target)
        base_b = read_bytes(base)
        upstream_b = read_bytes(source)

        # Cache snapshots to support explicit resolve.
        write_bytes(CACHE_LOCAL_ROOT / e["source"], local_b)
        write_bytes(CACHE_UPSTREAM_ROOT / e["source"], upstream_b)

        merged_b, conflict = run_git_merge_file(local_b, base_b, upstream_b)
        write_bytes(target, merged_b)
        write_bytes(base, upstream_b)

        e["baseChecksum"] = content_checksum(upstream_b)
        e["localChecksum"] = content_checksum(read_bytes(target))
        e["upstreamChecksum"] = content_checksum(upstream_b)
        e["lastMergedFrom"] = args.ref
        e["conflict"] = conflict

        if conflict:
            conflict_count += 1
        else:
            merged_count += 1

    manifest["coreRepo"]["trackedRef"] = args.ref
    manifest["coreRepo"]["resolvedCommit"] = args.ref
    manifest["coreRepo"]["updatedAtUtc"] = utc_now()
    save_manifest(manifest)

    report = [
        "# Bob Sync Report",
        "",
        f"- Time: {utc_now()}",
        "- Action: pull",
        f"- Target ref: {args.ref}",
        f"- Merged clean: {merged_count}",
        f"- Conflicts: {conflict_count}",
    ]
    write_text(REPORT_PATH, "\n".join(report) + "\n")

    print(f"Pull completed. Clean merges: {merged_count}, conflicts: {conflict_count}")
    return 1 if conflict_count > 0 else 0


def cmd_resolve(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    target_path = Path(args.path).as_posix()
    match = None
    for e in manifest.get("paths", []):
        if Path(e["target"]).as_posix() == target_path:
            match = e
            break

    if not match:
        print(f"ERROR: path not found in manifest: {args.path}")
        return 2

    source_rel = match["source"]
    target = Path(match["target"])
    local_cache = CACHE_LOCAL_ROOT / source_rel
    upstream_cache = CACHE_UPSTREAM_ROOT / source_rel

    chosen = local_cache if args.accept == "local" else upstream_cache
    if not chosen.exists():
        print(f"ERROR: cached file missing for resolve: {chosen}")
        return 2

    write_bytes(target, chosen.read_bytes())
    match["localChecksum"] = content_checksum(read_bytes(target))
    match["conflict"] = False
    manifest["coreRepo"]["updatedAtUtc"] = utc_now()
    save_manifest(manifest)

    print(f"Resolved {target} by accepting {args.accept}.")
    return 0


def cmd_refresh_local_checksums(_: argparse.Namespace) -> int:
    manifest = load_manifest()
    updated = 0
    missing = 0

    for e in manifest.get("paths", []):
        target = Path(e["target"])
        if not target.exists():
            missing += 1
            continue
        e["localChecksum"] = content_checksum(read_bytes(target))
        updated += 1

    manifest["coreRepo"]["updatedAtUtc"] = utc_now()
    save_manifest(manifest)
    print(f"Refreshed local checksums for {updated} files. Missing targets: {missing}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    if not MANIFEST_PATH.exists():
        if args.require_manifest:
            print(f"ERROR: required manifest missing: {MANIFEST_PATH}")
            return 2
        print("No sync manifest found; skipping verify.")
        return 0

    manifest = load_manifest()
    failures: List[str] = []

    for e in manifest.get("paths", []):
        target = Path(e["target"])
        if not target.exists():
            failures.append(f"Missing target: {target}")
            continue

        current = content_checksum(read_bytes(target))
        if e.get("conflict", False):
            failures.append(f"Unresolved conflict: {target}")

        if current != e.get("localChecksum", ""):
            failures.append(f"Manifest out of date for target: {target}")

        if e.get("mode") == "upstream-only" and current != e.get("upstreamChecksum", ""):
            failures.append(f"Policy violation (upstream-only edited): {target}")

    if failures:
        print("Verify failed:")
        for f in failures:
            print(f"- {f}")
        return 1

    print("Verify passed.")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Bob core/project sync tool")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize vendored sync state")
    p_init.add_argument("--core-path", required=True, help="Local path to bob-core checkout")
    p_init.add_argument("--core-url", default="https://github.com/<owner>/bob-core.git")
    p_init.add_argument("--ref", required=True, help="Tag or commit SHA")
    p_init.set_defaults(func=cmd_init)

    p_status = sub.add_parser("status", help="Show sync status")
    p_status.set_defaults(func=cmd_status)

    p_pull = sub.add_parser("pull", help="Pull updates from bob-core and merge")
    p_pull.add_argument("--core-path", required=True, help="Local path to bob-core checkout")
    p_pull.add_argument("--ref", required=True, help="Tag or commit SHA")
    p_pull.set_defaults(func=cmd_pull)

    p_resolve = sub.add_parser("resolve", help="Resolve one conflicted file by selection")
    p_resolve.add_argument("--accept", required=True, choices=["local", "upstream"])
    p_resolve.add_argument("--path", required=True, help="Vendored target path")
    p_resolve.set_defaults(func=cmd_resolve)

    p_verify = sub.add_parser("verify", help="Validate manifest and conflict state")
    p_verify.add_argument("--require-manifest", action="store_true")
    p_verify.set_defaults(func=cmd_verify)

    p_refresh = sub.add_parser(
        "refresh-local-checksums",
        help="Recompute local checksums in manifest from current working tree",
    )
    p_refresh.set_defaults(func=cmd_refresh_local_checksums)

    return p


def main() -> int:
    args = parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
