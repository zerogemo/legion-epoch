import json
from pathlib import Path
import tempfile
import unittest

from epoch_core import discover_project_entities


class MultiRootDiscoveryTests(unittest.TestCase):
    def test_project_folder_is_not_an_enrolled_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent-alpha").mkdir()
            (root / "agent-alpha" / "collector.py").write_text("print('collector')", encoding="utf-8")
            rows = discover_project_entities([], [], [root])
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["kind"], "unclassified")
            self.assertEqual(rows[0]["runtime"], "UNOBSERVED")
            self.assertEqual(rows[0]["enrollment"], "manifest_missing")
            self.assertEqual(rows[0]["source_root"], str(root))

    def test_valid_manifest_enrolls_but_runtime_remains_unobserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agent = root / "agent-beta"
            agent.mkdir()
            (agent / "worker.py").write_text("def run(): return {'ok': True}", encoding="utf-8")
            (agent / "legion-epoch.json").write_text(json.dumps({
                "schema": "legion-epoch-agent/0.1", "id": "agent-beta",
                "version": "0.1.0", "entrypoint": "worker.py", "units": [],
                "capabilities": ["document_processing"]
            }), encoding="utf-8")
            row = discover_project_entities([], [], [root])[0]
            self.assertEqual(row["kind"], "agent")
            self.assertEqual(row["enrollment"], "manifest_valid")
            self.assertEqual(row["runtime"], "UNOBSERVED")

    def test_configured_entity_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent-gamma").mkdir()
            self.assertEqual(discover_project_entities(
                [{"id": "agent-gamma", "kind": "agent"}], [], [root]), [])

    def test_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target"
            target.mkdir()
            (root / "agent-delta").symlink_to(target, target_is_directory=True)
            self.assertEqual(discover_project_entities([], [], [root]), [])

    def test_non_agent_and_hidden_quarantine_roots_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("_quarantine", ".hidden-agent", "normal-project"):
                (root / name).mkdir()
            self.assertEqual(discover_project_entities([], [], [root]), [])


if __name__ == "__main__":
    unittest.main()
