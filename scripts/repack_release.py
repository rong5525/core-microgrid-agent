from __future__ import annotations

import hashlib
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NAME = "COREMicrogridAgent"
APP = ROOT / "dist" / NAME
RELEASE = ROOT / "release"
ARCHIVE = RELEASE / f"{NAME}-2.0.0-windows-x64.zip"


def allowed(path: Path) -> bool:
    relative = path.relative_to(APP)
    lowered = {part.lower() for part in relative.parts}
    return (
        not lowered.intersection({"runtime", "logs", "uploads", "raw"})
        and path.suffix.lower() not in {".db", ".log"}
        and path.name.lower() not in {"app.db-wal", "app.db-shm"}
    )


def main() -> None:
    temporary = ARCHIVE.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in APP.rglob("*"):
            if path.is_file() and allowed(path):
                bundle.write(path, Path(NAME) / path.relative_to(APP))
    os.replace(temporary, ARCHIVE)
    manifest_path = RELEASE / "release_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.update(
        built_at=datetime.now(timezone.utc).isoformat(),
        sha256=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
        size_bytes=ARCHIVE.stat().st_size,
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
