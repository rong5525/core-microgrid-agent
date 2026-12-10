from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request


OWNER = "rong5525"
REPO = "core-microgrid-agent"


def credential() -> str:
    query = f"protocol=https\nhost=github.com\nusername={OWNER}\n\n"
    proc = subprocess.run(["git", "credential", "fill"], input=query, text=True, capture_output=True, check=True)
    values = dict(line.split("=", 1) for line in proc.stdout.splitlines() if "=" in line)
    token = values.get("password")
    if not token:
        raise RuntimeError("Git Credential Manager did not return a GitHub credential.")
    return token


def api(method: str, path: str, token: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request("https://api.github.com" + path, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CORE-Microgrid-Agent-Builder"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read() or b"{}")
        if exc.code == 422 and method == "POST" and path == "/user/repos":
            return exc.code, body
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {body.get('message', 'unknown error')}") from None


def main() -> None:
    token = credential()
    status, result = api("POST", "/user/repos", token, {"name": REPO, "description": "Local-first microgrid simulation, load-pattern analysis, and neural-network surrogate agent", "private": False, "has_issues": True, "has_projects": False, "has_wiki": False, "auto_init": False})
    if status == 422:
        check_status, result = api("GET", f"/repos/{OWNER}/{REPO}", token)
        status = check_status
    print(json.dumps({"status": status, "full_name": result.get("full_name"), "html_url": result.get("html_url"), "private": result.get("private")}, indent=2))


if __name__ == "__main__":
    main()

