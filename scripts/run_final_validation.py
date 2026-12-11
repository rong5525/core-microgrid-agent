from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "Genesis_CORE_Final" / "evidence"


def run(label: str, command: list[str]) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["LOKY_MAX_CPU_COUNT"] = "8"
    completed = subprocess.run(command, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return {"label": label, "command": command, "returncode": completed.returncode, "output": completed.stdout}


def main() -> None:
    checks = [
        run("unit_tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]),
        run("source_self_check", [sys.executable, "scripts/self_check.py"]),
        run("http_end_to_end", [sys.executable, "scripts/e2e_http_test.py"]),
        run("release_audit", [sys.executable, "scripts/audit_release.py", "release/COREMicrogridAgent-2.0.0-windows-x64.zip"]),
    ]
    passed = all(item["returncode"] == 0 for item in checks)
    payload = {"validated_utc": datetime.now(timezone.utc).isoformat(), "passed": passed, "checks": checks}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "final_validation.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"FINAL_VALIDATION passed={passed}"]
    for item in checks:
        lines += ["", f"===== {item['label']} rc={item['returncode']} =====", item["output"].rstrip()]
    (OUT / "final_validation.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "checks": [{"label": x["label"], "returncode": x["returncode"]} for x in checks]}, indent=2))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
