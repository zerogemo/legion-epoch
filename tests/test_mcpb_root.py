import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPOSITORY = Path(__file__).resolve().parents[1]


class EpochRootSelectionTests(unittest.TestCase):
    def make_root(self, parent):
        root = Path(parent) / "epoch-data"
        state = root / "state"
        state.mkdir(parents=True)
        (state / "latest.json").write_text("{}", encoding="utf-8")
        (state / "epoch.sqlite3").write_bytes(b"")
        return root

    def run_import(self, value):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(REPOSITORY)
        if value is None:
            env.pop("LEGION_EPOCH_ROOT", None)
        else:
            env["LEGION_EPOCH_ROOT"] = str(value)
        return subprocess.run(
            [sys.executable, "-c",
             "import epoch_core; print(epoch_core.ROOT); print(epoch_core.DB); print(epoch_core.LATEST)"],
            cwd=REPOSITORY, env=env, text=True, capture_output=True, timeout=10
        )

    def test_explicit_root_selects_all_state_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.make_root(folder)
            result = self.run_import(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            self.assertEqual(lines, [
                str(root.resolve()),
                str((root / "state" / "epoch.sqlite3").resolve()),
                str((root / "state" / "latest.json").resolve())
            ])

    def test_missing_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "empty"
            root.mkdir()
            result = self.run_import(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("state/latest.json", result.stderr)

    def test_relative_path_fails_closed(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(REPOSITORY)
        env["LEGION_EPOCH_ROOT"] = "relative/path"
        result = subprocess.run(
            [sys.executable, "-c", "import epoch_core"],
            cwd=REPOSITORY, env=env, text=True, capture_output=True, timeout=10
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("absolute", result.stderr)

    def test_symlink_root_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            real = self.make_root(folder)
            link = Path(folder) / "linked-epoch"
            link.symlink_to(real, target_is_directory=True)
            result = self.run_import(link)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("non-symlink", result.stderr)


if __name__ == "__main__":
    unittest.main()
