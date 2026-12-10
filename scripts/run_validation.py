from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "artifacts/validation_logs"


def run(name: str, args: list[str]) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    proc = subprocess.run(args, cwd=ROOT, env=env, text=True, capture_output=True)
    content = f"COMMAND: {' '.join(args)}\nEXIT_CODE: {proc.returncode}\n\nSTDOUT\n{proc.stdout}\nSTDERR\n{proc.stderr}"
    (LOGS / f"{name}.txt").write_text(content, encoding="utf-8")
    return {"name": name, "exit_code": proc.returncode, "log": f"artifacts/validation_logs/{name}.txt"}


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    checks = [
        run("unit_tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
        run("source_self_check", [sys.executable, "scripts/self_check.py"]),
        run("http_e2e", [sys.executable, "scripts/e2e_http_test.py"]),
    ]
    manifest = {"validated_at": datetime.now(timezone.utc).isoformat(), "checks": checks, "all_passed": all(x["exit_code"] == 0 for x in checks)}
    (LOGS / "validation_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    raise SystemExit(0 if manifest["all_passed"] else 1)


if __name__ == "__main__":
    main()
