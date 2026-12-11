#!/usr/bin/env python3
"""Read-only inventory of top-level LEGION agent-like project folders.

This tool never enrolls, edits, starts, stops, moves, or deletes an asset.
It distinguishes project evidence from an actual EPOCH-enrolled agent.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from epoch_core import parse_agent_manifest

PREFIXES = ("agent-", "mini-bot", "minibot-", "clawdbot", "hermes", "openclaw")
SOURCE_SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".go", ".rs"}
CONFIG_NAMES = {"pyproject.toml", "requirements.txt", "package.json", "Dockerfile", "Cargo.toml", "go.mod"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


def inspect_folder(folder: Path) -> dict:
    children = []
    try:
        for child in sorted(folder.iterdir(), key=lambda p: p.name)[:250]:
            if child.is_symlink():
                continue
            try:
                if child.is_file():
                    children.append({"name": child.name, "kind": "file", "suffix": child.suffix.lower()})
                elif child.is_dir():
                    children.append({"name": child.name, "kind": "directory", "suffix": ""})
            except OSError:
                continue
    except OSError:
        children = []

    names = {x["name"] for x in children}
    source_files = sorted(x["name"] for x in children
                          if x["kind"] == "file" and x["suffix"] in SOURCE_SUFFIXES)
    has_readme = any(n.lower().startswith("readme") for n in names)
    has_tests = any("test" in n.lower() for n in names)
    has_config = bool(names & CONFIG_NAMES)
    has_git = (folder / ".git").exists() and not (folder / ".git").is_symlink()

    if folder.name == "agent-graveyard":
        classification = "ARCHIVE_CONTAINER"
        manifest_state = "not_applicable"
    else:
        manifest, manifest_state = parse_agent_manifest(folder)
        if manifest is not None:
            classification = "ENROLLED_MANIFEST_VALID"
        elif (folder / "legion-epoch.json").exists():
            classification = "MANIFEST_INVALID"
        elif source_files and has_readme and has_tests and (has_config or has_git):
            classification = "IMPLEMENTATION_CANDIDATE"
        elif source_files:
            classification = "SOURCE_PRESENT_UNQUALIFIED"
        elif has_readme:
            classification = "DOCUMENTATION_ONLY"
        else:
            classification = "PLACEHOLDER_OR_UNKNOWN"

    inventory_digest = hashlib.sha256(
        json.dumps(children, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "id": folder.name,
        "classification": classification,
        "manifest_state": manifest_state,
        "top_level_entries": len(children),
        "source_files": source_files,
        "has_readme": has_readme,
        "has_tests": has_tests,
        "has_config": has_config,
        "has_git": has_git,
        "inventory_sha256": inventory_digest,
    }


def scan_assets(home: Path | tuple[Path, ...] | list[Path]) -> dict:
    """Inventory agent-like project folders across one or more roots.

    A directory is a project asset, not a proven agent. Duplicate names at
    different roots remain separate path records and are explicitly grouped.
    """
    roots = (home,) if isinstance(home, Path) else tuple(Path(x) for x in home)
    if not roots:
        raise ValueError("at least one inventory root is required")
    normalized = []
    seen_roots = set()
    for root in roots:
        root = Path(root).expanduser()
        try:
            canonical_root = root.resolve(strict=True)
        except OSError:
            continue
        if not canonical_root.is_dir() or canonical_root in seen_roots:
            continue
        seen_roots.add(canonical_root)
        normalized.append(canonical_root)

    records = []
    for root in normalized:
        try:
            folders = sorted(root.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for folder in folders:
            if (not folder.name.startswith(PREFIXES) or not ID_RE.fullmatch(folder.name)
                    or not folder.is_dir() or folder.is_symlink()):
                continue
            row = inspect_folder(folder)
            row["source_root"] = str(root)
            row["path"] = str(folder)
            records.append(row)

    records.sort(key=lambda row: (row["id"], row["source_root"]))
    counts = Counter(x["classification"] for x in records)
    by_root = {}
    for root in normalized:
        rows = [x for x in records if x["source_root"] == str(root)]
        by_root[str(root)] = {
            "path_count": len(rows),
            "classification_counts": dict(sorted(Counter(x["classification"] for x in rows).items())),
        }
    by_id = {}
    for row in records:
        by_id.setdefault(row["id"], []).append(row["path"])
    duplicate_groups = {
        ident: paths for ident, paths in sorted(by_id.items()) if len(paths) > 1
    }
    return {
        "schema": "legion-epoch-asset-audit/0.2",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "read_only_multi_root_metadata_inventory",
        "enrollment_performed": False,
        "runtime_verification_performed": False,
        "production_mutations": False,
        "scanned_root": [str(root) for root in normalized],
        "root_summaries": by_root,
        "total": len(records),
        "unique_directory_names": len(by_id),
        "duplicate_name_groups": len(duplicate_groups),
        "duplicate_names": duplicate_groups,
        "counts": dict(sorted(counts.items())),
        "records": records,
    }


def _atomic_private_write(path: Path, payload: str) -> None:
    """Replace one JSON artifact atomically with owner-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError(f"refusing symlink output: {path}")
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def write_reports(report: dict, root: Path) -> dict:
    """Write an immutable timestamped receipt and refresh the dashboard latest pointer."""
    out_dir = root / "evidence" / "reviews"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    out = out_dir / f"asset-enrollment-audit-{stamp}.json"
    latest = root / "state" / "asset_audit_latest.json"
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    _atomic_private_write(out, payload)
    _atomic_private_write(latest, payload)
    return {**report, "report_path": str(out), "latest_path": str(latest)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, help="legacy alias for one inventory root")
    parser.add_argument("--root", type=Path, action="append", default=None,
                        help="inventory root; repeat to scan multiple roots")
    parser.add_argument("--write", action="store_true",
                        help="save a timestamped review receipt and refresh state/asset_audit_latest.json")
    args = parser.parse_args()
    roots = list(args.root or [])
    if args.home is not None:
        roots.insert(0, args.home)
    if not roots:
        configured = os.environ.get("LEGION_EPOCH_AGENT_ROOTS", "").strip()
        if configured:
            roots = [Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip()]
        else:
            roots = [Path.home()]
            nvme_root = Path("/mnt/legion/agents")
            if nvme_root.is_dir():
                roots.append(nvme_root)
    report = scan_assets(tuple(roots))
    if args.write:
        root = Path(__file__).resolve().parent
        report = write_reports(report, root)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
