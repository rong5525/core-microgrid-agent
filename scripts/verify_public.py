from __future__ import annotations

import http.client
import json
import os
import sys
import getpass
from pathlib import Path
from urllib.parse import urlparse


def call(conn, method: str, path: str, payload=None, cookie: str | None = None):
    body = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    conn.request(method, path, body=body, headers=headers)
    response = conn.getresponse()
    raw = response.read()
    data = json.loads(raw) if raw else {}
    if response.status >= 400:
        raise RuntimeError(f"{method} {path} -> {response.status}: {data}")
    return response, data


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: verify_public.py https://host")
    password = os.environ.get("CORE_VERIFY_PASSWORD") or (sys.argv[2] if len(sys.argv) > 2 else None)
    if not password:
        password = getpass.getpass("CORE admin password: ")
    username = os.environ.get("CORE_VERIFY_USERNAME", "coreadmin")
    parsed = urlparse(sys.argv[1])
    connection_type = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = connection_type(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), timeout=240)
    try:
        _, status = call(conn, "GET", "/api/status")
        login_response, login = call(conn, "POST", "/api/login", {"username": username, "password": password})
        cookie = login_response.getheader("Set-Cookie").split(";", 1)[0]
        _, created = call(conn, "POST", "/api/sessions", {}, cookie)
        _, pattern = call(conn, "POST", "/api/chat", {"session_id": created["id"], "message": "请分析当前负荷 pattern，包括基荷、峰值时段、工作日周末、温度、EV 和异常。"}, cookie)
        scenario = {"daily_load_kwh": 760, "pv_capacity_kw": 160, "battery_capacity_kwh": 280, "grid_limit_kw": 95, "temperature_c": 31}
        _, physics = call(conn, "POST", "/api/simulate", scenario, cookie)
        _, surrogate = call(conn, "POST", "/api/surrogate", scenario, cookie)
        _, public_patterns = call(conn, "GET", "/api/research/patterns", None, cookie)
        _, figures = call(conn, "GET", "/api/research/figures", None, cookie)
        community = {
            "houses": 12, "mean_house_daily_kwh": 24, "pv_capacity_kw": 90,
            "battery_capacity_kwh": 180, "fuel_cell_capacity_kw": 25,
            "diesel_capacity_kw": 45, "outage_start_hour": 17,
            "outage_duration_h": 5, "control_mode": "resilience",
        }
        _, community_physics = call(conn, "POST", "/api/community/simulate", community, cookie)
        _, community_surrogate = call(conn, "POST", "/api/community/surrogate", community, cookie)
        _, public_chat = call(conn, "POST", "/api/chat", {"session_id": created["id"], "message": "请用公开数据总结四类社区用户画像和用电原型"}, cookie)
        _, community_chat = call(conn, "POST", "/api/chat", {"session_id": created["id"], "message": "运行社区物理仿真：12户，90 kW PV，180 kWh 电池，25 kW 燃料电池，45 kW 柴油机，17点停电5小时"}, cookie)
        _, community_surrogate_chat = call(conn, "POST", "/api/chat", {"session_id": created["id"], "message": "用社区 surrogate 预测同一工况"}, cookie)
        _, simulink_policy_chat = call(conn, "POST", "/api/chat", {"session_id": created["id"], "message": "请总结 Simulink 协调策略的峰值和成本初步结果"}, cookie)
        summary = {
            "base_url": sys.argv[1], "http_ok": True, "login_ok": login["ok"],
            "setup_required": status["setup_required"], "llm_available": status["llm"]["available"],
            "pattern_tool": pattern["tool_result"]["tool"], "pattern_answer_preview": pattern["answer"][:240],
            "physics_source": physics["result_source"], "physics_summary": physics["summary"],
            "surrogate_source": surrogate["result_source"], "surrogate_prediction": surrogate["prediction"],
            "public_archetypes": len(public_patterns["archetypes"]), "proposal_figures": len(figures["figures"]),
            "public_pattern_chat_tool": public_chat["tool_result"]["tool"],
            "community_physics_source": community_physics["result_source"],
            "community_physics_chat_tool": community_chat["tool_result"]["tool"],
            "community_surrogate_source": community_surrogate["result_source"],
            "community_surrogate_chat_tool": community_surrogate_chat["tool_result"]["tool"],
            "simulink_policy_tool": simulink_policy_chat["tool_result"]["tool"],
            "simulink_policy_source": simulink_policy_chat["tool_result"]["result_source"],
            "simulink_policy_answer": simulink_policy_chat["answer"],
        }
        log_path = Path(__file__).resolve().parents[1] / "artifacts/validation_logs/public_e2e_latest.json"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=True, indent=2))
        print("PUBLIC_E2E_OK")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
