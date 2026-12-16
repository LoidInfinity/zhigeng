"""Rebuild examples/*.zip from the editable template packages."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zhigeng.package import directory_to_files, files_from_zip, files_to_zip, read_manifest


def main() -> None:
    root = ROOT
    templates = root / "templates"
    output = root / "examples"
    output.mkdir(exist_ok=True)
    for directory in sorted(templates.iterdir()):
        if not directory.is_dir() or not (directory / "notify.json").exists():
            continue
        files = {
            name: content
            for name, content in directory_to_files(directory).items()
            if "__pycache__" not in name.split("/") and not name.endswith(".pyc")
        }
        manifest = read_manifest(files)
        target = output / f"{manifest['id']}.zip"
        target.write_bytes(files_to_zip(files))
        print(f"wrote {target.relative_to(root)} ({target.stat().st_size} bytes)")
    for archive in sorted(output.glob("*.zip")):
        files = files_from_zip(archive.read_bytes())
        manifest = read_manifest(files)
        print(f"verified {archive.name}: {manifest['id']} -> {manifest['entry']}")


if __name__ == "__main__":
    main()
