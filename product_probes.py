#!/usr/bin/env python3
"""Read-only, loopback-only E1+ liveness and interface-discovery probes for explicitly configured LEGION products."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import hashlib
import http.client
import json
import re
import shlex
import socket
import time

PORT_RE = re.compile(r"^[0-9]{1,5}$")
ENV_RE = re.compile(r"^[A-Z_][A-Z0-9_]{0,63}$")
MAX_CONFIG_BYTES = 1_048_576
MAX_BODY_BYTES = 65_536


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_text(path_text):
    path = Path(path_text)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("configuration_file_missing_or_unsafe")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise ValueError("configuration_file_too_large")
    return path.read_text(encoding="utf-8", errors="strict")


def _port_value(value):
    if not isinstance(value, str) or not PORT_RE.fullmatch(value.strip()):
        return None
    port = int(value.strip())
    return port if 1 <= port <= 65535 else None


def _env_values_from_unit(text, key):
    found = []
    for line in text.splitlines():
        if line.startswith("Environment="):
            try:
                tokens = shlex.split(line.split("=", 1)[1], posix=True)
            except ValueError:
                continue
            for token in tokens:
                name, sep, value = token.partition("=")
                if sep and name == key:
                    port = _port_value(value)
                    if port is not None:
                        found.append(("systemd_environment", port))
        elif line.startswith("EnvironmentFile="):
            raw = line.split("=", 1)[1].strip()
            try:
                files = shlex.split(raw, posix=True)
            except ValueError:
                continue
            for item in files:
                item = item.lstrip("-")
                if not item:
                    continue
                p = Path(item)
                if not p.is_absolute():
                    p = Path(".") / p
                try:
                    content = _safe_text(str(p))
                except (OSError, ValueError):
                    continue
                for env_line in content.splitlines():
                    stripped = env_line.strip()
                    if not stripped or stripped.startswith("#") or "=" not in stripped:
                        continue
                    name, value = stripped.split("=", 1)
                    if name.strip() == key:
                        port = _port_value(value.strip().strip("'\""))
                        if port is not None:
                            found.append(("environment_file", port))
    return found


def _execstart_ports(text):
    found = []
    for line in text.splitlines():
        if not line.startswith("ExecStart="):
            continue
        match = re.search(r"(?:^|\s)--port(?:=|\s+)([0-9]{1,5})(?:\s|$)", line)
        if match:
            port = _port_value(match.group(1))
            if port is not None:
                found.append(("systemd_execstart", port))
    return found


def _source_default(product):
    source = product.get("port_source_file")
    env_name = product.get("port_env")
    if not source or not env_name:
        return []
    text = _safe_text(source)
    pattern = (
        r"\bPORT\s*=\s*int\s*\(\s*os\.environ\.get\s*\(\s*['\"]"
        + re.escape(env_name)
        + r"['\"]\s*,\s*['\"]([0-9]{1,5})['\"]\s*\)\s*\)"
    )
    match = re.search(pattern, text)
    if not match:
        return []
    port = _port_value(match.group(1))
    return [("source_default", port)] if port is not None else []


def resolve_configured_port(product):
    """Resolve a port exclusively from the service unit or its declared source config."""
    unit_file = product.get("unit_config")
    if not isinstance(unit_file, str):
        return {"port": None, "source": None, "error": "unit_config_not_declared"}
    try:
        unit_text = _safe_text(unit_file)
    except (OSError, ValueError):
        return {"port": None, "source": None, "error": "unit_config_unreadable"}

    env_name = product.get("port_env")
    candidates = []
    if env_name:
        if not ENV_RE.fullmatch(env_name):
            return {"port": None, "source": None, "error": "port_env_invalid"}
        candidates.extend(_env_values_from_unit(unit_text, env_name))
        candidates.extend(_execstart_ports(unit_text))
        if not candidates:
            try:
                candidates.extend(_source_default(product))
            except (OSError, ValueError, UnicodeError):
                return {"port": None, "source": None, "error": "port_source_unreadable"}
    else:
        candidates.extend(_execstart_ports(unit_text))

    unique = sorted({port for _, port in candidates})
    if not unique:
        return {"port": None, "source": None, "error": "port_not_explicit_in_config"}
    if len(unique) != 1:
        return {"port": None, "source": None, "error": "port_configuration_conflict"}
    source = sorted({kind for kind, port in candidates if port == unique[0]})
    return {"port": unique[0], "source": "+".join(source), "error": None}


def _digest(record):
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()



def _mcp_event_json(body):
    """Read one bounded JSON-RPC result from either JSON or SSE MCP transport."""
    text = body.decode("utf-8", "strict")
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except (ValueError, TypeError):
        pass
    for line in text.splitlines():
        if line.startswith("data: "):
            value = json.loads(line[6:])
            if isinstance(value, dict):
                return value
    raise ValueError("mcp_event_missing")


def _mcp_request(port, path, payload, session_id=None, protocol_version=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
    headers = {
        "Host": "127.0.0.1:%d" % port,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Connection": "close",
        "User-Agent": "LEGION-EPOCH-E1PLUS/0.2",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    if protocol_version:
        headers["MCP-Protocol-Version"] = protocol_version
    try:
        conn.request("POST", path, body=json.dumps(payload), headers=headers)
        response = conn.getresponse()
        body = response.read(MAX_BODY_BYTES)
        result = _mcp_event_json(body) if response.status == 200 else None
        return response.status, response.getheader("Mcp-Session-Id"), result, len(body)
    finally:
        conn.close()


def _mcp_tools_list(port, path):
    """Initialize then list advertised tools; never execute a tool."""
    init_status, session_id, init_result, init_bytes = _mcp_request(
        port, path,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "legion-epoch-readonly-probe", "version": "0.1"},
            },
        },
    )
    if init_status != 200 or not isinstance(init_result, dict) or "result" not in init_result:
        return {"status": "failed", "http_status": init_status, "phase": "initialize"}
    server_info = init_result.get("result", {}).get("serverInfo", {})
    protocol = init_result.get("result", {}).get("protocolVersion")
    list_status, list_session, list_result, list_bytes = _mcp_request(
        port, path,
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        session_id=session_id,
        protocol_version=protocol,
    )
    if list_status != 200 or not isinstance(list_result, dict) or "result" not in list_result:
        return {"status": "failed", "http_status": list_status, "phase": "tools_list"}
    tools = list_result.get("result", {}).get("tools", [])
    if not isinstance(tools, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in tools
    ):
        return {"status": "failed", "http_status": list_status, "phase": "tools_list_schema"}
    return {
        "status": "passed",
        "http_status": list_status,
        "initialize_status": init_status,
        "protocol_version": protocol,
        "server_name": str(server_info.get("name", ""))[:100],
        "server_version": str(server_info.get("version", ""))[:40],
        "tool_count": len(tools),
        "tool_names": sorted({row["name"] for row in tools})[:100],
        "response_bytes_sampled": init_bytes + list_bytes,
    }

def probe_product_service(product, unit_state):
    """Probe an observed service via fixed 127.0.0.1; never invoke a product mutation."""
    captured_at = _utc()
    base = {
        "product_id": product.get("id"),
        "unit": product.get("unit"),
        "captured_at": captured_at,
        "observer_id": "legion-epoch",
        "target_host": "127.0.0.1",
        "read_only": True,
        "evidence_level": "E1+",
        "verification_status": "UNSIGNED_LIVENESS",
        "signature_verified": False,
        "functional_verified": False,
        "claim_scope": "service_liveness_or_interface_discovery",
    }
    if not unit_state:
        return {**base, "status": "unit_not_observed", "probe_kind": product.get("probe_kind")}
    if unit_state.get("active_state") != "active" or (
        unit_state.get("sub_state") != "running" and not unit_state.get("main_pid")
    ):
        return {**base, "status": "unit_not_running", "probe_kind": product.get("probe_kind")}

    resolved = resolve_configured_port(product)
    if resolved["port"] is None:
        return {**base, "status": "port_unresolved", "probe_kind": product.get("probe_kind"),
                "port_source": resolved.get("error")}

    port = resolved["port"]
    kind = product.get("probe_kind")
    started = time.monotonic()
    record = {
        **base,
        "port": port,
        "port_source": resolved["source"],
        "probe_kind": kind,
    }

    try:
        if kind == "tcp_connect":
            with socket.create_connection(("127.0.0.1", port), timeout=1.5):
                pass
            record.update({"status": "transport_only", "http_status": None})
        elif kind == "mcp_tools_list":
            path = product.get("probe_path", "/mcp")
            if (not isinstance(path, str) or not path.startswith("/")
                    or path.startswith("//") or ".." in path.split("/")
                    or any(ch in path for ch in "\\r\\n?#")):
                raise ValueError("probe_path_invalid")
            mcp = _mcp_tools_list(port, path)
            record.update(mcp)
            record["status"] = mcp.get("status", "failed")
            record["http_status"] = mcp.get("http_status")
            record["response_sha256"] = hashlib.sha256(
                json.dumps(mcp, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
        elif kind == "http_get":
            expected = product.get("expected_status", [200])
            # Validate the policy before attempting network access. Invalid status
            # contracts fail deterministically even when no local listener exists.
            if (not isinstance(expected, list) or not expected
                    or any(type(code) is not int or not 200 <= code < 300
                           for code in expected)):
                raise ValueError("expected_status_must_contain_only_2xx_codes")
            path = product.get("probe_path")
            if (not isinstance(path, str) or not path.startswith("/")
                    or path.startswith("//") or ".." in path.split("/")
                    or any(ch in path for ch in "\r\n?#")):
                raise ValueError("probe_path_invalid")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            try:
                conn.request("GET", path, headers={
                    "Host": "127.0.0.1",
                    "Connection": "close",
                    "User-Agent": "LEGION-EPOCH-E1PLUS/0.2",
                    "Accept": "application/json,text/plain,*/*",
                })
                response = conn.getresponse()
                body = response.read(MAX_BODY_BYTES)
                # A non-2xx response can never establish liveness/interface success.
                passed = 200 <= response.status < 300 and response.status in expected
                record.update({
                    "status": "passed" if passed else "failed",
                    "http_status": response.status,
                    "expected_status": expected,
                    "response_bytes_sampled": len(body),
                    "response_sha256": hashlib.sha256(body).hexdigest(),
                })
                expected_routes = product.get("expected_routes")
                expected_route = product.get("expected_route")
                if expected_routes is not None or expected_route is not None:
                    try:
                        schema = json.loads(body.decode("utf-8"))
                        paths = schema.get("paths", {}) if isinstance(schema, dict) else {}
                        if not isinstance(paths, dict):
                            raise ValueError("openapi_paths_invalid")
                        required = {}
                        if expected_routes is not None:
                            if not isinstance(expected_routes, dict) or not expected_routes:
                                raise ValueError("expected_routes_invalid")
                            allowed_methods = {"get", "post", "put", "patch", "delete",
                                               "head", "options", "trace"}
                            for route, methods in expected_routes.items():
                                if (not isinstance(route, str) or not route.startswith("/")
                                        or not isinstance(methods, list) or not methods
                                        or any(not isinstance(method, str)
                                               or method.lower() not in allowed_methods
                                               for method in methods)):
                                    raise ValueError("expected_routes_invalid")
                                required[route] = [method.lower() for method in methods]
                        if expected_route is not None:
                            if (not isinstance(expected_route, str)
                                    or not expected_route.startswith("/")):
                                raise ValueError("expected_route_invalid")
                            required.setdefault(expected_route, [])
                        missing = []
                        for route, methods in required.items():
                            route_item = paths.get(route)
                            if not isinstance(route_item, dict):
                                missing.append({"path": route, "reason": "path_missing"})
                                continue
                            for method in methods:
                                if method not in route_item:
                                    missing.append({"path": route, "method": method,
                                                    "reason": "method_missing"})
                        if missing:
                            record["status"] = "failed"
                            record["route_contract"] = "missing"
                            record["missing_routes"] = missing
                        else:
                            record["route_contract"] = "present"
                            record["verified_routes"] = required
                    except (UnicodeDecodeError, ValueError, AttributeError, TypeError):
                        record["status"] = "failed"
                        record["route_contract"] = "invalid_openapi"
            finally:
                conn.close()
        else:
            raise ValueError("probe_kind_not_supported")
    except Exception as exc:
        record.update({"status": "failed", "http_status": None,
                       "error_type": type(exc).__name__})
    record["latency_ms"] = round((time.monotonic() - started) * 1000, 2)
    # The response body is never retained. Only its digest and bounded sample size remain.
    record["evidence_sha256"] = _digest(record)
    return record


def collect_product_evidence(products, units_by_scope):
    """Collect unsigned local observations only; these are E1+ and never E2 proofs."""
    probes = []
    for product in products:
        scope = product.get("scope")
        unit = product.get("unit")
        state = units_by_scope.get((scope, unit))
        probe = probe_product_service(product, state)
        probe["evidence_level"] = "E1+"
        probe["verification_status"] = "UNSIGNED_LIVENESS"
        probe["signature_verified"] = False
        probe["functional_verified"] = False
        probes.append(probe)
    # Signed evidence can only be imported through the telemetry verifier trust boundary.
    # Local HTTP/TCP/MCP discovery probes never manufacture independent_verifications.
    return probes, []
