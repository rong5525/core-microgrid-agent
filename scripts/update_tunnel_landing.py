from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if len(sys.argv) != 2 or not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", sys.argv[1]):
        raise SystemExit("Usage: update_tunnel_landing.py https://name.trycloudflare.com")
    url = sys.argv[1]
    (ROOT / "docs/tunnel.js").write_text(f'window.CORE_TUNNEL_URL = "{url}";\n', encoding="utf-8")
    subprocess.run(["git", "add", "docs/tunnel.js"], cwd=ROOT, check=True)
    changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode != 0
    if changed:
        subprocess.run(["git", "commit", "-m", f"Update live Quick Tunnel endpoint"], cwd=ROOT, check=True)
        subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)
    print(url)


if __name__ == "__main__":
    main()
