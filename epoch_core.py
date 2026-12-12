#!/usr/bin/env python3
"""LEGION EPOCH core: evidence-led agent-ecosystem evolution plane.

Only reads local host metadata and declared manifests. It never starts, stops,
reconfigures, deletes, merges, or deploys production agents.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter, defaultdict
import functools, hashlib, json, os, re, shutil, sqlite3, subprocess, time

def _validate_data_root(value) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink() or not candidate.is_dir():
        raise RuntimeError("EPOCH data root must be an existing absolute, non-symlink directory")
    root = candidate.resolve(strict=True)
    state = root / "state"
    latest = state / "latest.json"
    database = state / "epoch.sqlite3"
    if (state.is_symlink() or not state.is_dir()
            or latest.is_symlink() or not latest.is_file()
            or database.is_symlink() or not database.is_file()):
        raise RuntimeError("EPOCH data root must contain regular state/latest.json and state/epoch.sqlite3 files")
    return root


def configure_root(value) -> Path:
    """Bind the MCP bridge to an existing local EPOCH data directory."""
    global ROOT, STATE, DB, LATEST
    root = _validate_data_root(value)
    ROOT = root
    STATE = root / "state"
    DB = STATE / "epoch.sqlite3"
    LATEST = STATE / "latest.json"
    return ROOT


def _configured_root() -> Path:
    raw = os.environ.get("LEGION_EPOCH_ROOT", "").strip()
    if not raw:
        return Path(__file__).resolve().parent
    return _validate_data_root(raw)


ROOT = _configured_root()
STATE = ROOT / "state"
DB = STATE / "epoch.sqlite3"
LATEST = STATE / "latest.json"
GENESIS = "0" * 64
UNIT_RE = re.compile(r"^[A-Za-z0-9_.@:-]{1,128}\.service$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
CAP_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
PREFIX_RE = re.compile(r"^(legion|agent|mcp|swarm|nexus|ollama|tenderpulse|receipt|rio|claw|bot|hermes|openclaw)[A-Za-z0-9_.@:-]*\.service$")

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def sha(value):
    data = value if isinstance(value, bytes) else canonical(value).encode("utf-8")
    return hashlib.sha256(data).hexdigest()

def read_config(path=None):
    path = Path(path or ROOT / "ecosystem.json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("configuration_missing_or_symlink")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "legion-epoch-ecosystem/0.1":
        raise ValueError("unsupported_configuration")
    ids = [item.get("id") for item in data.get("entities", [])]
    if len(ids) != len(set(ids)) or not all(isinstance(x, str) and ID_RE.fullmatch(x) for x in ids):
        raise ValueError("entity_identity_invalid")
    for item in data["entities"]:
        if item.get("kind") not in {"agent", "service", "platform"}:
            raise ValueError("entity_kind_invalid")
        if not isinstance(item.get("units"), list) or not isinstance(item.get("paths"), list):
            raise ValueError("entity_bindings_invalid")
        if any(not UNIT_RE.fullmatch(u) for u in item["units"]):
            raise ValueError("unit_identity_invalid")
        if any(not isinstance(c, str) or not CAP_RE.fullmatch(c) for c in item.get("capabilities", [])):
            raise ValueError("capability_identity_invalid")
    return data

def _command(argv, scope="system", timeout=4):
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "LANG": "C", "LC_ALL": "C"}
    args = list(argv)
    if scope == "user":
        uid = os.getuid()
        env["XDG_RUNTIME_DIR"] = f"/run/user/{uid}"
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path=/run/user/{uid}/bus"
    try:
        p = subprocess.run(args, shell=False, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except OSError:
        return None, "command_unavailable"
    if p.returncode:
        return None, "permission_or_command_error"
    return p.stdout, None

def _units(scope):
    argv = ["/usr/bin/systemctl"]
    if scope == "user":
        argv.append("--user")
    argv += ["list-units", "--all", "--type=service", "--plain", "--no-legend", "--no-pager"]
    out, error = _command(argv, scope=scope)
    if error:
        return {"state": "unavailable", "reason": error, "units": []}
    rows = []
    for line in out.splitlines():
        fields = line.split(None, 4)
        if len(fields) < 4:
            continue
        name = fields[0]
        if not UNIT_RE.fullmatch(name) or not PREFIX_RE.fullmatch(name):
            continue
        rows.append({
            "unit": name,
            "load_state": fields[1] if fields[1] in {"loaded", "not-found", "error", "masked"} else "unknown",
            "active_state": fields[2] if fields[2] in {"active", "inactive", "failed", "activating", "deactivating"} else "unknown",
            "sub_state": fields[3] if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", fields[3]) else "unknown",
            "main_pid": None,
            "restarts": None,
            "memory_bytes": None,
            "cpu_ns": None
        })
    # Query only identified unit names and only fixed systemd properties.
    for row in rows[:48]:
        show = ["/usr/bin/systemctl"]
        if scope == "user":
            show.append("--user")
        show += ["show", "--property=MainPID,NRestarts,MemoryCurrent,CPUUsageNSec", "--", row["unit"]]
        raw, err = _command(show, scope=scope)
        if err or raw is None:
            continue
        values = dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)
        for source, target in (("MainPID", "main_pid"), ("NRestarts", "restarts"),
                               ("MemoryCurrent", "memory_bytes"), ("CPUUsageNSec", "cpu_ns")):
            value = values.get(source, "")
            if value.isascii() and value.isdecimal() and len(value) < 20 and int(value) < 2**63:
                row[target] = int(value)
    return {"state": "observed", "reason": None, "units": rows}

def _host_metrics():
    result = {"cpu_count": os.cpu_count(), "load_average": None,
              "memory_bytes": {}, "disk_home_bytes": {}, "process_count": None,
              "process_name_counts": {}}
    try:
        result["load_average"] = [round(float(x), 3) for x in os.getloadavg()]
    except (OSError, AttributeError):
        pass
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, sep, rest = line.partition(":")
            if sep and key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
                number = rest.strip().split()[0]
                if number.isdecimal():
                    result["memory_bytes"][key] = int(number) * 1024
    except (OSError, ValueError, IndexError):
        pass
    try:
        usage = shutil.disk_usage(Path.home())
        result["disk_home_bytes"] = {"total": usage.total, "free": usage.free, "used": usage.used}
    except OSError:
        pass
    counts = Counter()
    try:
        for item in Path("/proc").iterdir():
            if item.name.isascii() and item.name.isdecimal():
                try:
                    name = (item / "comm").read_text(encoding="utf-8").strip()
                    if name and len(name) <= 128 and "\\x00" not in name:
                        counts[name] += 1
                except OSError:
                    continue
    except OSError:
        pass
    result["process_count"] = sum(counts.values())
    result["process_name_counts"] = dict(sorted(counts.items()))
    return result

def _path_evidence(path_text):
    path = Path(path_text)
    try:
        if path.is_symlink():
            return {"state": "symlink_rejected"}
        if path.is_file():
            size = path.stat().st_size
            if size > 16 * 1024 * 1024:
                return {"state": "present", "size_bytes": size, "sha256": None, "reason": "size_limit"}
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            return {"state": "present", "kind": "file", "size_bytes": size, "sha256": digest}
        if path.is_dir():
            entries = []
            for child in sorted(path.iterdir(), key=lambda p: p.name)[:100]:
                if child.is_symlink():
                    continue
                try:
                    st = child.stat()
                    if child.is_file():
                        entries.append({"name": child.name, "kind": "file", "size_bytes": st.st_size})
                    elif child.is_dir():
                        entries.append({"name": child.name, "kind": "directory"})
                except OSError:
                    continue
            return {"state": "present", "kind": "directory", "top_level_entries": len(entries),
                    "inventory_sha256": sha(entries)}
        return {"state": "missing"}
    except OSError:
        return {"state": "unknown"}

def _runtime(entity, all_units):
    matched = [row for row in all_units if row["unit"] in entity.get("units", [])]
    if not matched:
        return "UNOBSERVED", []
    if any(row["active_state"] == "failed" for row in matched):
        return "FAILED", matched
    running = [row for row in matched if row["active_state"] == "active" and
               (row.get("main_pid") or row.get("sub_state") == "running")]
    if running:
        return "RUNNING", matched
    if all(row["active_state"] == "inactive" for row in matched):
        return "STOPPED", matched
    return "UNKNOWN", matched

def parse_agent_manifest(root):
    manifest_path = root / "legion-epoch.json"
    if not manifest_path.exists():
        return None, "manifest_missing"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        return None, "manifest_invalid"
    try:
        raw = manifest_path.read_bytes()
        if len(raw) > 32768:
            return None, "manifest_too_large"
        data = json.loads(raw)
    except (OSError, ValueError, json.JSONDecodeError):
        return None, "manifest_invalid"
    if data.get("schema") != "legion-epoch-agent/0.1" or data.get("id") != root.name:
        return None, "manifest_identity_mismatch"
    if not isinstance(data.get("version"), str) or not 1 <= len(data["version"]) <= 32:
        return None, "manifest_version_invalid"
    capabilities = data.get("capabilities")
    units = data.get("units", [])
    entrypoint = data.get("entrypoint", "")
    if (not isinstance(capabilities, list) or len(capabilities) > 40
            or any(not isinstance(x, str) or not CAP_RE.fullmatch(x) for x in capabilities)):
        return None, "manifest_capabilities_invalid"
    if not isinstance(units, list) or len(units) > 12 or any(not isinstance(x, str) or not UNIT_RE.fullmatch(x) for x in units):
        return None, "manifest_units_invalid"
    if entrypoint:
        if (not isinstance(entrypoint, str) or entrypoint.startswith("/")
                or ".." in Path(entrypoint).parts or "\\" in entrypoint):
            return None, "manifest_entrypoint_invalid"
    return {"id": data["id"], "kind": "agent", "version": data["version"],
            "capabilities": sorted(set(capabilities)), "units": units,
            "entrypoint": entrypoint, "manifest_sha256": hashlib.sha256(raw).hexdigest()}, "manifest_valid"

def project_roots():
    """Home plus explicitly configured roots; default NVMe path is optional."""
    roots = [Path.home()]
    configured = os.environ.get("LEGION_EPOCH_AGENT_ROOTS", "").strip()
    if configured:
        roots.extend(Path(item).expanduser() for item in configured.split(os.pathsep) if item.strip())
    else:
        nvme = Path("/mnt/legion/agents")
        if nvme.is_dir():
            roots.append(nvme)
    result, seen = [], set()
    for root in roots:
        try:
            canonical_root = root.resolve(strict=True)
        except OSError:
            continue
        if canonical_root.is_dir() and canonical_root not in seen:
            seen.add(canonical_root)
            result.append(canonical_root)
    return result


def discover_project_entities(existing_entities, all_units, roots=None):
    """Project folders stay unclassified unless an explicit valid manifest exists."""
    known = {row.get("id") for row in existing_entities}
    discovered = []
    prefixes = ("agent-", "mini-bot", "minibot-", "clawdbot", "hermes", "openclaw")
    for root in list(roots if roots is not None else project_roots()):
        try:
            children = sorted(Path(root).iterdir(), key=lambda item: item.name)
        except OSError:
            continue
        for child in children:
            if (not child.name.startswith(prefixes) or not ID_RE.fullmatch(child.name)
                    or child.name in known or not child.is_dir() or child.is_symlink()):
                continue
            manifest, manifest_state = parse_agent_manifest(child)
            if manifest:
                runtime_state, matched = _runtime(manifest, all_units)
                evidence = ([_path_evidence(str(child / manifest["entrypoint"]))]
                            if manifest.get("entrypoint") else
                            [{"state": "present", "kind": "directory"}])
                row = {
                    "id": manifest["id"], "kind": "agent", "version": manifest["version"],
                    "capabilities": manifest["capabilities"], "runtime": runtime_state,
                    "unit_states": matched, "path_evidence": evidence, "presence": "present",
                    "enrollment": manifest_state, "manifest_sha256": manifest["manifest_sha256"]
                }
            else:
                row = {
                    "id": child.name, "kind": "unclassified", "capabilities": [],
                    "runtime": "UNOBSERVED", "unit_states": [],
                    "path_evidence": [{"state": "present", "kind": "directory"}],
                    "presence": "present", "enrollment": manifest_state
                }
            row["source_root"] = str(Path(root))
            discovered.append(row)
            known.add(row["id"])
    return discovered


def collect(config=None):
    config = config or read_config()
    sys_units = _units("system")
    user_units = _units("user")
    all_units = sys_units["units"] + user_units["units"]
    units_by_name = {row["unit"]: row for row in all_units}
    entities = []
    for definition in config["entities"]:
        runtime_state, matched = _runtime(definition, all_units)
        evidence = [_path_evidence(path) for path in definition.get("paths", [])]
        present = any(item.get("state") == "present" for item in evidence)
        entities.append({
            "id": definition["id"], "kind": definition["kind"],
            "capabilities": definition.get("capabilities", []),
            "runtime": runtime_state,
            "unit_states": matched,
            "path_evidence": evidence,
            "presence": "present" if present or matched else "unknown"
        })
    # Home and extra agent roots are inventoried read-only. Directories are
    # assets, not agents, unless their EPOCH manifest passes validation.
    entities.extend(discover_project_entities(entities, all_units))
    return {
        "schema": "legion-epoch-snapshot/0.1",
        "captured_at": utc(),
        "host": {"hostname": os.uname().nodename if hasattr(os, "uname") else "unknown",
                 "platform": os.uname().sysname if hasattr(os, "uname") else "unknown",
                 "resources": _host_metrics()},
        "systemd": {"system": sys_units, "user": user_units},
        "entities": sorted(entities, key=lambda item: item["id"]),
        "collection_policy": {
            "mode": "read_only",
            "process_fields": ["comm_count_only"],
            "excluded": ["command_line", "environment", "raw_logs", "task_prompts",
                         "tool_arguments", "tool_outputs", "credentials", "network_payloads"]
        }
    }

def build_graph(snapshot, config):
    declared = defaultdict(list)
    observed = defaultdict(list)
    for entity in snapshot["entities"]:
        for capability in entity.get("capabilities", []):
            declared[capability].append(entity["id"])
            # A platform capability is considered available only when its declared code path exists.
            # Agent/service capabilities require an observed running unit.
            is_observed = (entity.get("runtime") == "RUNNING" or
                (entity.get("kind") == "platform" and entity.get("presence") == "present"))
            if is_observed:
                observed[capability].append(entity["id"])
    capabilities = []
    for target in config.get("strategic_capabilities", []):
        ident = target["id"]
        accepted = target.get("accepts", [ident])
        declared_caps = sorted(cap for cap in accepted if declared.get(cap))
        available_caps = sorted(cap for cap in accepted if observed.get(cap))
        missing = sorted(set(accepted) - set(declared_caps))
        unobserved = sorted(set(declared_caps) - set(available_caps))
        declared_providers = sorted({provider for cap in accepted for provider in declared.get(cap, [])})
        providers = sorted({provider for cap in accepted for provider in observed.get(cap, [])})
        if not declared_providers:
            coverage = "uncovered"
        elif missing or unobserved:
            coverage = "partial"
        else:
            coverage = "covered"
        capabilities.append({
            "id": ident, "priority": target.get("priority", "normal"),
            "providers": providers, "declared_providers": declared_providers,
            "accepted_capabilities": accepted, "available_capabilities": available_caps,
            "missing_capabilities": missing, "unobserved_capabilities": unobserved,
            "coverage": coverage
        })
    entities = [row for row in snapshot["entities"] if row["kind"] == "agent" and row.get("capabilities")]
    overlaps = []
    for index, left in enumerate(entities):
        a = set(left["capabilities"])
        for right in entities[index + 1:]:
            b = set(right["capabilities"])
            union = a | b
            score = len(a & b) / len(union) if union else 0
            if score >= float(config["policy"]["overlap_threshold"]):
                overlaps.append({"left": left["id"], "right": right["id"],
                                 "jaccard": round(score, 4), "state": "review_only"})
    return {
        "schema": "legion-epoch-graph/0.1",
        "entity_count": len(snapshot["entities"]),
        "agent_count": sum(1 for x in snapshot["entities"] if x["kind"] == "agent"),
        "provider_map": {k: sorted(v) for k, v in sorted(declared.items())},
        "observed_provider_map": {k: sorted(v) for k, v in sorted(observed.items())},
        "strategic_capabilities": capabilities,
        "overlap_candidates": overlaps
    }

def make_plan(snapshot, graph, config):
    actions = []
    for scope_name in ("system", "user"):
        scope = snapshot["systemd"][scope_name]
        for unit in scope.get("units", []):
            if unit["active_state"] == "failed":
                actions.append({"type": "REPAIR_REVIEW", "subject": unit["unit"],
                    "severity": "high", "automatic": False,
                    "reason": "systemd reports failed; no restart or mutation is performed"})
            elif isinstance(unit.get("restarts"), int) and unit["restarts"] >= config["policy"]["restart_warning"]:
                actions.append({"type": "RESTART_PATTERN_REVIEW", "subject": unit["unit"],
                    "severity": "medium", "automatic": False,
                    "reason": "restart counter reached policy threshold; inspect trend and service impact"})
    for capability in graph["strategic_capabilities"]:
        if capability["coverage"] == "uncovered":
            actions.append({"type": "CAPABILITY_GAP", "subject": capability["id"],
                "severity": "info", "automatic": False,
                "reason": "no declared provider for the capability; demand and implementation value remain unverified"})
        elif capability["coverage"] == "partial":
            actions.append({"type": "CAPABILITY_COVERAGE_REVIEW", "subject": capability["id"],
                "severity": "info", "automatic": False,
                "reason": "declared providers are missing or not observed; missing=" +
                    ",".join(capability["missing_capabilities"]) + "; unobserved=" +
                    ",".join(capability.get("unobserved_capabilities", []))})
    for overlap in graph["overlap_candidates"]:
        actions.append({"type": "CAPABILITY_OVERLAP_REVIEW",
            "subject": overlap["left"] + "+" + overlap["right"], "severity": "info",
            "automatic": False, "reason": "capability overlap is not sufficient to justify a merge"})
    unknown = [x["id"] for x in snapshot["entities"]
               if x["kind"] in {"agent", "service", "platform"} and x["runtime"] in {"UNKNOWN", "UNOBSERVED"}]
    unclassified = [x["id"] for x in snapshot["entities"] if x["kind"] == "unclassified"]
    return {
        "schema": "legion-epoch-plan/0.1",
        "generated_at": utc(),
        "actions": actions,
        "evidence_gaps": {
            "runtime_unobserved": unknown,
            "unclassified_assets": unclassified,
            "signed_outcome_telemetry": "absent_until_independent_agent_producers_are_enrolled",
            "quality": "unknown",
            "unit_economics": "unknown",
            "customer_demand": "unknown"
        },
        "forbidden_automatic_actions": ["start", "stop", "restart", "edit", "merge", "delete", "deploy", "publish"],
        "policy": "propose_and_prove_only"
    }

def init_db(path=DB):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("""CREATE TABLE IF NOT EXISTS events(
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        captured_at TEXT NOT NULL,
        event_type TEXT NOT NULL,
        subject TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        previous_hash TEXT NOT NULL,
        event_hash TEXT NOT NULL UNIQUE
    )""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS events_no_update
        BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END""")
    conn.execute("""CREATE TRIGGER IF NOT EXISTS events_no_delete
        BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'append-only ledger'); END""")
    conn.commit()
    return conn

def append_event(conn, event_type, subject, payload):
    conn.execute("BEGIN IMMEDIATE")
    last = conn.execute("SELECT seq,event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    previous = last[1] if last else GENESIS
    seq = (last[0] + 1) if last else 1
    record = {"seq": seq, "captured_at": utc(), "event_type": event_type,
              "subject": subject, "payload": payload, "previous_hash": previous}
    digest = sha(record)
    conn.execute("INSERT INTO events(seq,captured_at,event_type,subject,payload_json,previous_hash,event_hash) VALUES(?,?,?,?,?,?,?)",
        (seq, record["captured_at"], event_type, subject, canonical(payload), previous, digest))
    conn.commit()
    return digest

def _verify_ledger_uncached(path=DB):
    if not path.exists():
        return {"valid": True, "events": 0, "head": GENESIS}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT seq,captured_at,event_type,subject,payload_json,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
    finally:
        conn.close()
    previous = GENESIS
    for expected, row in enumerate(rows, 1):
        seq, captured, kind, subject, payload_json, prev, digest = row
        record = {"seq": seq, "captured_at": captured, "event_type": kind,
                  "subject": subject, "payload": json.loads(payload_json), "previous_hash": prev}
        if seq != expected or prev != previous or sha(record) != digest:
            return {"valid": False, "failed_seq": seq, "events": len(rows), "head": previous}
        previous = digest
    return {"valid": True, "events": len(rows), "head": previous}


def _ledger_file_signature(path):
    """Fingerprint SQLite's main file and WAL so cached verification cannot hide appends."""
    signature = []
    for candidate in (path, Path(str(path) + "-wal")):
        try:
            st = candidate.stat()
            signature.append((st.st_dev, st.st_ino, st.st_size,
                              st.st_mtime_ns, st.st_ctime_ns))
        except FileNotFoundError:
            signature.append(None)
    return tuple(signature)


@functools.lru_cache(maxsize=16)
def _verify_ledger_cached(path_text, signature):
    return _verify_ledger_uncached(Path(path_text))


def verify_ledger(path=None):
    """Verify once per SQLite file version; invalidate whenever DB/WAL bytes change."""
    database = Path(path) if path is not None else DB
    return _verify_ledger_cached(str(database), _ledger_file_signature(database))


def write_latest(data, path=LATEST):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    raw = canonical(data).encode("utf-8") + bytes([10])
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        try: temp.unlink()
        except FileNotFoundError: pass

def run_cycle(config=None, db_path=DB, latest_path=LATEST):
    config = config or read_config()
    snapshot = collect(config)
    graph = build_graph(snapshot, config)
    plan = make_plan(snapshot, graph, config)
    cycle = {"schema": "legion-epoch-cycle/0.1", "cycle_id": sha({
        "captured_at": snapshot["captured_at"], "snapshot_sha256": sha(snapshot)})[:24],
        "captured_at": snapshot["captured_at"], "snapshot": snapshot,
        "graph": graph, "plan": plan}
    cycle["cycle_sha256"] = sha(cycle)
    conn = init_db(db_path)
    try:
        cycle["audit_head"] = append_event(conn, "ecosystem_cycle", cycle["cycle_id"],
            {"cycle_sha256": cycle["cycle_sha256"], "entity_count": graph["entity_count"],
             "action_count": len(plan["actions"]), "snapshot_sha256": sha(snapshot)})
        for action in plan["actions"]:
            cycle["audit_head"] = append_event(conn, "decision_proposed", action["subject"], action)
    finally:
        conn.close()
    write_latest(cycle, latest_path)
    return cycle

def value_record(agent_id, period, revenue_eur, cost_eur, hours_saved, evidence_ref, db_path=DB):
    if not ID_RE.fullmatch(agent_id):
        raise ValueError("agent_id_invalid")
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", period):
        raise ValueError("period_invalid")
    vals = (revenue_eur, cost_eur, hours_saved)
    if any(not isinstance(v, (int, float)) or v < 0 or v != v or v > 1e9 for v in vals):
        raise ValueError("value_invalid")
    if not isinstance(evidence_ref, str) or not evidence_ref.strip() or len(evidence_ref) > 500:
        raise ValueError("evidence_reference_required")
    payload = {"agent_id": agent_id, "period": period, "revenue_eur": round(float(revenue_eur), 2),
        "cost_eur": round(float(cost_eur), 2), "hours_saved_declared": round(float(hours_saved), 2),
        "net_contribution_eur_declared": round(float(revenue_eur)-float(cost_eur), 2),
        "evidence_ref": evidence_ref, "measurement_class": "owner_declared_not_independently_verified"}
    conn = init_db(db_path)
    try:
        return append_event(conn, "economic_measurement_declared", agent_id, payload)
    finally:
        conn.close()


def value_feed(db_path=DB):
    if not db_path.exists():
        return {"schema": "legion-epoch-value-feed/0.1", "measurements": []}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT payload_json FROM events WHERE event_type='economic_measurement_declared' ORDER BY seq").fetchall()
    finally:
        conn.close()
    return {"schema": "legion-epoch-value-feed/0.1",
            "measurements": [json.loads(row[0]) for row in rows]}

def value_summary(db_path=DB):
    if not db_path.exists():
        return {"events": 0, "revenue_eur_declared": None, "cost_eur_declared": None,
                "net_contribution_eur_declared": None, "hours_saved_declared": None}
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT payload_json FROM events WHERE event_type='economic_measurement_declared'").fetchall()
    finally:
        conn.close()
    if not rows:
        return {"events": 0, "revenue_eur_declared": None, "cost_eur_declared": None,
                "net_contribution_eur_declared": None, "hours_saved_declared": None}
    data = [json.loads(row[0]) for row in rows]
    return {"events": len(data),
        "revenue_eur_declared": round(sum(x["revenue_eur"] for x in data), 2),
        "cost_eur_declared": round(sum(x["cost_eur"] for x in data), 2),
        "net_contribution_eur_declared": round(sum(x["net_contribution_eur_declared"] for x in data), 2),
        "hours_saved_declared": round(sum(x["hours_saved_declared"] for x in data), 2),
        "measurement_class": "owner_declared_not_independently_verified"}
