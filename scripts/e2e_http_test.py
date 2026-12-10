from __future__ import annotations

import http.client
import json
import shutil
import secrets
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core_microgrid.db import Database
from core_microgrid.server import CoreServer, build_state


def request(conn: http.client.HTTPConnection, method: str, path: str, payload=None, cookie: str | None = None, content_type="application/json"):
    body = json.dumps(payload).encode() if content_type == "application/json" and payload is not None else payload
    headers = {"Content-Type": content_type}
    if cookie:
        headers["Cookie"] = cookie
    conn.request(method, path, body=body, headers=headers)
    res = conn.getresponse()
    raw = res.read()
    data = json.loads(raw) if raw else {}
    if res.status >= 400:
        raise RuntimeError(f"{method} {path}: HTTP {res.status} {data}")
    return res, data


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        (root / "artifacts").mkdir()
        (root / "runtime/uploads").mkdir(parents=True)
        (root / "runtime/models").mkdir(parents=True)
        shutil.copy2(ROOT / "artifacts/surrogate.joblib", root / "artifacts/surrogate.joblib")
        shutil.copy2(ROOT / "artifacts/demo_pattern_profile.json", root / "artifacts/demo_pattern_profile.json")
        db = Database(root / "runtime/app.db")
        test_password = "E2E!" + secrets.token_urlsafe(22)
        db.bootstrap_admin("coreadmin", test_password)
        config = {"llm_host": "127.0.0.1", "llm_port": 65531, "upload_retrain_cases": 300}
        server = CoreServer(("127.0.0.1", 0), build_state(root, config))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=120)
        checks = {}
        try:
            _, checks["status_public"] = request(conn, "GET", "/api/status")
            res, checks["login"] = request(conn, "POST", "/api/login", {"username": "coreadmin", "password": test_password})
            cookie = res.getheader("Set-Cookie").split(";", 1)[0]
            _, created = request(conn, "POST", "/api/sessions", {}, cookie)
            chat_id = created["id"]
            _, checks["pattern_query"] = request(conn, "POST", "/api/chat", {"session_id": chat_id, "message": "请分析当前 load pattern、基荷和峰值时段"}, cookie)
            scenario = {"daily_load_kwh": 900, "pv_capacity_kw": 240, "battery_capacity_kwh": 400, "grid_limit_kw": 180}
            _, checks["physics_simulation"] = request(conn, "POST", "/api/simulate", scenario, cookie)
            _, checks["surrogate_prediction"] = request(conn, "POST", "/api/surrogate", scenario, cookie)
            demo = (ROOT / "data/templates/USER_LOAD_SYNTHETIC_DEMO.csv").read_bytes()
            boundary = "----COREAgentE2E2026"
            multipart = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"demo.csv\"\r\nContent-Type: text/csv\r\n\r\n".encode() + demo + f"\r\n--{boundary}--\r\n".encode())
            _, uploaded = request(conn, "POST", "/api/upload", multipart, cookie, f"multipart/form-data; boundary={boundary}")
            checks["upload_retrain"] = {"ok": uploaded["ok"], "upload_id": uploaded["upload_id"], "training_rows": uploaded["retraining"]["training_rows"]}
            assert checks["physics_simulation"]["result_source"] == "PHYSICS_SIMULATION"
            assert checks["surrogate_prediction"]["result_source"] == "NEURAL_NETWORK_APPROXIMATION"
            assert checks["pattern_query"]["tool_result"]["tool"] == "load_pattern"
            summary = {
                "status_public": checks["status_public"]["ok"], "login": checks["login"]["ok"],
                "pattern_tool": checks["pattern_query"]["tool_result"]["tool"],
                "physics_source": checks["physics_simulation"]["result_source"],
                "physics_summary": checks["physics_simulation"]["summary"],
                "surrogate_source": checks["surrogate_prediction"]["result_source"],
                "surrogate_prediction": checks["surrogate_prediction"]["prediction"],
                "upload_retrain": checks["upload_retrain"],
            }
            print(json.dumps(summary, ensure_ascii=True, indent=2))
            print("HTTP_E2E_OK")
        finally:
            conn.close()
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()

