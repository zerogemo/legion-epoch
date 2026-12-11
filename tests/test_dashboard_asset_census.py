import json
from pathlib import Path
import tempfile
import unittest

import dashboard_server
import epoch_core


class DashboardAssetCensusTests(unittest.TestCase):
    def test_dashboard_returns_asset_census_summary_when_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "state").mkdir()
            (root / "state" / "asset_audit_latest.json").write_text(json.dumps({
                "schema": "legion-epoch-asset-audit/0.3",
                "generated_at": "2026-12-12T00:00:00+00:00",
                "total": 12,
                "unique_directory_names": 11,
                "counts": {"SOURCE_PRESENT_UNQUALIFIED": 7, "PLACEHOLDER_OR_UNKNOWN": 5},
                "root_summaries": {"/tmp/agents": {"path_count": 12, "classification_counts": {"SOURCE_PRESENT_UNQUALIFIED": 7}}},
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
                "enrollment_performed": False,
                "runtime_verification_performed": False
            }), encoding="utf-8")
            data = dashboard_server.asset_audit_summary(root / "state" / "asset_audit_latest.json")
            self.assertEqual(data["total_paths"], 12)
            self.assertEqual(data["archived_summary"]["project_count"], 437)
            self.assertEqual(data["archived_summary"]["container_directory_count"], 440)
            self.assertEqual(data["archived_summary"]["roots"][0]["database_integrity_counts"]["ok"], 436)
            self.assertEqual(data["quarantine_summary"]["project_count"], 23)
            self.assertFalse(data["enrollment_performed"])
            self.assertFalse(data["runtime_verification_performed"])

    def test_asset_audit_is_read_only_and_marks_runtime_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent-one").mkdir()
            report = __import__("audit_assets").scan_assets([root])
            self.assertFalse(report["enrollment_performed"])
            self.assertFalse(report["runtime_verification_performed"])
            self.assertEqual(report["total"], 1)


if __name__ == "__main__":
    unittest.main()
