import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from zhigeng import runtime_paths


class RuntimePathTests(unittest.TestCase):
    def test_source_mode(self):
        self.assertFalse(runtime_paths.is_frozen())
        self.assertEqual(runtime_paths.resource_root(), Path(__file__).resolve().parent.parent)
        self.assertEqual(runtime_paths.python_for_scripts(), sys.executable)

    def test_frozen_mode_prefers_bundled_interpreter(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if os.name == "nt":
                bundled = root / "python" / "python.exe"
            else:
                bundled = root / "python" / "bin" / "python3"
            bundled.parent.mkdir(parents=True)
            bundled.write_text("fake interpreter", encoding="utf-8")
            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "_MEIPASS", directory, create=True),
                mock.patch.dict(os.environ, {}, clear=True),
            ):
                self.assertTrue(runtime_paths.is_frozen())
                self.assertEqual(runtime_paths.resource_root(), root.resolve())
                self.assertEqual(runtime_paths.python_for_scripts(), str(bundled.resolve()))
                self.assertNotEqual(runtime_paths.python_for_scripts(), sys.executable)

    def test_frozen_mode_never_returns_the_app_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "_MEIPASS", directory, create=True),
                mock.patch.dict(os.environ, {}, clear=True),
                mock.patch.object(runtime_paths, "bundled_python", return_value=None),
                mock.patch.object(runtime_paths.shutil, "which", return_value=None),
            ):
                self.assertIsNone(runtime_paths.python_for_scripts())
                self.assertNotEqual(runtime_paths.python_for_scripts(), sys.executable)


if __name__ == "__main__":
    unittest.main()
