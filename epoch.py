#!/usr/bin/env python3
"""LEGION EPOCH command line."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import epoch_core as core

ROOT = Path(__file__).resolve().parent
CELLS = ROOT / "workcells" / "quarantine"

AGENT_SOURCE = '''"""Service Recovery Advisor: pure, read-only incident triage candidate."""
def run(snapshot):
    findings = []
    systemd = snapshot.get("systemd", {})
    for scope in ("system", "user"):
        block = systemd.get(scope, {})
        for unit in block.get("units", []):
            state = unit.get("active_state")
            restarts = unit.get("restarts")
            if state == "failed":
                findings.append({
                    "unit": unit.get("unit", "unknown"),
                    "finding": "systemd_failed",
                    "severity": "high",
                    "recommended_review": "inspect the failure cause and dependencies"
                })
            elif isinstance(restarts, int) and restarts >= 5:
                findings.append({
                    "unit": unit.get("unit", "unknown"),
                    "finding": "restart_threshold_reached",
                    "severity": "medium",
                    "restart_count": restarts,
                    "recommended_review": "compare restart trend with deployment and workload history"
                })
    return {
        "schema": "legion-agent-result/0.1",
        "agent_id": "service-recovery-advisor",
        "input_snapshot_schema": snapshot.get("schema", "unknown"),
        "findings": findings,
        "finding_count": len(findings),
        "production_actions": [],
        "limitations": [
            "triage only; does not restart or modify services",
            "systemd failure is not a root-cause diagnosis",
            "missing or inaccessible units remain unknown"
        ]
    }
'''

TEST_SOURCE = '''import unittest
from agent import run

class ServiceRecoveryAdvisorTests(unittest.TestCase):
    def test_failed_unit_is_high_severity(self):
        result = run({"schema":"test","systemd":{"system":{"units":[
            {"unit":"legion-api.service","active_state":"failed","restarts":0}]}, "user":{"units":[]}}})
        self.assertEqual(result["finding_count"], 1)
        self.assertEqual(result["findings"][0]["severity"], "high")
        self.assertEqual(result["production_actions"], [])

    def test_restart_threshold_is_medium(self):
        result = run({"systemd":{"system":{"units":[
            {"unit":"legion-swarm.service","active_state":"active","restarts":5}]}, "user":{"units":[]}}})
        self.assertEqual(result["finding_count"], 1)
        self.assertEqual(result["findings"][0]["severity"], "medium")

    def test_unknown_is_not_a_failure(self):
        result = run({"systemd":{"system":{"units":[
            {"unit":"agent.service","active_state":"unknown","restarts":None}]}, "user":{"units":[]}}})
        self.assertEqual(result["finding_count"], 0)

    def test_empty_snapshot_is_safe(self):
        result = run({})
        self.assertEqual(result["finding_count"], 0)
        self.assertEqual(result["production_actions"], [])

if __name__ == "__main__":
    unittest.main()
'''

VALUE_AGENT_SOURCE = '''"""Economic value auditor: read-only analysis of owner-declared and verified value evidence."""
def run(context):
    measurements = context.get("measurements", [])
    if not isinstance(measurements, list) or not measurements:
        return {"schema":"legion-agent-result/0.1","agent_id":"agent-value-auditor",
                "overall":"NO_MEASUREMENTS","agent_count":0,"agents":[],"production_actions":[]}
    groups = {}
    for row in measurements:
        if not isinstance(row, dict):
            continue
        agent_id = row.get("agent_id")
        period = row.get("period")
        revenue = row.get("revenue_eur")
        cost = row.get("cost_eur")
        if not isinstance(agent_id, str) or not agent_id or not isinstance(period, str):
            continue
        if isinstance(revenue, bool) or isinstance(cost, bool):
            continue
        if not isinstance(revenue, (int, float)) or not isinstance(cost, (int, float)):
            continue
        groups.setdefault(agent_id, []).append({
            "period":period, "revenue":float(revenue), "cost":float(cost),
            "hours":row.get("hours_saved_declared", 0),
            "class":row.get("measurement_class","owner_declared_not_independently_verified")
        })
    results = []
    for agent_id in sorted(groups):
        rows = sorted(groups[agent_id], key=lambda x:x["period"])
        revenue_total = sum(x["revenue"] for x in rows)
        cost_total = sum(x["cost"] for x in rows)
        net = revenue_total - cost_total
        classes = {x["class"] for x in rows}
        verified = classes == {"independently_verified"}
        period_indexes = []
        for row in rows:
            try:
                year, month = [int(v) for v in row["period"].split("-")]
                if not 1 <= month <= 12:
                    raise ValueError()
                period_indexes.append(year * 12 + month)
            except (ValueError, TypeError):
                period_indexes.append(None)
        three_consecutive_losses = (
            len(rows) >= 3 and all(x["revenue"] - x["cost"] < 0 for x in rows)
            and all(v is not None for v in period_indexes)
            and all(period_indexes[i] + 1 == period_indexes[i+1] for i in range(len(period_indexes)-1))
        )
        if net > 0:
            recommendation = "VALUE_POSITIVE"
        elif verified and three_consecutive_losses:
            recommendation = "RETIRE_REVIEW"
        elif net < 0:
            recommendation = "HUMAN_VALUE_REVIEW"
        else:
            recommendation = "NEUTRAL_REVIEW"
        hours = sum(x["hours"] for x in rows if isinstance(x["hours"], (int,float)) and not isinstance(x["hours"],bool))
        results.append({
            "agent_id":agent_id, "period_count":len(rows),
            "revenue_eur":round(revenue_total,2), "cost_eur":round(cost_total,2),
            "net_contribution_eur":round(net,2), "hours_saved_declared":round(hours,2),
            "measurement_class":"VERIFIED" if verified else "DECLARED_ONLY",
            "recommendation":recommendation
        })
    overall = "NO_MEASUREMENTS" if not results else "RETIREMENT_REVIEW_REQUIRED" if any(
        x["recommendation"]=="RETIRE_REVIEW" for x in results) else "MEASUREMENTS_AVAILABLE"
    return {"schema":"legion-agent-result/0.1","agent_id":"agent-value-auditor",
            "overall":overall,"agent_count":len(results),"agents":results,"production_actions":[],
            "limitations":["owner-declared measures cannot trigger retirement review",
                "RETIRE_REVIEW is a human review proposal, never an automatic removal"]}
'''

VALUE_TEST_SOURCE = '''import unittest
from agent import run

class ValueAuditorTests(unittest.TestCase):
    def test_empty_feed_is_unknown(self):
        out=run({"measurements":[]})
        self.assertEqual(out["overall"],"NO_MEASUREMENTS")
        self.assertEqual(out["agent_count"],0)

    def test_declared_negative_does_not_trigger_retirement(self):
        rows=[{"agent_id":"demo","period":"2026-01","revenue_eur":2,"cost_eur":8,"hours_saved_declared":1,"measurement_class":"owner_declared_not_independently_verified"},
              {"agent_id":"demo","period":"2026-02","revenue_eur":1,"cost_eur":7,"hours_saved_declared":1,"measurement_class":"owner_declared_not_independently_verified"},
              {"agent_id":"demo","period":"2026-03","revenue_eur":1,"cost_eur":6,"hours_saved_declared":1,"measurement_class":"owner_declared_not_independently_verified"}]
        out=run({"measurements":rows})
        self.assertEqual(out["agents"][0]["recommendation"],"HUMAN_VALUE_REVIEW")
        self.assertEqual(out["agents"][0]["measurement_class"],"DECLARED_ONLY")

    def test_verified_three_period_loss_can_only_request_review(self):
        rows=[{"agent_id":"demo","period":"2026-01","revenue_eur":1,"cost_eur":8,"measurement_class":"independently_verified"},
              {"agent_id":"demo","period":"2026-02","revenue_eur":1,"cost_eur":8,"measurement_class":"independently_verified"},
              {"agent_id":"demo","period":"2026-03","revenue_eur":1,"cost_eur":8,"measurement_class":"independently_verified"}]
        out=run({"measurements":rows})
        self.assertEqual(out["agents"][0]["recommendation"],"RETIRE_REVIEW")
        self.assertEqual(out["production_actions"],[])

    def test_positive_contribution_is_visible(self):
        out=run({"measurements":[{"agent_id":"demo","period":"2026-04","revenue_eur":100,"cost_eur":40,
            "hours_saved_declared":2,"measurement_class":"owner_declared_not_independently_verified"}]})
        self.assertEqual(out["agents"][0]["net_contribution_eur"],60)
        self.assertEqual(out["agents"][0]["recommendation"],"VALUE_POSITIVE")

if __name__ == "__main__":
    unittest.main()
'''

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    raw = core.canonical(value).encode("utf-8") + bytes([10])
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)

def create_cell(template, name=None):
    templates = {
        "service-recovery-advisor": (AGENT_SOURCE, TEST_SOURCE, "incident_triage", "legion-epoch-snapshot/0.1"),
        "agent-value-auditor": (VALUE_AGENT_SOURCE, VALUE_TEST_SOURCE, "value_decision_support", "legion-epoch-value-feed/0.1")
    }
    if template not in templates:
        raise ValueError("template_not_approved")
    source_text, test_text, capability, input_schema = templates[template]
    name = name or template
    if not core.ID_RE.fullmatch(name):
        raise ValueError("cell_name_invalid")
    cell = CELLS / name
    cell.parent.mkdir(parents=True, exist_ok=True)
    cell.mkdir(mode=0o700)
    (cell / "tests").mkdir(mode=0o700)
    (cell / "agent.py").write_text(source_text, encoding="utf-8")
    (cell / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (cell / "tests" / "test_agent.py").write_text(test_text, encoding="utf-8")
    manifest = {
        "schema": "legion-epoch-candidate/0.1",
        "id": name,
        "template": template,
        "capability": capability,
        "lifecycle": "QUARANTINED",
        "created_at": core.utc(),
        "creator": "LEGION EPOCH deterministic template generator",
        "source_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
        "test_sha256": hashlib.sha256(test_text.encode("utf-8")).hexdigest(),
        "execution_contract": {"input": input_schema, "output": "legion-agent-result/0.1"},
        "permissions": {"network": False, "filesystem_write": False, "service_control": False,
                       "shell": False, "production_access": False},
        "promotion_requirements": {
            "minimum_verified_runs": 3, "independent_observers": 2,
            "human_approval": True, "canary_required": True
        }
    }
    atomic_json(cell / "manifest.json", manifest)
    (cell / "README.md").write_text(
        "# " + name + "\n\n"
        "Candidate agent generated by LEGION EPOCH into QUARANTINE.\n\n"
        "Capability: " + capability + ". Input contract: " + input_schema + ". "
        "It does not execute shell commands, use network access, or mutate production.\n\n"
        "Run tests: python3 -B -m unittest discover -s tests -t . -v.\n"
        "Lifecycle: QUARANTINED. No promotion or deployment has occurred.\n",
        encoding="utf-8")
    conn = core.init_db()
    try:
        core.append_event(conn, "candidate_created", name, {
            "template": template, "lifecycle": "QUARANTINED", "capability": capability,
            "source_sha256": manifest["source_sha256"], "test_sha256": manifest["test_sha256"]})
    finally:
        conn.close()
    return cell

def load_cell(path):
    original = Path(path)
    if original.is_symlink():
        raise ValueError("symlink_rejected")
    cell = original.resolve(strict=True)
    if not cell.is_relative_to(CELLS.resolve()):
        raise ValueError("cell_outside_quarantine")
    if any((cell / name).is_symlink() for name in ("agent.py", "manifest.json", "tests", "tests/test_agent.py")):
        raise ValueError("symlink_rejected")
    manifest = json.loads((cell / "manifest.json").read_text(encoding="utf-8"))
    source = (cell / "agent.py").read_bytes()
    tests = (cell / "tests" / "test_agent.py").read_bytes()
    fixture_path = cell / "fixtures.json"
    fixture_hash = hashlib.sha256(fixture_path.read_bytes()).hexdigest() if fixture_path.is_file() and not fixture_path.is_symlink() else None
    if manifest.get("id") != cell.name or manifest.get("lifecycle") != "QUARANTINED":
        raise ValueError("candidate_manifest_invalid")
    source_hash = hashlib.sha256(source).hexdigest()
    test_hash = hashlib.sha256(tests).hexdigest()
    if source_hash != manifest.get("source_sha256") or test_hash != manifest.get("test_sha256"):
        raise ValueError("candidate_source_or_test_hash_mismatch")
    if manifest.get("fixture_sha256") and fixture_hash != manifest.get("fixture_sha256"):
        raise ValueError("candidate_fixture_hash_mismatch")
    conn = core.init_db()
    try:
        row = conn.execute("SELECT payload_json FROM events WHERE event_type='candidate_created' AND subject=? ORDER BY seq LIMIT 1",
                           (manifest["id"],)).fetchone()
    finally:
        conn.close()
    if not row:
        raise ValueError("candidate_creation_not_in_ledger")
    created = json.loads(row[0])
    if (created.get("source_sha256") != source_hash or created.get("test_sha256") != test_hash
            or created.get("template") != manifest.get("template")
            or created.get("fixture_sha256") != manifest.get("fixture_sha256")):
        raise ValueError("candidate_creation_proof_mismatch")
    return cell, manifest, source

def sandbox_command(cell, python_args):
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("bubblewrap_unavailable")
    command = [bwrap, "--unshare-all", "--die-with-parent"]
    for path in ("/usr", "/lib", "/lib64", "/etc"):
        if Path(path).exists():
            command += ["--ro-bind", path, path]
    command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--dir", "/work", "--ro-bind", str(cell), "/work", "--chdir", "/work",
        "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "LANG", "C", "--setenv", "LC_ALL", "C",
        "/usr/bin/python3", *python_args]
    return command

def test_cell(path):
    cell, manifest, _ = load_cell(path)
    cmd = sandbox_command(cell, ["-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"])
    try:
        p = subprocess.run(cmd, cwd=cell, env={}, shell=False, capture_output=True,
                           text=True, timeout=25)
        state = "PASS" if p.returncode == 0 else "FAIL"
        output = (p.stdout + "\n" + p.stderr)[-12000:]
        code = p.returncode
    except subprocess.TimeoutExpired:
        state, output, code = "TIMEOUT", "", None
    except (OSError, RuntimeError):
        state, output, code = "BLOCKED_SANDBOX", "", None
    report = {
        "schema": "legion-epoch-candidate-test/0.1",
        "candidate": manifest["id"], "source_sha256": manifest["source_sha256"],
        "test_sha256": manifest["test_sha256"], "captured_at": core.utc(),
        "state": state, "return_code": code, "output": output,
        "sandbox": "bubblewrap_unshare_all_read_only_candidate_mount",
        "network": "unshared", "production_access": False
    }
    atomic_json(cell / "evaluation.json", report)
    conn = core.init_db()
    try:
        core.append_event(conn, "candidate_tested", manifest["id"], {
            "state": state, "source_sha256": manifest["source_sha256"],
            "test_sha256": manifest["test_sha256"], "sandbox": report["sandbox"],
            "evaluation_sha256": core.sha(report)})
    finally:
        conn.close()
    return report

def run_cell(path):
    cell, manifest, _ = load_cell(path)
    report_path = cell / "evaluation.json"
    if report_path.is_symlink() or not report_path.is_file():
        raise ValueError("candidate_must_pass_tests_first")
    evaluation = json.loads(report_path.read_text(encoding="utf-8"))
    if (evaluation.get("state") != "PASS" or evaluation.get("source_sha256") != manifest["source_sha256"]
            or evaluation.get("test_sha256") != manifest["test_sha256"]
            or evaluation.get("sandbox") != "bubblewrap_unshare_all_read_only_candidate_mount"):
        raise ValueError("candidate_sandbox_evaluation_not_valid")
    conn = core.init_db()
    try:
        rows = conn.execute("SELECT payload_json FROM events WHERE event_type='candidate_tested' AND subject=?",
                            (manifest["id"],)).fetchall()
    finally:
        conn.close()
    evaluation_hash = core.sha(evaluation)
    witnessed = any((lambda x: x.get("state") == "PASS"
        and x.get("source_sha256") == manifest["source_sha256"]
        and x.get("test_sha256") == manifest["test_sha256"]
        and x.get("sandbox") == evaluation["sandbox"]
        and x.get("evaluation_sha256") == evaluation_hash)(json.loads(row[0])) for row in rows)
    if not witnessed:
        raise ValueError("candidate_test_not_ledger_verified")
    if core.LATEST.is_symlink() or not core.LATEST.is_file():
        raise ValueError("latest_snapshot_missing")
    if manifest.get("execution_contract", {}).get("input") == "legion-epoch-value-feed/0.1":
        input_data = core.value_feed()
    else:
        input_data = json.loads(core.LATEST.read_text(encoding="utf-8"))["snapshot"]
    driver = "import json,sys; from agent import run; json.dump(run(json.load(sys.stdin)),sys.stdout,ensure_ascii=False)"
    cmd = sandbox_command(cell, ["-B", "-c", driver])
    try:
        p = subprocess.run(cmd, input=core.canonical(input_data), cwd=cell, env={},
                           shell=False, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("sandbox_execution_" + type(exc).__name__) from None
    if p.returncode != 0:
        raise ValueError("sandbox_candidate_failed")
    result = json.loads(p.stdout)
    out = cell / ("run-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json")
    atomic_json(out, result)
    conn = core.init_db()
    try:
        core.append_event(conn, "candidate_run_sandboxed_unattested", manifest["id"], {
            "source_sha256": manifest["source_sha256"], "result_sha256": core.sha(result),
            "finding_count": result.get("finding_count"), "sandbox": evaluation["sandbox"],
            "attestation": "none"})
    finally:
        conn.close()
    return {"candidate": manifest["id"], "state": "EXECUTED_IN_QUARANTINE",
            "sandbox": evaluation["sandbox"], "lifecycle": manifest["lifecycle"],
            "output": str(out), "result": result}

def latest():
    if core.LATEST.is_symlink() or not core.LATEST.is_file():
        raise ValueError("no_cycle_yet")
    return json.loads(core.LATEST.read_text(encoding="utf-8"))

def promotion_check(path):
    cell, manifest, _ = load_cell(path)
    evaluation = json.loads((cell / "evaluation.json").read_text(encoding="utf-8")) if (cell / "evaluation.json").exists() else {}
    conn = core.init_db()
    try:
        rows = conn.execute("SELECT payload_json FROM events WHERE event_type='candidate_run_sandboxed_unattested' AND subject=?",
                            (manifest["id"],)).fetchall()
    finally:
        conn.close()
    blockers = []
    if evaluation.get("state") != "PASS": blockers.append("tests_not_passed")
    if len(rows) < manifest["promotion_requirements"]["minimum_verified_runs"]:
        blockers.append("insufficient_run_history")
    blockers.append("independent_signed_observers_missing")
    blockers.append("human_approval_missing")
    blockers.append("canary_and_rollback_not_qualified")
    return {"candidate": manifest["id"], "lifecycle": manifest["lifecycle"],
            "promotion": "BLOCKED" if blockers else "ELIGIBLE_FOR_HUMAN_REVIEW",
            "local_unattested_runs": len(rows), "blockers": blockers,
            "production_mutation_performed": False}

def main():
    parser = argparse.ArgumentParser(description="LEGION EPOCH — Agent Ecosystem Evolution Plane")
    sub = parser.add_subparsers(dest="command", required=True)
    cycle = sub.add_parser("cycle")
    cycle.add_argument("--quiet", action="store_true")
    sub.add_parser("status")
    sub.add_parser("verify")
    sub.add_parser("plan")
    create = sub.add_parser("create")
    create.add_argument("--template", required=True)
    create.add_argument("--name")
    test = sub.add_parser("test")
    test.add_argument("--cell", required=True)
    run = sub.add_parser("run-cell")
    run.add_argument("--cell", required=True)
    gate = sub.add_parser("promotion-check")
    gate.add_argument("--cell", required=True)
    synth = sub.add_parser("synthesize")
    synth.add_argument("--spec", required=True)
    synth.add_argument("--model", default="huihui_ai/qwen2.5-abliterate:14b")
    value = sub.add_parser("value-record")
    value.add_argument("--agent", required=True)
    value.add_argument("--period", required=True)
    value.add_argument("--revenue-eur", type=float, required=True)
    value.add_argument("--cost-eur", type=float, required=True)
    value.add_argument("--hours-saved", type=float, required=True)
    value.add_argument("--evidence-ref", required=True)
    sub.add_parser("value-summary")
    args = parser.parse_args()
    try:
        if args.command == "cycle":
            result = core.run_cycle()
            if not args.quiet:
                print(json.dumps({"cycle_id": result["cycle_id"], "entities": result["graph"]["entity_count"],
                    "agents": result["graph"]["agent_count"], "proposed_actions": len(result["plan"]["actions"]),
                    "evidence_gaps": result["plan"]["evidence_gaps"], "audit_head": result["audit_head"]},
                    ensure_ascii=False, indent=2))
        elif args.command == "status":
            result = latest()
            print(json.dumps({"cycle_id": result["cycle_id"], "captured_at": result["captured_at"],
                "graph": result["graph"], "plan": result["plan"]}, ensure_ascii=False, indent=2))
        elif args.command == "verify":
            result = core.verify_ledger()
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["valid"] else 2
        elif args.command == "plan":
            print(json.dumps(latest()["plan"], ensure_ascii=False, indent=2))
        elif args.command == "create":
            path = create_cell(args.template, args.name)
            print(json.dumps({"created": str(path), "lifecycle": "QUARANTINED"}, ensure_ascii=False))
        elif args.command == "test":
            result = test_cell(args.cell)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["state"] == "PASS" else 3
        elif args.command == "run-cell":
            print(json.dumps(run_cell(args.cell), ensure_ascii=False, indent=2))
        elif args.command == "promotion-check":
            result = promotion_check(args.cell)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["promotion"] != "BLOCKED" else 4
        elif args.command == "synthesize":
            from synthesizer import synthesize
            result = synthesize(args.spec, args.model)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "value-record":
            head = core.value_record(args.agent, args.period, args.revenue_eur,
                args.cost_eur, args.hours_saved, args.evidence_ref)
            print(json.dumps({"recorded": True, "classification": "declared_not_verified", "audit_head": head}))
        elif args.command == "value-summary":
            print(json.dumps(core.value_summary(), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"state": "stopped_safely", "reason": type(exc).__name__,
                          "detail": str(exc)[:240]}, ensure_ascii=False), file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
