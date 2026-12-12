#!/usr/bin/env python3
"""Read-only MCP interface for a local LEGION EPOCH installation."""
from __future__ import annotations
import argparse
from collections import Counter
import ipaddress
import json
from pathlib import Path
from typing import Any
import epoch_core as core
from mcp.server.mcpserver import MCPServer

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
server = MCPServer(
    name="legion-epoch",
    title="LEGION EPOCH Agent Ecosystem Control Plane",
    version=VERSION,
    website_url="https://legion-api.com/epoch/",
    description="Read-only MCP interface to a local EPOCH instance. Provides fleet status, project discovery, capability coverage, evidence gaps, candidate lifecycle and audit verification.",
    instructions="All tools are read-only. A folder is not an enrolled agent. A systemd RUNNING state is not functional task evidence. Do not infer quality, security, value or revenue unless independently verified."
)

def read_json(path: Path, limit: int = 8 * 1024 * 1024) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("state_missing_or_symlink")
    raw = path.read_bytes()
    if len(raw) > limit:
        raise ValueError("state_size_limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("state_not_object")
    return value

def latest() -> dict[str, Any]:
    return read_json(core.LATEST)

def project_rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    rows = snapshot.get("entities", [])
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

@server.tool(
    name="epoch_status",
    title="EPOCH fleet status",
    description="Latest fleet snapshot, runtime classifications, enrollment counts, independent evidence count and audit-chain status. Read-only."
)
def epoch_status() -> dict[str, Any]:
    cycle = latest()
    snap = cycle.get("snapshot", {})
    rows = project_rows(snap)
    graph = cycle.get("graph", {})
    supervision = snap.get("meta_supervision", {})
    audit = core.verify_ledger()
    return {
        "schema": "legion-epoch-mcp-status/0.1",
        "captured_at": cycle.get("captured_at"),
        "cycle_id": cycle.get("cycle_id"),
        "entities": len(rows),
        "kinds": dict(sorted(Counter(row.get("kind", "unclassified") for row in rows).items())),
        "enrollments": dict(sorted(Counter(row.get("enrollment", "not_applicable") for row in rows).items())),
        "runtimes": dict(sorted(Counter(row.get("runtime", "UNKNOWN") for row in rows).items())),
        "declared_agents": graph.get("agent_count", 0),
        "capabilities": len(graph.get("strategic_capabilities", [])),
        "independent_verifications": len(snap.get("independent_verifications", [])),
        "verified_agent_outcomes": len(supervision.get("verified_telemetry", [])),
        "audit": {"valid": bool(audit.get("valid")), "events": audit.get("events"), "head": audit.get("head")},
        "production_mutations": False,
        "interpretation": "Presence, enrollment, runtime, functional verification and value are separate. UNOBSERVED is not healthy."
    }

@server.tool(
    name="epoch_search_projects",
    title="Search enrolled and discovered projects",
    description="Search latest EPOCH inventory by project ID. Returns inventory metadata and declared capabilities; does not execute project code."
)
def epoch_search_projects(query: str = "", kind: str = "all", limit: int = 25) -> dict[str, Any]:
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError("query_invalid")
    if kind not in {"all", "agent", "service", "platform", "unclassified"}:
        raise ValueError("kind_invalid")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit_out_of_range")
    needle = query.casefold()
    selected = []
    for row in project_rows(latest().get("snapshot", {})):
        ident = row.get("id", "")
        if kind != "all" and row.get("kind") != kind:
            continue
        if needle and needle not in str(ident).casefold():
            continue
        selected.append({
            "id": ident,
            "kind": row.get("kind", "unclassified"),
            "presence": row.get("presence", "unknown"),
            "enrollment": row.get("enrollment", "not_applicable"),
            "runtime": row.get("runtime", "UNOBSERVED"),
            "capabilities": row.get("capabilities", []),
            "units": [unit.get("unit") for unit in row.get("unit_states", [])
                      if isinstance(unit, dict) and isinstance(unit.get("unit"), str)][:12]
        })
        if len(selected) >= limit:
            break
    return {"schema": "legion-epoch-project-search/0.1", "query": query, "kind": kind,
            "returned": len(selected), "projects": selected, "truncated": len(selected) == limit,
            "read_only": True}

@server.tool(
    name="epoch_capability_graph",
    title="EPOCH capability coverage",
    description="Declared and observed providers, capability coverage, gaps and overlap candidates. Read-only."
)
def epoch_capability_graph() -> dict[str, Any]:
    cycle = latest()
    graph = cycle.get("graph", {})
    return {
        "schema": graph.get("schema", "legion-epoch-capability-graph/unknown"),
        "captured_at": cycle.get("captured_at"),
        "strategic_capabilities": graph.get("strategic_capabilities", []),
        "declared_provider_map": graph.get("declared_provider_map", {}),
        "observed_provider_map": graph.get("observed_provider_map", {}),
        "overlap_candidates": graph.get("overlap_candidates", []),
        "production_mutations": False
    }

@server.tool(
    name="epoch_evidence_gaps",
    title="EPOCH evidence gaps and review queue",
    description="Current evidence gaps, non-mutating plans and candidate promotion blockers. A passing test is not a production approval."
)
def epoch_evidence_gaps() -> dict[str, Any]:
    cycle = latest()
    plan = cycle.get("plan", {})
    governance = cycle.get("candidate_governance", {})
    candidates = []
    for row in governance.get("candidate_records", []):
        if isinstance(row, dict):
            candidates.append({
                "id": row.get("id"),
                "capability": row.get("capability"),
                "lifecycle": row.get("lifecycle"),
                "test_state": row.get("test_state"),
                "promotion": row.get("promotion"),
                "promotion_requirements": row.get("promotion_requirements", {}),
                "review_action": row.get("review_action")
            })
    return {
        "captured_at": cycle.get("captured_at"),
        "evidence_gaps": plan.get("evidence_gaps", {}),
        "actions": plan.get("actions", []),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "automatic_mutation": False
    }

@server.tool(
    name="epoch_project_census",
    title="Multi-root project asset census",
    description="Read-only asset census by root, with classification counts and duplicate-name counts. Does not enroll agents or verify runtime."
)
def epoch_project_census() -> dict[str, Any]:
    path = core.ROOT / "state" / "asset_audit_latest.json"
    if not path.exists():
        return {"state": "not_run", "next_command": "python3 -B audit_assets.py --write",
                "enrollment_performed": False, "runtime_verification_performed": False}
    audit = read_json(path)
    archived = audit.get("archived_summary", {})
    quarantined = audit.get("quarantine_summary", {})
    def compact_roots(section):
        return [{
            "path": row.get("path"),
            "project_count": row.get("project_count", 0),
            "classification_counts": row.get("classification_counts", {}),
            "totals": row.get("totals", {}),
            "database_integrity_counts": row.get("database_integrity_counts", {}),
            "container_directory_count": row.get("container_directory_count"),
            "non_project_directory_count": row.get("non_project_directory_count"),
        } for row in section.get("roots", []) if isinstance(row, dict)]
    return {
        "schema": audit.get("schema"),
        "generated_at": audit.get("generated_at"),
        "total_paths": audit.get("total", 0),
        "unique_directory_names": audit.get("unique_directory_names", 0),
        "duplicate_name_groups": audit.get("duplicate_name_groups", 0),
        "classification_counts": audit.get("counts", {}),
        "root_summaries": audit.get("root_summaries", {}),
        "archived_project_count": archived.get("project_count", 0),
        "archived_container_directory_count": archived.get("container_directory_count", 0),
        "archived_non_project_directory_count": archived.get("non_project_directory_count", 0),
        "archived_duplicate_names": archived.get("duplicate_directory_names", {}),
        "archived_name_matches_with_current_projects": archived.get("name_matches_with_current_projects", []),
        "archived_roots": compact_roots(archived),
        "quarantined_project_count": quarantined.get("project_count", 0),
        "quarantine_roots": compact_roots(quarantined),
        "enrollment_performed": audit.get("enrollment_performed", False),
        "runtime_verification_performed": audit.get("runtime_verification_performed", False),
        "production_mutations": False
    }

@server.tool(
    name="epoch_verify_audit",
    title="Verify EPOCH SHA-256 evidence ledger",
    description="Verify local append-only hash-chain integrity. This is not protection against full database replacement."
)
def epoch_verify_audit() -> dict[str, Any]:
    return core.verify_ledger()

def main() -> None:
    parser = argparse.ArgumentParser(description="LEGION EPOCH read-only MCP interface")
    parser.add_argument(
        "--transport", choices=("stdio", "streamable-http"), default="streamable-http",
        help="stdio for local MCP clients; streamable-http for a local loopback endpoint"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8912)
    parser.add_argument(
        "--epoch-root",
        default=None,
        help="Existing EPOCH installation root containing state/latest.json and state/epoch.sqlite3; defaults to this source directory"
    )
    args = parser.parse_args()
    if args.epoch_root:
        candidate = Path(args.epoch_root).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink() or not candidate.is_dir():
            parser.error("--epoch-root must be an existing absolute, non-symlink directory")
        root = candidate.resolve(strict=True)
        state = root / "state"
        if state.is_symlink() or not (state / "latest.json").is_file() or not (state / "epoch.sqlite3").is_file():
            parser.error("--epoch-root must contain state/latest.json and state/epoch.sqlite3")
        core.ROOT = root
        core.STATE = state
        core.DB = state / "epoch.sqlite3"
        core.LATEST = state / "latest.json"
    if args.transport == "stdio":
        server.run(transport="stdio")
        return
    if not ipaddress.ip_address(args.host).is_loopback or not 1024 <= args.port <= 65535:
        parser.error("MCP server must bind to loopback and an unprivileged port")
    server.run(transport="streamable-http", host=args.host, port=args.port,
               streamable_http_path="/mcp", json_response=True,
               stateless_http=True, max_request_body_size=128 * 1024)

if __name__ == "__main__":
    main()
