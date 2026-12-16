import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from zhigeng.package import (
    PackageError,
    files_from_mapping,
    files_from_zip,
    files_to_directory,
    files_to_zip,
    normalize_package_path,
    read_manifest,
    validate_manifest,
)


def manifest_payload(**overrides):
    payload = {
        "id": "demo-watch",
        "name": "演示监控",
        "version": "1.0.0",
        "description": "test",
        "runtime": "python",
        "entry": "check.py",
        "schedule": "*/15 * * * *",
        "timeoutSec": 20,
        "config": {"key": "value"},
        "secrets": ["MY_TOKEN"],
    }
    payload.update(overrides)
    return payload


def zip_bytes(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class PackageTests(unittest.TestCase):
    def test_valid_manifest_and_zip(self):
        manifest = validate_manifest(manifest_payload())
        self.assertEqual(manifest["schedule"], "*/15 * * * *")
        data = zip_bytes(
            {
                "notify.json": json.dumps(manifest_payload(), ensure_ascii=False).encode(),
                "check.py": b"print('{}')\n",
                "lib/helper.py": b"X = 1\n",
            }
        )
        files = files_from_zip(data)
        loaded = read_manifest(files)
        self.assertEqual(loaded["entry"], "check.py")
        self.assertIn("lib/helper.py", files)

    def test_path_traversal_rejected(self):
        data = zip_bytes({"../evil.txt": b"nope", "notify.json": b"{}", "check.py": b""})
        with self.assertRaises(PackageError):
            files_from_zip(data)
        with self.assertRaises(PackageError):
            normalize_package_path("/etc/passwd")
        with self.assertRaises(PackageError):
            normalize_package_path("C:\\Windows\\system.ini")

    def test_manifest_rules(self):
        bad_cases = [
            {"id": "BadID"},
            {"runtime": "ruby"},
            {"entry": "check.txt"},
            {"schedule": "not a cron"},
            {"timeoutSec": 0},
            {"config": []},
            {"secrets": "TOKEN"},
        ]
        for overrides in bad_cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(PackageError):
                    validate_manifest(manifest_payload(**overrides))
        missing_entry = files_from_mapping(
            {"notify.json": json.dumps(manifest_payload()), "other.py": "print(1)"}
        )
        with self.assertRaises(PackageError):
            read_manifest(missing_entry)

    def test_mapping_accepts_manifest_object(self):
        files = files_from_mapping(
            {"notify.json": manifest_payload(), "check.py": "print('{}')"}
        )
        self.assertEqual(read_manifest(files)["id"], "demo-watch")

    def test_zip_roundtrip_and_directory(self):
        files = files_from_mapping(
            {"notify.json": manifest_payload(), "check.py": "print('{}')", "data/x.txt": "héllo"}
        )
        archive = files_to_zip(files)
        extracted = files_from_zip(archive)
        self.assertEqual(set(extracted), set(files))
        with tempfile.TemporaryDirectory() as directory:
            files_to_directory(files, Path(directory))
            self.assertEqual((Path(directory) / "data" / "x.txt").read_text(encoding="utf-8"), "héllo")


if __name__ == "__main__":
    unittest.main()
