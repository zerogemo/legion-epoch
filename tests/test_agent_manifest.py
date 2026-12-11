import json
import tempfile
import unittest
from pathlib import Path
import epoch_core as e

class AgentManifestTests(unittest.TestCase):
    def test_valid_manifest_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"agent-example"
            root.mkdir()
            data={"schema":"legion-epoch-agent/0.1","id":"agent-example","version":"0.1.0",
                "entrypoint":"agent.py","units":["agent-example.service"],
                "capabilities":["document_classification","customer_support"]}
            (root/"legion-epoch.json").write_text(json.dumps(data))
            manifest,state=e.parse_agent_manifest(root)
            self.assertEqual(state,"manifest_valid")
            self.assertEqual(manifest["capabilities"],["customer_support","document_classification"])

    def test_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"agent-example"
            root.mkdir()
            data={"schema":"legion-epoch-agent/0.1","id":"agent-example","version":"0.1.0",
                "entrypoint":"../secret.txt","units":[],"capabilities":["document_classification"]}
            (root/"legion-epoch.json").write_text(json.dumps(data))
            manifest,state=e.parse_agent_manifest(root)
            self.assertIsNone(manifest)
            self.assertEqual(state,"manifest_entrypoint_invalid")

    def test_missing_manifest_is_not_an_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"agent-example"
            root.mkdir()
            manifest,state=e.parse_agent_manifest(root)
            self.assertIsNone(manifest)
            self.assertEqual(state,"manifest_missing")

if __name__ == "__main__":
    unittest.main()
