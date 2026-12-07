"""Create a reviewable source archive, excluding runtime data and local credentials."""

import hashlib
import json
import os
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
version = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))[
    "version"
]
if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", version):
    raise ValueError("Invalid source package version")
target = root.parent / f"Sentinel-RBAC-源码-v{version}.zip"
excluded = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "artifacts",
    "logs",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".npm-cache",
    "coverage",
    "htmlcov",
    "test-results",
}


def excluded_file(path):
    name = path.name.lower()
    return (
        (name.startswith(".env") and name != ".env.example")
        or name == ".coverage"
        or name.endswith(
            (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".pyc", ".tsbuildinfo")
        )
    )


files = []
for directory, folders, names in os.walk(root, followlinks=False):
    base = Path(directory)
    folders[:] = sorted(
        name
        for name in folders
        if name not in excluded
        and not (base / name).is_symlink()
        and (base / name).resolve().is_relative_to(root)
    )
    for name in names:
        path = base / name
        if (
            path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or excluded_file(path)
        ):
            continue
        files.append(path)
with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=9) as archive:
    for path in sorted(files):
        archive.write(path, "sentinel-rbac/" + path.relative_to(root).as_posix())
with ZipFile(target) as archive:
    assert archive.testzip() is None
    assert not any(
        excluded_file(Path(name)) or any(part in excluded for part in Path(name).parts)
        for name in archive.namelist()
    )
manifest = {
    "version": version,
    "archive": str(target),
    "files": len(files),
    "bytes": target.stat().st_size,
    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
}
(root / "artifacts").mkdir(exist_ok=True)
(root / "artifacts" / "source-package.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(manifest, ensure_ascii=True))
