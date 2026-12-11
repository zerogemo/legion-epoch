#!/usr/bin/env python3
"""Loopback-only, read-only EPOCH dashboard API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse, ipaddress, json
import epoch_core as core

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"

def safe_json(path, limit=5*1024*1024):
    if path.is_symlink() or not path.is_file():
        raise ValueError("state_missing_or_symlink")
    raw = path.read_bytes()
    if len(raw) > limit:
        raise ValueError("state_limit")
    return json.loads(raw)

def asset_audit_summary(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        return {"state": "not_run"}
    audit = safe_json(path, 2 * 1024 * 1024)
    def compact(section):
        return {
            "project_count": section.get("project_count", 0),
            "container_directory_count": section.get("container_directory_count", 0),
            "non_project_directory_count": section.get("non_project_directory_count", 0),
            "duplicate_directory_names": section.get("duplicate_directory_names", {}),
            "name_matches_with_current_projects": section.get("name_matches_with_current_projects", []),
            "roots": [{
                "path": row.get("path"),
                "project_count": row.get("project_count", 0),
                "classification_counts": row.get("classification_counts", {}),
                "totals": row.get("totals", {}),
                "database_integrity_counts": row.get("database_integrity_counts", {}),
                "container_directory_count": row.get("container_directory_count"),
                "non_project_directory_count": row.get("non_project_directory_count"),
            } for row in section.get("roots", []) if isinstance(row, dict)]
        }
    return {
        "schema": audit.get("schema"),
        "generated_at": audit.get("generated_at"),
        "total_paths": audit.get("total", 0),
        "unique_directory_names": audit.get("unique_directory_names", 0),
        "duplicate_name_groups": audit.get("duplicate_name_groups", 0),
        "classification_counts": audit.get("counts", {}),
        "root_summaries": audit.get("root_summaries", {}),
        "archived_summary": compact(audit.get("archived_summary", {})),
        "quarantine_summary": compact(audit.get("quarantine_summary", {})),
        "enrollment_performed": audit.get("enrollment_performed", False),
        "runtime_verification_performed": audit.get("runtime_verification_performed", False),
        "production_mutations": False,
    }


def dashboard_state():
    cycle = safe_json(core.LATEST)
    snap = cycle["snapshot"]
    units = []
    for scope_name in ("system", "user"):
        for row in snap["systemd"][scope_name].get("units", []):
            units.append({"scope": scope_name, "unit": row["unit"],
                "state": row["active_state"], "substate": row["sub_state"],
                "restarts": row.get("restarts"), "memory_bytes": row.get("memory_bytes")})
    counts = {}
    for row in snap["entities"]:
        counts[row["runtime"]] = counts.get(row["runtime"], 0) + 1
    asset_path = ROOT / "state" / "asset_audit_latest.json"
    try:
        asset_audit = asset_audit_summary(asset_path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        asset_audit = {"state": "unavailable"}
    result = {
        "schema": "legion-epoch-dashboard/0.2", "captured_at": cycle["captured_at"],
        "asset_audit": asset_audit,
        "cycle_id": cycle["cycle_id"],
        "host": {"platform": snap["host"]["platform"], "hostname": snap["host"]["hostname"],
                 "resources": snap["host"]["resources"]},
        "totals": {"entities": len(snap["entities"]),
            "declared_agents": sum(1 for row in snap["entities"] if row["kind"] == "agent"),
            "active_units": sum(1 for row in units if row["state"] == "active"),
            "units_observed": len(units),
            "unclassified_assets": sum(1 for row in snap["entities"] if row.get("kind") == "unclassified")},
        "runtime_counts": counts,
        "capabilities": cycle["graph"]["strategic_capabilities"],
        "actions": cycle["plan"]["actions"], "evidence_gaps": cycle["plan"]["evidence_gaps"],
        "units": sorted(units, key=lambda x: (x["scope"], x["unit"]))[:60],
        "candidates": [], "audit": core.verify_ledger(), "economics": core.value_summary()
    }
    quarantine = ROOT / "workcells" / "quarantine"
    if quarantine.exists() and not quarantine.is_symlink():
        for cell in sorted(quarantine.iterdir(), key=lambda p: p.name):
            if not cell.is_dir() or cell.is_symlink():
                continue
            try:
                manifest = safe_json(cell / "manifest.json", 128*1024)
                evaluation_path = cell / "evaluation.json"
                evaluation = safe_json(evaluation_path, 256*1024) if evaluation_path.exists() else {}
                result["candidates"].append({"id": manifest.get("id", cell.name),
                    "lifecycle": manifest.get("lifecycle", "UNKNOWN"),
                    "capability": manifest.get("capability", "unknown"),
                    "test": evaluation.get("state", "NOT_RUN"),
                    "sandbox": evaluation.get("sandbox", "not_verified")})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                result["candidates"].append({"id": cell.name, "lifecycle": "UNVERIFIED",
                    "capability": "unknown", "test": "UNKNOWN", "sandbox": "unknown"})
    return result

class Handler(BaseHTTPRequestHandler):
    server_version = "LEGION-EPOCH"
    def send_body(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        routes = {"/": ("index.html", "text/html; charset=utf-8"),
            "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
            "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8")}
        if self.path == "/api/state":
            try:
                body = json.dumps(dashboard_state(), ensure_ascii=False, separators=(",", ":")).encode()
                self.send_body(200, body, "application/json; charset=utf-8")
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                self.send_body(503, b'{"state":"unavailable"}', "application/json; charset=utf-8")
            return
        if self.path == "/health":
            self.send_body(200, b'{"state":"ok","access":"loopback_only"}', "application/json; charset=utf-8")
            return
        route = routes.get(self.path)
        if not route:
            self.send_body(404, b"Not found", "text/plain; charset=utf-8")
            return
        name, content_type = route
        path = WEB / name
        try:
            if path.is_symlink() or not path.is_file():
                raise OSError()
            body = path.read_bytes()
            if len(body) > 512*1024:
                raise OSError()
            self.send_body(200, body, content_type)
        except OSError:
            self.send_body(404, b"Not found", "text/plain; charset=utf-8")
    def do_POST(self):
        self.send_body(405, b"Read only", "text/plain; charset=utf-8")
    def log_message(self, format, *args):
        return

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8899)
    args = parser.parse_args()
    if not ipaddress.ip_address(args.host).is_loopback or not 1024 <= args.port <= 65535:
        raise SystemExit("loopback address and unprivileged port required")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
