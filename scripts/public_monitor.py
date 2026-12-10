from __future__ import annotations

import re
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EGLE = Path(r"F:\Projects\egle\03. Local Battery Agent")
CORE_EXE = ROOT / "dist/COREMicrogridAgent/COREMicrogridAgent.exe"
LLAMA_EXE = EGLE / "runtime/llama/llama-server.exe"
LLAMA_MODEL = EGLE / "models/llm/Qwen3-4B-Q4_K_M.gguf"
CLOUDFLARED = EGLE / "mobile_deploy/cloudflared.exe"
LOG = ROOT / "runtime/public_monitor.log"
CREATE_NO_WINDOW = 0x08000000


def log(message: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def ensure_services() -> None:
    if not listening(8081):
        subprocess.Popen([str(LLAMA_EXE), "-m", str(LLAMA_MODEL), "--host", "127.0.0.1", "--port", "8081", "-c", "4096", "-ngl", "99"], cwd=LLAMA_EXE.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        log("started shared llama.cpp on 8081")
    if not listening(8775):
        subprocess.Popen([str(CORE_EXE)], cwd=CORE_EXE.parent, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        log("started CORE app on 8775")


def run_tunnel() -> None:
    proc = subprocess.Popen([str(CLOUDFLARED), "tunnel", "--url", "http://127.0.0.1:8775", "--no-autoupdate"], cwd=CLOUDFLARED.parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
    url_seen = None
    assert proc.stdout is not None
    for line in proc.stdout:
        match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
        if match and match.group(0) != url_seen:
            url_seen = match.group(0)
            log(f"quick tunnel {url_seen}")
            update = subprocess.run([sys.executable, str(ROOT / "scripts/update_tunnel_landing.py"), url_seen], cwd=ROOT, capture_output=True, text=True)
            log(f"landing update exit={update.returncode} output={update.stdout.strip()[-300:]}")
    log(f"cloudflared exited code={proc.wait()}")


def main() -> None:
    log("monitor started")
    while True:
        ensure_services()
        try:
            run_tunnel()
        except Exception as exc:
            log(f"monitor error {type(exc).__name__}: {exc}")
        time.sleep(8)


if __name__ == "__main__":
    main()
