"""Serve the recorded MOSAIC report with an isolated, loopback reviewer login."""
from __future__ import annotations

import argparse
import json
import os
import secrets
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

from core_microgrid.db import Database
from core_microgrid.server import CoreHandler, MOSAIC_FILES

ROOT = Path(__file__).resolve().parents[1]
AUTH = ROOT / "runtime/mosaic_pilot"
LOGIN_ASSETS = {"/": ("reviewer.html", "text/html"), "/reviewer.css": ("pilot.css", "text/css"),
                "/reviewer.js": ("reviewer.js", "text/javascript")}


class ReviewerHandler(CoreHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path in LOGIN_ASSETS:
            filename, mime = LOGIN_ASSETS[path]
            body = (ROOT / "docs/mosaic" / filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._security_headers()
            self.end_headers()
            self.wfile.write(body)
        elif path in MOSAIC_FILES:
            if self._require_user():
                self._serve_mosaic(path)
        elif path == "/health":
            self._json(200, {"ok": True, "experiment": "MOSAIC-PILOT-01"})
        else:
            self._error(404, "Not found.")

    def do_POST(self):
        if urlparse(self.path).path in ("/api/login", "/api/logout"):
            super().do_POST()
        else:
            self._error(404, "Not found.")

    def do_DELETE(self):
        self._error(404, "Not found.")


def reviewer_state():
    AUTH.mkdir(parents=True, exist_ok=True)
    private_path = AUTH / "reviewer-access.json"
    db = Database(AUTH / "reviewer.db")
    if db.needs_setup():
        if private_path.exists():
            credentials = json.loads(private_path.read_text(encoding="utf-8"))
        else:
            credentials = {"username": "mosaic-reviewer", "password": secrets.token_urlsafe(32)}
            descriptor = os.open(private_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(credentials, stream, indent=2)
        db.bootstrap_admin(credentials["username"], credentials["password"])
    return SimpleNamespace(db=db, root=ROOT, config={})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8792)
    args = parser.parse_args()
    if not (ROOT / "docs/mosaic/report.json").is_file():
        parser.error("Generate the verified experiment report first.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), ReviewerHandler) as server:
        server.state = reviewer_state()
        print(f"MOSAIC_REVIEWER_READY {args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
