"""Package the project for delivery, excluding secrets and local state.

    python scripts/package.py [output.zip]

Never includes .env (project secrets), databases, certificates or caches.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", "hail-data", "tls", ".venv", "build", "dist"}
EXCLUDE_NAMES = {".env"}
EXCLUDE_SUFFIXES = (".sqlite", ".duckdb", ".parquet", ".pyc", ".key")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else root.parent / "download" / "hail-enterprise-0.1.0.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or p.name in EXCLUDE_NAMES or p.name.startswith(".env.") \
                and p.name != ".env.example" or p.name.endswith(EXCLUDE_SUFFIXES):
            continue
        files.append(p)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(root.parent).as_posix())
    print(f"{out}: {len(files)} files")
    assert not any(p.name == ".env" for p in files), "secrets must never be packaged"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
