import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import product_probes as p


class ProductProbeTests(unittest.TestCase):
    def make_product(self, directory, service, source=None, env=None):
        unit = directory / (service + ".service")
        unit.write_text(
            "[Service]\nExecStart=/usr/bin/python app.py\n"
            + (f"Environment={env}\n" if env else "")
        )
        row = {
            "id": service,
            "unit": service + ".service",
            "scope": "user",
            "unit_config": str(unit),
            "probe_kind": "http_get",
            "probe_path": "/health",
            "expected_status": [200],
            "capabilities": ["test_capability"],
        }
        if source:
            row["port_env"] = "SEAL_PORT"
            row["port_source_file"] = str(source)
        return row

    def test_port_from_execstart_is_explicit(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "api.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/uvicorn app:api --host 127.0.0.1 --port 8877\n")
            result = p.resolve_configured_port({"unit_config": str(unit)})
            self.assertEqual(result["port"], 8877)
            self.assertEqual(result["source"], "systemd_execstart")

    def test_port_from_unit_environment_is_explicit(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "drift.service"
            unit.write_text("[Service]\nEnvironment=DRIFT_PORT=8898 LOG_LEVEL=warning\nExecStart=/usr/bin/python app.py\n")
            result = p.resolve_configured_port({"unit_config": str(unit), "port_env": "DRIFT_PORT"})
            self.assertEqual(result["port"], 8898)

    def test_port_from_source_default_is_explicit(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "seal.service"
            source = Path(td) / "seal_server.py"
            unit.write_text("[Service]\nExecStart=/usr/bin/python seal_server.py\n")
            source.write_text('PORT = int(os.environ.get("SEAL_PORT", "8832"))\n')
            result = p.resolve_configured_port({
                "unit_config": str(unit), "port_env": "SEAL_PORT",
                "port_source_file": str(source),
            })
            self.assertEqual(result["port"], 8832)
            self.assertEqual(result["source"], "source_default")

    def test_unconfigured_port_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "unknown.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/python app.py\n")
            result = p.resolve_configured_port({"unit_config": str(unit)})
            self.assertIsNone(result["port"])
            self.assertEqual(result["error"], "port_not_explicit_in_config")

    def test_conflicting_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "conflict.service"
            unit.write_text("[Service]\nEnvironment=APP_PORT=8001\nExecStart=/usr/bin/app --port 8002\n")
            result = p.resolve_configured_port({"unit_config": str(unit), "port_env": "APP_PORT"})
            self.assertEqual(result["error"], "port_configuration_conflict")

    def test_inactive_units_are_not_probed(self):
        product = {"id": "svc", "unit": "svc.service", "scope": "user", "probe_kind": "http_get"}
        result = p.probe_product_service(product, {"active_state": "inactive", "sub_state": "dead"})
        self.assertEqual(result["status"], "unit_not_running")

    def test_probe_destination_is_fixed_to_loopback(self):
        product = {"id": "svc", "unit": "svc.service", "scope": "user",
                   "probe_kind": "tcp_connect", "unit_config": "/does/not/exist"}
        with patch.object(p.socket, "create_connection") as connect:
            p.probe_product_service(product, {"active_state": "active", "sub_state": "running", "main_pid": 123})
            connect.assert_not_called()  # unresolved port means no destination is attempted

    def test_successful_read_only_probe_is_e1_plus_not_e2(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "svc.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8123\n")
            product = {
                "id": "svc", "unit": "svc.service", "scope": "user",
                "unit_config": str(unit), "probe_kind": "http_get",
                "probe_path": "/health", "expected_status": [200],
                "capabilities": ["test_capability"],
            }
            with patch.object(p.http.client, "HTTPConnection") as connection:
                conn = connection.return_value
                response = conn.getresponse.return_value
                response.status = 200
                response.read.return_value = b'{"status":"ok"}'
                probes, proofs = p.collect_product_evidence(
                    [product],
                    {("user", "svc.service"): {
                        "active_state": "active", "sub_state": "running", "main_pid": 123
                    }},
                )
            self.assertEqual(probes[0]["status"], "passed")
            self.assertEqual(probes[0]["evidence_level"], "E1+")
            self.assertEqual(probes[0]["verification_status"], "UNSIGNED_LIVENESS")
            self.assertFalse(probes[0]["signature_verified"])
            self.assertFalse(probes[0]["functional_verified"])
            self.assertEqual(proofs, [])
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args[0], "GET")
            self.assertEqual(conn.request.call_args.args[1], "/health")

    def test_tcp_probe_is_transport_only_not_capability_verification(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "svc.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8123\n")
            product = {"id": "svc", "unit": "svc.service", "scope": "user",
                       "unit_config": str(unit), "probe_kind": "tcp_connect",
                       "capabilities": ["test_capability"]}
            with patch.object(p.socket, "create_connection") as connect:
                connect.return_value.__enter__.return_value = object()
                probes, proofs = p.collect_product_evidence(
                    [product], {("user", "svc.service"): {
                        "active_state": "active", "sub_state": "running", "main_pid": 12
                    }}
                )
            self.assertEqual(probes[0]["status"], "transport_only")
            self.assertEqual(proofs, [])
            self.assertEqual(connect.call_args.args[0], ("127.0.0.1", 8123))

    def test_http_404_is_never_passed_even_if_config_lists_404(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "receipt.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8810\n")
            product = {
                "id": "receipt", "unit": "receipt.service", "scope": "system",
                "unit_config": str(unit), "probe_kind": "http_get",
                "probe_path": "/", "expected_status": [404],
            }
            with patch.object(p.http.client, "HTTPConnection") as connection:
                result = p.probe_product_service(product, {
                    "active_state": "active", "sub_state": "running", "main_pid": 123
                })
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["error_type"], "ValueError")
            self.assertNotEqual(result["status"], "passed")
            connection.assert_not_called()

    def test_http_404_with_2xx_contract_is_failed(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "receipt.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8810\n")
            product = {
                "id": "receipt", "unit": "receipt.service", "scope": "system",
                "unit_config": str(unit), "probe_kind": "http_get",
                "probe_path": "/openapi.json", "expected_status": [200],
            }
            with patch.object(p.http.client, "HTTPConnection") as connection:
                conn = connection.return_value
                response = conn.getresponse.return_value
                response.status = 404
                response.read.return_value = b'{"detail":"Not Found"}'
                result = p.probe_product_service(product, {
                    "active_state": "active", "sub_state": "running", "main_pid": 123
                })
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["http_status"], 404)

    def test_openapi_expected_routes_and_methods_are_verified(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "receipt.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8810\n")
            schema = {
                "openapi": "3.1.0",
                "paths": {
                    "/api/log": {"post": {"responses": {"200": {"description": "ok"}}}},
                    "/r/{hash_id}": {"get": {"responses": {"200": {"description": "ok"}}}},
                },
            }
            product = {
                "id": "receipt", "unit": "receipt.service", "scope": "system",
                "unit_config": str(unit), "probe_kind": "http_get",
                "probe_path": "/openapi.json", "expected_status": [200],
                "expected_routes": {"/api/log": ["post"], "/r/{hash_id}": ["get"]},
            }
            with patch.object(p.http.client, "HTTPConnection") as connection:
                conn = connection.return_value
                response = conn.getresponse.return_value
                response.status = 200
                response.read.return_value = json.dumps(schema).encode()
                result = p.probe_product_service(product, {
                    "active_state": "active", "sub_state": "running", "main_pid": 123
                })
            self.assertEqual(result["status"], "passed")
            self.assertEqual(result["route_contract"], "present")
            self.assertEqual(result["verified_routes"], product["expected_routes"])
            self.assertFalse(result["functional_verified"])

    def test_openapi_missing_method_fails_contract(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "receipt.service"
            unit.write_text("[Service]\nExecStart=/usr/bin/app --port 8810\n")
            schema = {"openapi": "3.1.0", "paths": {
                "/api/log": {"get": {"responses": {"200": {"description": "wrong method"}}}},
            }}
            product = {
                "id": "receipt", "unit": "receipt.service", "scope": "system",
                "unit_config": str(unit), "probe_kind": "http_get",
                "probe_path": "/openapi.json", "expected_status": [200],
                "expected_routes": {"/api/log": ["post"]},
            }
            with patch.object(p.http.client, "HTTPConnection") as connection:
                conn = connection.return_value
                response = conn.getresponse.return_value
                response.status = 200
                response.read.return_value = json.dumps(schema).encode()
                result = p.probe_product_service(product, {
                    "active_state": "active", "sub_state": "running", "main_pid": 123
                })
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["route_contract"], "missing")
            self.assertEqual(result["missing_routes"][0]["reason"], "method_missing")




class MCPTransportCompatibilityTests(unittest.TestCase):
    def test_mcp_event_parser_accepts_json_response(self):
        value = {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-11-25"}}
        self.assertEqual(p._mcp_event_json(json.dumps(value).encode()), value)

    def test_mcp_event_parser_accepts_sse_response(self):
        value = {"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}
        body = ("event: message\ndata: " + json.dumps(value) + "\n\n").encode()
        self.assertEqual(p._mcp_event_json(body), value)

    def test_mcp_initialize_uses_returned_protocol_on_tools_list(self):
        initialize = {
            "result": {
                "protocolVersion": "2025-11-25",
                "serverInfo": {"name": "legion-epoch", "version": "0.3.2"}
            }
        }
        listed = {"result": {"tools": [
            {"name": "epoch_status"}, {"name": "epoch_verify_audit"}
        ]}}
        with patch.object(p, "_mcp_request", side_effect=[
            (200, None, initialize, 128),
            (200, None, listed, 256)
        ]) as request:
            result = p._mcp_tools_list(8912, "/mcp")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["tool_count"], 2)
        self.assertEqual(result["server_name"], "legion-epoch")
        self.assertEqual(request.call_args.kwargs["protocol_version"], "2025-11-25")
        self.assertEqual(request.call_args.args[2]["method"], "tools/list")

if __name__ == "__main__":
    unittest.main()

class MCPProbeTests(unittest.TestCase):
    def test_mcp_initialize_and_tools_list_is_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            unit = Path(td) / "mcp.service"
            unit.write_text("[Service]\nEnvironment=MCP_PORT=8802\nExecStart=/usr/bin/python server.py\n")
            product = {
                "id": "mcp", "unit": "mcp.service", "scope": "user",
                "unit_config": str(unit), "port_env": "MCP_PORT",
                "probe_kind": "mcp_tools_list", "probe_path": "/mcp",
                "capabilities": ["mcp_tool_delivery"],
            }
            with patch.object(p, "_mcp_tools_list", return_value={
                "status": "passed", "http_status": 200, "protocol_version": "2025-03-26",
                "server_name": "LEGION Verify", "tool_count": 5,
                "tool_names": ["verify_evidence_bundle", "verify_mcp_server"],
                "response_bytes_sampled": 512,
            }) as mcp_list:
                probes, proofs = p.collect_product_evidence(
                    [product], {("user", "mcp.service"): {
                        "active_state": "active", "sub_state": "running", "main_pid": 123
                    }}
                )
            mcp_list.assert_called_once_with(8802, "/mcp")
            self.assertEqual(probes[0]["status"], "passed")
            self.assertEqual(probes[0]["evidence_level"], "E1+")
            self.assertFalse(probes[0]["signature_verified"])
            self.assertFalse(probes[0]["functional_verified"])
            self.assertEqual(proofs, [])
            # The probe lists metadata only; it never invokes tools/call.
            self.assertNotIn("tool_results", probes[0])


if __name__ == "__main__":
    unittest.main()
