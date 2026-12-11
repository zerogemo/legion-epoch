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
                "schema": "legion-epoch-asset-audit/0.2",
                "generated_at": "2026-12-12T00:00:00+00:00",
                "total": 12,
                "unique_directory_names": 11,
                "counts": {"SOURCE_PRESENT_UNQUALIFIED": 7, "PLACEHOLDER_OR_UNKNOWN": 5},
                "root_summaries": {"/tmp/agents": {"path_count": 12, "classification_counts": {"SOURCE_PRESENT_UNQUALIFIED": 7}}},
                "enrollment_performed": False,
                "runtime_verification_performed": False
            }), encoding="utf-8")
            self.assertTrue((root / "state" / "asset_audit_latest.json").is_file())
            data = dashboard_server.safe_json(root / "state" / "asset_audit_latest.json")
            self.assertEqual(data["total"], 12)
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
