import json
from pathlib import Path
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class MCPBundleManifestTests(unittest.TestCase):
    def test_manifest_declares_supported_uv_stdio_bundle(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["manifest_version"], "0.4")
        self.assertEqual(manifest["name"], "legion-epoch")
        self.assertEqual(manifest["version"], "0.3.2")
        self.assertEqual(manifest["license"], "MIT")
        self.assertEqual(manifest["server"]["type"], "uv")
        self.assertEqual(manifest["server"]["entry_point"], "mcp_server.py")
        self.assertEqual(manifest["server"]["mcp_config"]["command"], "uv")
        args = manifest["server"]["mcp_config"]["args"]
        self.assertIn("--transport", args)
        self.assertIn("stdio", args)
        self.assertIn("--epoch-root", args)
        self.assertIn("${user_config.epoch_root}", args)
        self.assertEqual(manifest["user_config"]["epoch_root"]["type"], "directory")
        self.assertTrue(manifest["user_config"]["epoch_root"]["required"])
        self.assertEqual(manifest["compatibility"]["platforms"], ["linux"])

    def test_uv_project_declares_only_runtime_dependency(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["project"]["name"], "legion-epoch-mcp")
        self.assertGreaterEqual(project["project"]["requires-python"], ">=3.10")
        self.assertIn("mcp>=2.1.1,<3", project["project"]["dependencies"])
        self.assertFalse(project["tool"]["uv"]["package"])

    def test_bundle_excludes_host_data_and_development_workspaces(self):
        ignored = (ROOT / ".mcpbignore").read_text(encoding="utf-8")
        for entry in ("state/", "workcells/", "tests/", ".git/", ".venv/"):
            self.assertIn(entry, ignored)

    def test_package_documentation_states_read_only_scope(self):
        docs = (ROOT / "MCPB_INSTALL.md").read_text(encoding="utf-8").lower()
        self.assertIn("read-only", docs)
        self.assertIn("existing linux", docs)
        self.assertIn("does not create, start, stop", docs)


if __name__ == "__main__":
    unittest.main()
