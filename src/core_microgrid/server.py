from __future__ import annotations

import cgi
import json
import mimetypes
import shutil
import traceback
import uuid
from dataclasses import asdict, dataclass
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .agent import MicrogridAgent, ModelRegistry, community_from_payload, scenario_from_payload
from .community import simulate_community
from .community_ml import predict_community
from .db import Database
from .llm import LocalLLM
from .ml import generate_and_train, predict
from .patterns import analyze_patterns, read_timeseries
from .simulation import simulate_day


MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MOSAIC_FILES = {
    "/mosaic/": ("index.html", "text/html"),
    "/mosaic/pilot.css": ("pilot.css", "text/css"),
    "/mosaic/pilot.js": ("pilot.js", "text/javascript"),
    "/mosaic/report.json": ("report.json", "application/json"),
    "/mosaic/simulink_labels.csv": ("simulink_labels.csv", "text/csv"),
}


@dataclass
class AppState:
    root: Path
    config: dict[str, Any]
    db: Database
    llm: LocalLLM
    registry: ModelRegistry
    agent: MicrogridAgent


class CoreServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], state: AppState):
        self.state = state
        super().__init__(address, CoreHandler)


class CoreHandler(BaseHTTPRequestHandler):
    server: CoreServer

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"{self.client_address[0]} - {fmt % args}")

    def _security_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'")

    def _json(self, status: int, payload: Any, cookies: list[str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        for cookie in cookies or []:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 2 * 1024 * 1024:
            raise ValueError("Request too large.")
        return json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

    def _token(self) -> str | None:
        cookie = SimpleCookie(self.headers.get("Cookie"))
        return cookie["core_session"].value if "core_session" in cookie else None

    def _user(self) -> int | None:
        return self.server.state.db.user_from_session(self._token())

    def _require_user(self) -> int | None:
        user = self._user()
        if not user:
            self._error(HTTPStatus.UNAUTHORIZED, "Authentication required.")
        return user

    def _serve_static(self, path: str) -> None:
        root = Path(__file__).resolve().parent / "static"
        relative = "index.html" if path == "/" else path.lstrip("/")
        target = (root / relative).resolve()
        if not target.is_file() or (root.resolve() != target and root.resolve() not in target.parents):
            self._error(404, "Not found.")
            return
        body = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("javascript") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _serve_figure(self, name: str) -> None:
        root = (self.server.state.root / "reports/figures").resolve()
        target = (root / Path(name).name).resolve()
        if target.parent != root or target.suffix.lower() != ".png" or not target.is_file():
            self._error(404, "Figure not found."); return
        body = target.read_bytes(); self.send_response(200); self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(body)

    def _serve_mosaic(self, path: str) -> None:
        name, content_type = MOSAIC_FILES[path]
        target = self.server.state.root / "docs" / "mosaic" / name
        if not target.is_file():
            self._error(404, "Install the MOSAIC pilot report in docs/mosaic.")
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        try:
            path = urlparse(self.path).path
            if path in ("/", "/app.css", "/community.css", "/app.js"):
                self._serve_static(path)
                return
            if path.startswith("/proposal/figures/"):
                self._serve_figure(path.rsplit("/", 1)[-1]); return
            if path == "/health":
                self._json(200, {"ok": True, "service": "CORE Microgrid Local Agent"})
                return
            if path == "/api/status":
                self._json(200, {"ok": True, "setup_required": self.server.state.db.needs_setup(), "authenticated": bool(self._user()), "llm": self.server.state.llm.status(), "models": self.server.state.registry.status()})
                return
            user = self._require_user()
            if not user:
                return
            if path in MOSAIC_FILES:
                self._serve_mosaic(path)
            elif path == "/api/sessions":
                self._json(200, {"ok": True, "sessions": self.server.state.db.chats(user)})
            elif path.startswith("/api/sessions/"):
                chat_id = path.rsplit("/", 1)[-1]
                self._json(200, {"ok": True, "messages": self.server.state.db.history(user, chat_id)})
            elif path == "/api/patterns":
                self._json(200, {"ok": True, "profile": self.server.state.registry.profile})
            elif path == "/api/research/patterns":
                self._json(200, {"ok": True, "result_source": "PUBLIC_MEASURED_DATA_PLUS_NEURAL_AUTOENCODER",
                                 "archetypes": self.server.state.registry.archetype_summary})
            elif path == "/api/research/figures":
                manifests = []
                for name in ("figure_manifest_patterns.json", "figure_manifest_microgrid.json"):
                    p = self.server.state.root / "reports" / name
                    if p.exists(): manifests.extend(json.loads(p.read_text(encoding="utf-8")))
                self._json(200, {"ok": True, "figures": manifests})
            else:
                self._error(404, "Not found.")
        except Exception as exc:
            self._error(500, f"{type(exc).__name__}: {exc}")

    def do_DELETE(self) -> None:
        user = self._require_user()
        if not user:
            return
        path = urlparse(self.path).path
        if path.startswith("/api/sessions/"):
            ok = self.server.state.db.delete_chat(user, path.rsplit("/", 1)[-1])
            self._json(200 if ok else 404, {"ok": ok})
        else:
            self._error(404, "Not found.")

    def do_POST(self) -> None:
        try:
            path = urlparse(self.path).path
            if path == "/api/login":
                body = self._json_body()
                token = self.server.state.db.login(str(body.get("username", "")), str(body.get("password", "")))
                if not token:
                    self._error(401, "Invalid username or password.")
                    return
                secure = self.headers.get("X-Forwarded-Proto", "").lower() == "https" or bool(self.server.state.config.get("secure_cookie", False))
                cookie = f"core_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=86400" + ("; Secure" if secure else "")
                self._json(200, {"ok": True}, [cookie])
                return
            if path == "/api/logout":
                self.server.state.db.logout(self._token())
                self._json(200, {"ok": True}, ["core_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"])
                return
            user = self._require_user()
            if not user:
                return
            if path == "/api/sessions":
                chat_id = self.server.state.db.create_chat(user)
                self._json(201, {"ok": True, "id": chat_id})
            elif path == "/api/chat":
                body = self._json_body()
                chat_id, prompt = str(body.get("session_id", "")), str(body.get("message", "")).strip()
                if not prompt or len(prompt) > 8000:
                    raise ValueError("Message must contain 1–8000 characters.")
                history = self.server.state.db.history(user, chat_id)
                answer, tool = self.server.state.agent.respond(prompt, history)
                self.server.state.db.add_message(user, chat_id, "user", prompt)
                self.server.state.db.add_message(user, chat_id, "assistant", answer)
                self._json(200, {"ok": True, "answer": answer, "tool_result": tool})
            elif path == "/api/simulate":
                s = scenario_from_payload(self._json_body())
                result = simulate_day(s)
                self._json(200, {"ok": True, "result_source": "PHYSICS_SIMULATION", "scenario": result["scenario"], "summary": result["summary"], "timeseries": result["timeseries"].round(6).to_dict(orient="records")})
            elif path == "/api/surrogate":
                if not self.server.state.registry.bundle:
                    self._error(503, "Surrogate unavailable.")
                    return
                s = scenario_from_payload(self._json_body())
                self._json(200, {"ok": True, "result_source": "NEURAL_NETWORK_APPROXIMATION", "scenario": asdict(s), "prediction": predict(self.server.state.registry.bundle, s)})
            elif path == "/api/community/simulate":
                s = community_from_payload(self._json_body())
                result = simulate_community(s, self.server.state.registry.archetypes)
                self._json(200, {"ok": True, "result_source": "PHYSICS_SIMULATION", "scenario": result["scenario"],
                                 "summary": result["summary"], "timeseries": result["timeseries"].round(6).to_dict(orient="records")})
            elif path == "/api/community/surrogate":
                if not self.server.state.registry.community_bundle:
                    self._error(503, "Community surrogate unavailable."); return
                s = community_from_payload(self._json_body())
                self._json(200, {"ok": True, "result_source": "NEURAL_NETWORK_APPROXIMATION", "scenario": asdict(s),
                                 "prediction": predict_community(self.server.state.registry.community_bundle, s)})
            elif path == "/api/upload":
                self._handle_upload(user)
            else:
                self._error(404, "Not found.")
        except (ValueError, PermissionError, json.JSONDecodeError) as exc:
            self._error(400, str(exc))
        except Exception as exc:
            traceback.print_exc()
            self._error(500, f"{type(exc).__name__}: {exc}")

    def _handle_upload(self, user: int) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > MAX_UPLOAD_BYTES:
            raise ValueError("Upload must be between 1 byte and 50 MB.")
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            raise ValueError("multipart/form-data is required.")
        form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": content_type, "CONTENT_LENGTH": str(length)})
        item = form["file"] if "file" in form else None
        if item is None or not getattr(item, "filename", ""):
            raise ValueError("A file field is required.")
        filename = Path(item.filename).name
        ext = Path(filename).suffix.lower()
        if ext not in (".csv", ".xlsx", ".xls"):
            raise ValueError("Only CSV/XLSX/XLS files are supported.")
        upload_id = uuid.uuid4().hex
        upload_dir = self.server.state.root / "runtime/uploads" / upload_id
        upload_dir.mkdir(parents=True, exist_ok=False)
        stored = upload_dir / ("uploaded" + ext)
        with stored.open("wb") as stream:
            shutil.copyfileobj(item.file, stream)
        frame = read_timeseries(str(stored))
        profile = analyze_patterns(frame)
        profile["upload_id"] = upload_id
        profile["original_filename"] = filename
        profile_path = upload_dir / "pattern_profile.json"
        profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        model_dir = self.server.state.root / "runtime/models/versions" / upload_id
        metadata = generate_and_train(model_dir, count=int(self.server.state.config.get("upload_retrain_cases", 1800)), seed=int(upload_id[:8], 16), load_shape=profile["normalized_hourly_shape"], source="uploaded_load_shape_plus_synthetic_scenarios")
        active = self.server.state.root / "runtime/models/surrogate.joblib"
        active.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(model_dir / "surrogate.joblib", active)
        shutil.copy2(profile_path, self.server.state.root / "runtime/profile.json")
        self.server.state.db.add_upload(upload_id, user, filename, str(stored), str(profile_path), str(model_dir / "surrogate.joblib"))
        self.server.state.registry.reload()
        self._json(200, {"ok": True, "upload_id": upload_id, "profile": profile, "retraining": metadata})


def build_state(root: Path, config: dict[str, Any]) -> AppState:
    db = Database(root / "runtime/app.db")
    llm = LocalLLM(config)
    registry = ModelRegistry(root)
    return AppState(root, config, db, llm, registry, MicrogridAgent(registry, llm))


def serve(root: Path, config: dict[str, Any]) -> None:
    state = build_state(root, config)
    host, port = str(config.get("host", "127.0.0.1")), int(config.get("port", 8765))
    if host not in ("127.0.0.1", "localhost", "::1") and state.db.needs_setup():
        raise RuntimeError("Refusing non-loopback binding until an administrator is created with --create-admin.")
    print(f"CORE Microgrid Local Agent listening on http://{host}:{port}")
    CoreServer((host, port), state).serve_forever()

