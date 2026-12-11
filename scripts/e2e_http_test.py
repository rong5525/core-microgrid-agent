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
        (root / "artifacts/community_v2").mkdir()
        (root / "research/public_data/processed").mkdir(parents=True)
        (root / "reports/figures").mkdir(parents=True)
        (root / "runtime/uploads").mkdir(parents=True)
        (root / "runtime/models").mkdir(parents=True)
        (root / "matlab/results_learned_patterns").mkdir(parents=True)
        shutil.copy2(ROOT / "artifacts/surrogate.joblib", root / "artifacts/surrogate.joblib")
        shutil.copy2(ROOT / "artifacts/demo_pattern_profile.json", root / "artifacts/demo_pattern_profile.json")
        shutil.copy2(ROOT / "artifacts/community_v2/community_surrogate.joblib", root / "artifacts/community_v2/community_surrogate.joblib")
        for name in ("community_policy_comparison.csv", "SIMULINK_EXECUTION_PROVENANCE.txt"):
            shutil.copy2(ROOT / "matlab/results_learned_patterns" / name, root / "matlab/results_learned_patterns" / name)
        for name in ("household_features.csv", "load_archetypes_bilingual.csv", "pattern_model_metrics.json"):
            shutil.copy2(ROOT / "research/public_data/processed" / name, root / "research/public_data/processed" / name)
        shutil.copy2(ROOT / "reports/figures/Fig04_learned_archetypes.png", root / "reports/figures/Fig04_learned_archetypes.png")
        for name in ("figure_manifest_patterns.json", "figure_manifest_microgrid.json"):
            shutil.copy2(ROOT / "reports" / name, root / "reports" / name)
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
            _, checks["public_pattern_query"] = request(conn, "POST", "/api/chat", {"session_id": chat_id, "message": "请用公开数据总结四类社区用户画像和用电原型"}, cookie)
            _, checks["community_physics_query"] = request(conn, "POST", "/api/chat", {"session_id": chat_id, "message": "运行社区物理仿真：12户，90 kW PV，180 kWh 电池，25 kW 燃料电池，45 kW 柴油机，17点停电5小时"}, cookie)
            _, checks["community_surrogate_query"] = request(conn, "POST", "/api/chat", {"session_id": chat_id, "message": "用社区 surrogate 预测同一工况：12户，90 kW PV，180 kWh 电池，25 kW 燃料电池，45 kW 柴油机，17点停电5小时"}, cookie)
            _, checks["simulink_policy_query"] = request(conn, "POST", "/api/chat", {"session_id": chat_id, "message": "请总结 Simulink 协调策略的峰值和成本初步结果"}, cookie)
            scenario = {"daily_load_kwh": 900, "pv_capacity_kw": 240, "battery_capacity_kwh": 400, "grid_limit_kw": 180}
            _, checks["physics_simulation"] = request(conn, "POST", "/api/simulate", scenario, cookie)
            _, checks["surrogate_prediction"] = request(conn, "POST", "/api/surrogate", scenario, cookie)
            _, checks["public_patterns"] = request(conn, "GET", "/api/research/patterns", None, cookie)
            _, checks["proposal_figures"] = request(conn, "GET", "/api/research/figures", None, cookie)
            community = {
                "houses": 12, "mean_house_daily_kwh": 24, "pv_capacity_kw": 90,
                "battery_capacity_kwh": 180, "fuel_cell_capacity_kw": 25,
                "diesel_capacity_kw": 45, "outage_start_hour": 17,
                "outage_duration_h": 5, "control_mode": "resilience",
            }
            _, checks["community_physics"] = request(conn, "POST", "/api/community/simulate", community, cookie)
            _, checks["community_surrogate"] = request(conn, "POST", "/api/community/surrogate", community, cookie)
            demo = (ROOT / "data/templates/USER_LOAD_SYNTHETIC_DEMO.csv").read_bytes()
            boundary = "----COREAgentE2E2026"
            multipart = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"demo.csv\"\r\nContent-Type: text/csv\r\n\r\n".encode() + demo + f"\r\n--{boundary}--\r\n".encode())
            _, uploaded = request(conn, "POST", "/api/upload", multipart, cookie, f"multipart/form-data; boundary={boundary}")
            checks["upload_retrain"] = {"ok": uploaded["ok"], "upload_id": uploaded["upload_id"], "training_rows": uploaded["retraining"]["training_rows"]}
            assert checks["physics_simulation"]["result_source"] == "PHYSICS_SIMULATION"
            assert checks["surrogate_prediction"]["result_source"] == "NEURAL_NETWORK_APPROXIMATION"
            assert checks["pattern_query"]["tool_result"]["tool"] == "load_pattern"
            assert checks["public_pattern_query"]["tool_result"]["tool"] == "public_pattern_atlas"
            assert checks["community_physics_query"]["tool_result"]["tool"] == "community_simulation"
            assert checks["community_surrogate_query"]["tool_result"]["tool"] == "community_surrogate"
            assert checks["simulink_policy_query"]["tool_result"]["tool"] == "simulink_policy_evidence"
            assert checks["simulink_policy_query"]["tool_result"]["result_source"] == "ACTUAL_SIMULINK_EXECUTION_R2026A"
            assert checks["community_physics"]["result_source"] == "PHYSICS_SIMULATION"
            assert checks["community_surrogate"]["result_source"] == "NEURAL_NETWORK_APPROXIMATION"
            assert len(checks["public_patterns"]["archetypes"]) == 4
            assert len(checks["proposal_figures"]["figures"]) >= 23
            summary = {
                "status_public": checks["status_public"]["ok"], "login": checks["login"]["ok"],
                "pattern_tool": checks["pattern_query"]["tool_result"]["tool"],
                "public_pattern_tool": checks["public_pattern_query"]["tool_result"]["tool"],
                "community_physics_chat_tool": checks["community_physics_query"]["tool_result"]["tool"],
                "community_surrogate_chat_tool": checks["community_surrogate_query"]["tool_result"]["tool"],
                "simulink_policy_tool": checks["simulink_policy_query"]["tool_result"]["tool"],
                "simulink_policy_answer": checks["simulink_policy_query"]["answer"],
                "physics_source": checks["physics_simulation"]["result_source"],
                "physics_summary": checks["physics_simulation"]["summary"],
                "surrogate_source": checks["surrogate_prediction"]["result_source"],
                "surrogate_prediction": checks["surrogate_prediction"]["prediction"],
                "public_archetypes": len(checks["public_patterns"]["archetypes"]),
                "proposal_figures": len(checks["proposal_figures"]["figures"]),
                "community_physics_source": checks["community_physics"]["result_source"],
                "community_physics_summary": checks["community_physics"]["summary"],
                "community_surrogate_source": checks["community_surrogate"]["result_source"],
                "community_surrogate_prediction": checks["community_surrogate"]["prediction"],
                "upload_retrain": checks["upload_retrain"],
            }
            evidence_path = ROOT / "deliverables/Genesis_CORE_Final/evidence/http_e2e_summary.json"
            evidence_path.parent.mkdir(parents=True, exist_ok=True)
            evidence_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps(summary, ensure_ascii=True, indent=2))
            print("HTTP_E2E_OK")
        finally:
            conn.close()
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()

