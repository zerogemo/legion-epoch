#!/usr/bin/env python3
"""Local-model candidate synthesis; generated code is statically checked then quarantined."""
from pathlib import Path
import ast, hashlib, json, os, re, shutil, tempfile
from urllib.request import Request, build_opener, ProxyHandler
import epoch_core as core

ROOT = Path(__file__).resolve().parent
SPECS = ROOT / "specs"
QUARANTINE = ROOT / "workcells" / "quarantine"
SAFE_IMPORTS = {"math", "json", "re", "statistics", "collections", "decimal", "datetime"}
BLOCKED_NAMES = {"os", "sys", "subprocess", "socket", "pathlib", "requests", "urllib",
    "http", "ssl", "multiprocessing", "asyncio", "importlib", "ctypes", "shutil",
    "tempfile", "pickle", "open", "eval", "exec", "compile", "__import__", "input",
    "breakpoint", "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "help", "exit", "quit", "print"}
TEST_SOURCE = '''import json
import unittest
from pathlib import Path
from agent import run

FIXTURES = json.loads(Path("fixtures.json").read_text(encoding="utf-8"))

def value_at(result, path):
    value = result
    for part in path.split("."):
        value = value[int(part)] if part.isdigit() else value[part]
    return value

class SpecificationTests(unittest.TestCase):
    def test_contract_cases(self):
        for case in FIXTURES["test_cases"]:
            with self.subTest(case=case["name"]):
                result = run(case["input"])
                self.assertIsInstance(result, dict)
                for key, expected in case["expect"].items():
                    self.assertEqual(value_at(result, key), expected)

if __name__ == "__main__":
    unittest.main()
'''

def validate_source(source):
    if not isinstance(source, str) or not source.strip() or len(source.encode("utf-8")) > 40000:
        raise ValueError("generated_source_size_invalid")
    if len(source.splitlines()) > 500:
        raise ValueError("generated_source_line_limit")
    tree = ast.parse(source, mode="exec")
    run_functions = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.name != "run":
                raise ValueError("only_run_function_allowed")
            run_functions.append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = ([x.name.split(".")[0] for x in node.names] if isinstance(node, ast.Import)
                     else [node.module.split(".")[0] if node.module else ""])
            if any(name not in SAFE_IMPORTS for name in names):
                raise ValueError("unsafe_import")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        else:
            raise ValueError("unsafe_top_level_statement")
    if len(run_functions) != 1:
        raise ValueError("one_run_function_required")
    args = run_functions[0].args
    if len(args.args) != 1 or args.vararg or args.kwarg or args.defaults or args.kwonlyargs:
        raise ValueError("run_must_accept_one_context_argument")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and (node.id in BLOCKED_NAMES or node.id.startswith("__")):
            raise ValueError("blocked_identifier_" + node.id)
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("dunder_attribute_blocked")
        if isinstance(node, (ast.AsyncFunctionDef, ast.ClassDef, ast.Global, ast.Nonlocal,
                             ast.Await, ast.Yield, ast.YieldFrom)):
            raise ValueError("unsupported_or_dynamic_construct")
    return hashlib.sha256(source.encode("utf-8")).hexdigest()

def validate_spec(spec):
    if spec.get("schema") != "legion-epoch-agent-spec/0.1":
        raise ValueError("spec_schema_invalid")
    if not core.ID_RE.fullmatch(str(spec.get("id", ""))):
        raise ValueError("spec_id_invalid")
    if not core.CAP_RE.fullmatch(str(spec.get("capability", ""))):
        raise ValueError("spec_capability_invalid")
    purpose = spec.get("purpose")
    cases = spec.get("test_cases")
    if not isinstance(purpose, str) or not 20 <= len(purpose) <= 1800:
        raise ValueError("spec_purpose_invalid")
    if not isinstance(cases, list) or not 2 <= len(cases) <= 20:
        raise ValueError("spec_test_case_count_invalid")
    for case in cases:
        if (not isinstance(case, dict) or not isinstance(case.get("name"), str)
                or not isinstance(case.get("input"), dict) or not isinstance(case.get("expect"), dict)
                or not case["expect"]):
            raise ValueError("spec_test_case_invalid")
    return spec

def _ollama(model, spec):
    prompt = (
        "You are the constrained code synthesizer inside LEGION EPOCH. "
        "Return a JSON object with exactly one string field named source. "
        "The source must be a single Python module defining exactly one function run(context). "
        "It must be deterministic and pure: no file access, no network, no environment access, no shell, "
        "no subprocess, no sockets, no dynamic imports, no eval or exec, no global state, no printing. "
        "Only import these standard libraries when needed: math, json, re, statistics, collections, decimal, datetime. "
        "No classes, no async, no top-level statements except the run function and safe imports. "
        "The function must return a JSON-serializable dict. Follow the acceptance cases exactly. "
        "Do not include Markdown fences. Specification JSON follows:" + chr(10) + core.canonical(spec)
    )
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False,
        "format": "json", "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 1800},
        "keep_alive": "2m"}).encode("utf-8")
    request = Request("http://127.0.0.1:11434/api/generate", data=payload,
                      headers={"Content-Type": "application/json"}, method="POST")
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(request, timeout=300) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
    except Exception as exc:
        raise RuntimeError("local_model_unavailable_" + type(exc).__name__) from None
    if len(raw) > 2 * 1024 * 1024:
        raise RuntimeError("local_model_response_limit")
    envelope = json.loads(raw)
    body = envelope.get("response")
    if not isinstance(body, str):
        raise RuntimeError("local_model_response_invalid")
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        first, last = body.find("{"), body.rfind("}")
        if first < 0 or last <= first:
            raise RuntimeError("model_did_not_return_json")
        result = json.loads(body[first:last + 1])
    source = result.get("source") if isinstance(result, dict) else None
    if isinstance(source, str) and source.strip().startswith(chr(96) * 3):
        lines = source.strip().splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == chr(96) * 3:
            lines = lines[:-1]
        source = chr(10).join(lines)
    return source

def synthesize(spec_path, model="huihui_ai/qwen2.5-abliterate:14b"):
    original = Path(spec_path)
    if original.is_symlink():
        raise ValueError("spec_symlink_rejected")
    path = original.resolve(strict=True)
    if not path.is_relative_to(SPECS.resolve()):
        raise ValueError("spec_must_live_in_specs_directory")
    raw = path.read_bytes()
    if len(raw) > 256 * 1024:
        raise ValueError("spec_too_large")
    spec = validate_spec(json.loads(raw))
    source = _ollama(model, spec)
    source_hash = validate_source(source)
    test_source = TEST_SOURCE
    test_hash = hashlib.sha256(test_source.encode("utf-8")).hexdigest()
    fixtures = {"schema": "legion-epoch-contract-fixtures/0.1", "test_cases": spec["test_cases"]}
    fixture_text = core.canonical(fixtures) + chr(10)
    fixture_hash = hashlib.sha256(fixture_text.encode("utf-8")).hexdigest()
    cell = QUARANTINE / spec["id"]
    if cell.exists() or cell.is_symlink():
        raise FileExistsError("candidate_already_exists")
    QUARANTINE.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".epoch-stage-", dir=QUARANTINE))
    try:
        (stage / "agent.py").write_text(source.rstrip() + chr(10), encoding="utf-8")
        (stage / "tests").mkdir(mode=0o700)
        (stage / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (stage / "tests" / "test_agent.py").write_text(test_source, encoding="utf-8")
        (stage / "fixtures.json").write_text(fixture_text, encoding="utf-8")
        manifest = {
            "schema": "legion-epoch-candidate/0.1", "id": spec["id"],
            "template": "ollama-generated", "capability": spec["capability"],
            "lifecycle": "QUARANTINED", "created_at": core.utc(),
            "creator": "LEGION EPOCH local-model synthesizer", "model": model,
            "spec_sha256": hashlib.sha256(raw).hexdigest(),
            "source_sha256": source_hash, "test_sha256": test_hash,
            "fixture_sha256": fixture_hash,
            "execution_contract": {"input": spec.get("input_schema", "json-object"),
                                   "output": "json-object"},
            "permissions": {"network": False, "filesystem_write": False,
                "service_control": False, "shell": False, "production_access": False},
            "promotion_requirements": {"minimum_verified_runs": 3,
                "independent_observers": 2, "human_approval": True, "canary_required": True}
        }
        (stage / "manifest.json").write_text(core.canonical(manifest) + chr(10), encoding="utf-8")
        (stage / "README.md").write_text("# " + spec["id"] + chr(10) + chr(10)
            + spec["purpose"] + chr(10) + chr(10)
            + "Generated by the local model and quarantined by EPOCH. "
            + "The acceptance suite is generated from the independent specification, not by the model."
            + chr(10), encoding="utf-8")
        os.chmod(stage, 0o700)
        for file in stage.rglob("*"):
            if file.is_file():
                os.chmod(file, 0o600)
        os.replace(stage, cell)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    conn = core.init_db()
    try:
        core.append_event(conn, "candidate_created", spec["id"], {
            "template": "ollama-generated", "capability": spec["capability"],
            "model": model, "source_sha256": source_hash,
            "test_sha256": test_hash, "fixture_sha256": fixture_hash,
            "spec_sha256": hashlib.sha256(raw).hexdigest()})
    finally:
        conn.close()
    return {"candidate": spec["id"], "lifecycle": "QUARANTINED",
        "model": model, "source_sha256": source_hash,
        "test_cases": len(spec["test_cases"]), "created": str(cell)}
