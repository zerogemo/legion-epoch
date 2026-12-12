import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import mcp_server


class McpReadOnlyToolsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.latest = self.root / "latest.json"
        self.latest.write_text(json.dumps({
            "captured_at": "2026-12-12T00:00:00+00:00",
            "cycle_id": "test-cycle",
            "snapshot": {
                "entities": [
                    {"id": "agent-alpha", "kind": "agent", "presence": "present",
                     "enrollment": "manifest_valid", "runtime": "RUNNING",
                     "capabilities": ["document_processing"], "unit_states": []},
                    {"id": "agent-beta", "kind": "unclassified", "presence": "present",
                     "enrollment": "manifest_missing", "runtime": "UNOBSERVED",
                     "capabilities": [], "unit_states": []}
                ],
                "meta_supervision": {"verified_telemetry": []},
                "independent_verifications": []
            },
            "graph": {
                "agent_count": 1,
                "strategic_capabilities": [
                    {"id": "fleet_observability", "coverage": "partial",
                     "declared_providers": ["agent-alpha"], "providers": []}
                ],
                "declared_provider_map": {"fleet_observability": ["agent-alpha"]},
                "observed_provider_map": {},
                "overlap_candidates": []
            },
            "plan": {
                "evidence_gaps": {"functional": "unknown"},
                "actions": [{"type": "TEST_REVIEW", "subject": "agent-alpha"}]
            },
            "candidate_governance": {"candidate_records": [
                {"id": "candidate-a", "lifecycle": "QUARANTINED", "promotion": "BLOCKED"}
            ]}
        }), encoding="utf-8")
        self.addCleanup(self.temp.cleanup)
        self.patcher = patch.object(mcp_server.core, "LATEST", self.latest)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.root_patcher = patch.object(mcp_server, "ROOT", self.root)
        self.root_patcher.start()
        self.addCleanup(self.root_patcher.stop)
        self.core_root_patcher = patch.object(mcp_server.core, "ROOT", self.root)
        self.core_root_patcher.start()
        self.addCleanup(self.core_root_patcher.stop)

    def test_server_registers_six_read_only_tools(self):
        tools = asyncio.run(mcp_server.server.list_tools())
        names = {tool.name for tool in tools}
        self.assertEqual(names, {
            "epoch_status", "epoch_search_projects", "epoch_capability_graph",
            "epoch_evidence_gaps", "epoch_project_census", "epoch_verify_audit"
        })

    def test_search_does_not_promote_unmanifested_folder(self):
        result = mcp_server.epoch_search_projects("agent-beta")
        self.assertEqual(result["returned"], 1)
        self.assertEqual(result["projects"][0]["kind"], "unclassified")
        self.assertEqual(result["projects"][0]["runtime"], "UNOBSERVED")

    def test_search_filters_by_kind(self):
        result = mcp_server.epoch_search_projects(kind="agent")
        self.assertEqual([x["id"] for x in result["projects"]], ["agent-alpha"])

    def test_status_uses_current_ledger_verification(self):
        with patch.object(mcp_server.core, "verify_ledger",
                          return_value={"valid": True, "events": 10, "head": "a" * 64}):
            result = mcp_server.epoch_status()
        self.assertEqual(result["entities"], 2)
        self.assertEqual(result["declared_agents"], 1)
        self.assertEqual(result["runtimes"]["UNOBSERVED"], 1)
        self.assertTrue(result["audit"]["valid"])
        self.assertFalse(result["production_mutations"])

    def test_capability_graph_keeps_declared_and_observed_separate(self):
        result = mcp_server.epoch_capability_graph()
        self.assertEqual(result["declared_provider_map"]["fleet_observability"], ["agent-alpha"])
        self.assertEqual(result["observed_provider_map"], {})

    def test_evidence_gaps_returns_quarantined_candidate_not_promotion(self):
        result = mcp_server.epoch_evidence_gaps()
        self.assertEqual(result["evidence_gaps"]["functional"], "unknown")
        self.assertEqual(result["candidates"][0]["promotion"], "BLOCKED")
        self.assertFalse(result["automatic_mutation"])

    def test_census_fails_closed_when_missing(self):
        result = mcp_server.epoch_project_census()
        self.assertEqual(result["state"], "not_run")
        self.assertFalse(result["enrollment_performed"])
        self.assertFalse(result["runtime_verification_performed"])

    def test_census_reads_audit_receipt_without_promoting_assets(self):
        census = self.root / "asset_audit_latest.json"
        census.write_text(json.dumps({
            "schema": "legion-epoch-asset-audit/0.2", "total": 12,
            "unique_directory_names": 11, "duplicate_name_groups": 1,
            "counts": {"SOURCE_PRESENT_UNQUALIFIED": 7},
            "root_summaries": {"/tmp/fleet": {"path_count": 12}},
            "archived_summary": {
                "project_count": 437,
                "container_directory_count": 440,
                "non_project_directory_count": 3,
                "duplicate_directory_names": {},
                "name_matches_with_current_projects": ["agent-old"],
                "roots": [{
                    "path": "/tmp/graveyard", "project_count": 437,
                    "classification_counts": {"PLACEHOLDER_OR_UNKNOWN": 420},
                    "totals": {"database_files": 436, "database_rows": 6261},
                    "database_integrity_counts": {"ok": 436},
                    "container_directory_count": 440, "non_project_directory_count": 3
                }]
            },
            "quarantine_summary": {
                "project_count": 23,
                "roots": [{
                    "path": "/tmp/quarantine", "project_count": 23,
                    "classification_counts": {"PLACEHOLDER_OR_UNKNOWN": 22},
                    "totals": {"database_files": 23, "database_rows": 134},
                    "database_integrity_counts": {"ok": 23}
                }]
            },
            "enrollment_performed": False, "runtime_verification_performed": False
        }), encoding="utf-8")
        (self.root / "state").mkdir()
        target = self.root / "state" / "asset_audit_latest.json"
        target.write_text(census.read_text(encoding="utf-8"), encoding="utf-8")
        result = mcp_server.epoch_project_census()
        self.assertEqual(result["total_paths"], 12)
        self.assertEqual(result["duplicate_name_groups"], 1)
        self.assertEqual(result["archived_project_count"], 437)
        self.assertEqual(result["archived_container_directory_count"], 440)
        self.assertEqual(result["archived_roots"][0]["database_integrity_counts"]["ok"], 436)
        self.assertEqual(result["quarantined_project_count"], 23)
        self.assertFalse(result["enrollment_performed"])

    def test_loopback_host_guard(self):
        self.assertTrue(mcp_server.ipaddress.ip_address("127.0.0.1").is_loopback)
        self.assertFalse(mcp_server.ipaddress.ip_address("0.0.0.0").is_loopback)

    def test_stdio_transport_is_available_for_local_clients(self):
        with patch.object(mcp_server.server, "run") as run, patch.object(
            sys, "argv", ["mcp_server.py", "--transport", "stdio"]
        ):
            mcp_server.main()
        run.assert_called_once_with(transport="stdio")

    def test_http_transport_rejects_non_loopback_bind(self):
        with patch.object(
            sys, "argv", ["mcp_server.py", "--transport", "streamable-http", "--host", "0.0.0.0"]
        ):
            with self.assertRaises(SystemExit):
                mcp_server.main()


if __name__ == "__main__":
    unittest.main()
