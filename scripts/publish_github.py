from __future__ import annotations

import json
import mimetypes
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


OWNER, REPO = "rong5525", "core-microgrid-agent"
ROOT = Path(__file__).resolve().parents[1]


def credential() -> str:
    proc = subprocess.run(["git", "credential", "fill"], input=f"protocol=https\nhost=github.com\nusername={OWNER}\n\n", text=True, capture_output=True, check=True)
    token = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line).get("password")
    if not token:
        raise RuntimeError("No GitHub credential.")
    return token


def request(token: str, method: str, url: str, payload=None, raw: bytes | None = None, content_type="application/json"):
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CORE-Microgrid-Agent-Publisher", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            body = response.read()
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read()
        parsed = json.loads(body) if body else {}
        return exc.code, parsed


def main() -> None:
    token = credential()
    base = f"https://api.github.com/repos/{OWNER}/{REPO}"
    pages_status, pages = request(token, "POST", base + "/pages", {"source": {"branch": "main", "path": "/docs"}})
    if pages_status in (409, 422):
        pages_status, pages = request(token, "PUT", base + "/pages", {"source": {"branch": "main", "path": "/docs"}, "cname": "core.yuhong.li"})
    release_payload = {"tag_name": "v2.0.0", "target_commitish": "main", "name": "CORE Community Microgrid Scientific Agent v2.0.0", "body": "Windows one-dir release with measured-public-data H1–H7 behavior evidence, an actual MATLAB R2026a/Simulink six-pattern and coordinated-policy run, deterministic 15-minute community physics, an 8,000-case multi-output neural surrogate, local Qwen3-4B integration, and the final bilingual three-page Genesis proposal package. The proposal distinguishes measured data, synthetic assumptions, actual Simulink execution, and neural approximation. Public raw data, live databases, logs, uploads and credentials are excluded.", "draft": False, "prerelease": False}
    rel_status, release = request(token, "POST", base + "/releases", release_payload)
    if rel_status == 422:
        rel_status, release = request(token, "GET", base + "/releases/tags/v2.0.0")
        request(token, "PATCH", base + f"/releases/{release['id']}", release_payload)
    zip_path = ROOT / "release/COREMicrogridAgent-2.0.0-windows-x64.zip"
    assets = release.get("assets", [])
    asset = next((a for a in assets if a.get("name") == zip_path.name), None)
    if asset:
        delete_status, _ = request(token, "DELETE", base + f"/releases/assets/{asset['id']}")
        if delete_status not in (204,):
            raise RuntimeError(f"Failed to replace existing release asset: HTTP {delete_status}")
    upload_url = release["upload_url"].split("{", 1)[0] + "?" + urllib.parse.urlencode({"name": zip_path.name})
    upload_status, asset = request(token, "POST", upload_url, raw=zip_path.read_bytes(), content_type=mimetypes.guess_type(zip_path.name)[0] or "application/zip")
    print(json.dumps({"pages_status": pages_status, "pages_url": pages.get("html_url"), "release_status": rel_status, "release_url": release.get("html_url"), "asset_status": upload_status, "asset_url": asset.get("browser_download_url") if asset else None}, indent=2))


if __name__ == "__main__":
    main()
