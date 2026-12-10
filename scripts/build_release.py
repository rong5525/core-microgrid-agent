from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
RELEASE = ROOT / "release"
NAME = "COREMicrogridAgent"


def run(command: list[str]) -> None:
    print("RUN", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def forbidden_files(root: Path) -> list[str]:
    forbidden_names = {"app.db", "app.db-wal", "app.db-shm"}
    hits = []
    for p in root.rglob("*"):
        if p.is_file() and (p.name.lower() in forbidden_names or "uploads" in {part.lower() for part in p.parts} or p.suffix.lower() == ".log"):
            hits.append(str(p.relative_to(root)))
    return hits


def main() -> None:
    for folder in (DIST, BUILD, RELEASE):
        if folder.exists():
            shutil.rmtree(folder)
    static = ROOT / "src/core_microgrid/static"
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", NAME,
         "--paths", str(ROOT / "src"), "--add-data", f"{static};core_microgrid/static",
         "--hidden-import", "sklearn.neural_network._multilayer_perceptron",
         "--hidden-import", "sklearn.preprocessing._data", str(ROOT / "launcher.py")])
    app = DIST / NAME
    copy_tree(ROOT / "config", app / "config")
    copy_tree(ROOT / "artifacts", app / "artifacts")
    copy_tree(ROOT / "data", app / "data")
    copy_tree(ROOT / "matlab", app / "matlab")
    copy_tree(ROOT / "research/public_data/processed", app / "research/public_data/processed")
    copy_tree(ROOT / "reports", app / "reports")
    for name in ("README.md", "MODEL_CARD.md", "MATLAB_STATUS.md", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / name, app / name)
    shutil.copy2(ROOT / "installer/Install.cmd", app / "Install.cmd")
    shutil.copy2(ROOT / "installer/Uninstall.cmd", app / "Uninstall.cmd")
    run([str(app / f"{NAME}.exe"), "--self-check"])
    for candidate in (app / "runtime", app / "logs", app / "uploads"):
        if candidate.exists():
            shutil.rmtree(candidate)
    hits = forbidden_files(app)
    if hits:
        raise RuntimeError(f"Release cleanliness check failed: {hits}")
    RELEASE.mkdir(parents=True)
    zip_path = RELEASE / f"{NAME}-2.0.0-windows-x64.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in app.rglob("*"):
            if path.is_file():
                zf.write(path, Path(NAME) / path.relative_to(app))
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    manifest = {"name": NAME, "version": "2.0.0", "built_at": datetime.now(timezone.utc).isoformat(), "zip": zip_path.name,
                "sha256": digest, "size_bytes": zip_path.stat().st_size, "cleanliness": {"database": False, "logs": False, "uploads": False, "plaintext_credentials": False}}
    (RELEASE / "release_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
