import json
import os
import sqlite3
from pathlib import Path
import tempfile
import unittest

from audit_assets import scan_assets, write_reports


class AssetAuditTests(unittest.TestCase):
    def test_graveyard_is_container_not_agent_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            graveyard = home / "agent-graveyard"
            graveyard.mkdir()
            (graveyard / "agent-old").mkdir()
            report = scan_assets(home)
            self.assertEqual(report["records"][0]["classification"], "ARCHIVE_CONTAINER")

    def test_graveyard_children_are_counted_separately_and_db_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            graveyard = home / "agent-graveyard"
            archived = graveyard / "agent-old"
            archived.mkdir(parents=True)
            db = archived / "data.db"
            connection = sqlite3.connect(db)
            connection.execute("CREATE TABLE evidence (id INTEGER PRIMARY KEY, value TEXT)")
            connection.execute("INSERT INTO evidence(value) VALUES ('old')")
            connection.commit()
            connection.close()
            before = db.read_bytes()
            report = scan_assets(home)
            self.assertEqual(report["total"], 1)
            summary = report["archived_summary"]
            self.assertEqual(summary["project_count"], 1)
            project = summary["roots"][0]["projects"][0]
            self.assertEqual(project["lifecycle"], "archived")
            self.assertEqual(project["database_file_count"], 1)
            self.assertEqual(project["database_integrity"], "checked_read_only")
            self.assertEqual(project["database_rows"], 1)
            self.assertEqual(db.read_bytes(), before)

    def test_quarantine_children_are_separate_from_live_asset_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent-live").mkdir()
            quarantine = root / ".quarantine_unverified"
            candidate = quarantine / "agent-not-enrolled"
            candidate.mkdir(parents=True)
            (candidate / "data.db").write_bytes(b"placeholder")
            report = scan_assets(root)
            self.assertEqual(report["total"], 1)
            self.assertEqual(report["quarantine_summary"]["project_count"], 1)
            self.assertEqual(
                report["quarantine_summary"]["roots"][0]["projects"][0]["lifecycle"],
                "quarantined"
            )

    def test_source_only_folder_is_not_enrolled(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / "agent-example"
            folder.mkdir()
            (folder / "main.py").write_text("print('x')", encoding="utf-8")
            report = scan_assets(home)
            row = report["records"][0]
            self.assertEqual(row["classification"], "SOURCE_PRESENT_UNQUALIFIED")
            self.assertFalse(report["enrollment_performed"])

    def test_implementation_candidate_is_only_a_review_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / "agent-example"
            folder.mkdir()
            for name in ("README.md", "test_agent.py", "pyproject.toml", "main.py"):
                (folder / name).write_text("metadata", encoding="utf-8")
            row = scan_assets(home)["records"][0]
            self.assertEqual(row["classification"], "IMPLEMENTATION_CANDIDATE")
            self.assertEqual(row["manifest_state"], "manifest_missing")

    def test_valid_manifest_is_required_for_enrollment_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / "agent-example"
            folder.mkdir()
            manifest = {
                "schema": "legion-epoch-agent/0.1",
                "id": "agent-example",
                "version": "0.1.0",
                "entrypoint": "main.py",
                "units": [],
                "capabilities": ["document_classification"],
            }
            (folder / "legion-epoch.json").write_text(json.dumps(manifest), encoding="utf-8")
            (folder / "main.py").write_text("pass", encoding="utf-8")
            row = scan_assets(home)["records"][0]
            self.assertEqual(row["classification"], "ENROLLED_MANIFEST_VALID")

    def test_write_reports_refreshes_dashboard_pointer_atomically_and_privately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "state").mkdir()
            (root / "evidence" / "reviews").mkdir(parents=True)
            latest = root / "state" / "asset_audit_latest.json"
            latest.write_text('{"schema":"stale"}', encoding="utf-8")
            os.chmod(latest, 0o664)
            report = {
                "schema": "legion-epoch-asset-audit/0.1",
                "generated_at": "2026-12-08T10:00:00+00:00",
                "total": 0,
                "records": [],
                "enrollment_performed": False,
                "production_mutations": False,
            }

            result = write_reports(report, root)

            self.assertEqual(json.loads(latest.read_text(encoding="utf-8")), report)
            receipt = Path(result["report_path"])
            self.assertTrue(receipt.is_file())
            self.assertEqual(json.loads(receipt.read_text(encoding="utf-8")), report)
            self.assertEqual(result["latest_path"], str(latest))
            self.assertEqual(latest.stat().st_mode & 0o777, 0o600)
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)

    def test_write_reports_refuses_symlinked_latest_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "state").mkdir()
            (root / "evidence" / "reviews").mkdir(parents=True)
            target = root / "state" / "target.json"
            target.write_text('{"must":"remain"}', encoding="utf-8")
            latest = root / "state" / "asset_audit_latest.json"
            latest.symlink_to(target)
            report = {"schema": "legion-epoch-asset-audit/0.1", "records": []}

            with self.assertRaisesRegex(ValueError, "symlink"):
                write_reports(report, root)

            self.assertTrue(latest.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), '{"must":"remain"}')


if __name__ == "__main__":
    unittest.main()
