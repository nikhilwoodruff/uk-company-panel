"""Promote the audited snapshot without changing its Parquet data."""
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def digest(f):
    return hashlib.file_digest(f, "sha256").hexdigest()


def package(source, target):
    meta = json.loads((source / "manifest.json").read_text())
    assert meta["version"] == "1.0" and len(meta["figures_by_field"]) == 39
    files = meta["sha256"]
    files.pop("README.md", None)
    meta["version"] = "1.0"
    with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=2) as z:
        for name, expected in files.items():
            with (source / name).open("rb") as f:
                if digest(f) != expected:
                    raise ValueError(name)
            z.write(source / name, name)
        for name in ("README.md", "METHOD.md"):
            content = Path(name).read_bytes()
            files[name] = hashlib.sha256(content).hexdigest()
            z.writestr(name, content)
        z.writestr("manifest.json", json.dumps(meta, indent=2))
    with ZipFile(target) as z:
        for name, expected in files.items():
            with z.open(name) as f:
                if digest(f) != expected:
                    raise ValueError(name)
    with target.open("rb") as f:
        target.with_suffix(".zip.sha256").write_text(f"{digest(f)}  {target.name}\n")


if __name__ == "__main__":
    package(*map(Path, sys.argv[1:]))
