from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path, PurePosixPath


def main() -> None:
    archive = Path(sys.argv[1])
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
    forbidden = [
        name for name in names
        if name.lower().endswith((".db", ".db-wal", ".db-shm", ".log"))
        or "/uploads/" in name.lower()
        or "/raw/" in name.lower()
    ]
    suspicious_names = [
        name for name in names
        if any(marker in PurePosixPath(name).name.lower() for marker in ("credential", "secret", ".env"))
    ]
    result = {
        "archive": archive.name,
        "entries": len(names),
        "size_bytes": archive.stat().st_size,
        "forbidden": forbidden,
        "credential_named_files": suspicious_names,
        "clean": not forbidden and not suspicious_names,
    }
    if len(sys.argv) > 2:
        output = Path(sys.argv[2])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["clean"] else 1)


if __name__ == "__main__":
    main()
