from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .llm import LocalLLM
from .ml import load_surrogate, predict
from .simulation import Scenario, simulate_day


class ModelRegistry:
    def __init__(self, root: Path):
        self.root = root
        self.bundle: dict[str, Any] | None = None
        self.profile: dict[str, Any] | None = None
        self.reload()

    def reload(self) -> None:
        model = self.root / "runtime/models/surrogate.joblib"
        if not model.exists():
            model = self.root / "artifacts/surrogate.joblib"
        self.bundle = load_surrogate(model) if model.exists() else None
        profile = self.root / "runtime/profile.json"
        if not profile.exists():
            profile = self.root / "artifacts/demo_pattern_profile.json"
        self.profile = json.loads(profile.read_text(encoding="utf-8")) if profile.exists() else None

    def status(self) -> dict[str, Any]:
        return {"surrogate": {"available": bool(self.bundle), "metadata": self.bundle["metadata"] if self.bundle else None}, "pattern_profile": {"available": bool(self.profile), "source": self.profile.get("source") if self.profile else None}}


def scenario_from_payload(data: dict[str, Any]) -> Scenario:
    allowed = set(Scenario.__dataclass_fields__)
    clean = {k: v for k, v in data.items() if k in allowed}
    if "is_weekend" in clean:
        clean["is_weekend"] = bool(clean["is_weekend"])
    return Scenario(**clean)


def scenario_from_prompt(prompt: str) -> Scenario:
    s = Scenario()
    patterns = {
        "daily_load_kwh": r"(?:load|负荷|用电量)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)\s*(?:kWh)?",
        "pv_capacity_kw": r"(?:PV|solar|光伏)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)\s*(?:kW)?",
        "battery_capacity_kwh": r"(?:battery|电池)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)\s*(?:kWh)?",
        "battery_power_kw": r"(?:battery power|电池功率)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        "temperature_c": r"(?:temperature|temp|温度)[^0-9-]{0,10}(-?[0-9]+(?:\.[0-9]+)?)",
        "grid_limit_kw": r"(?:grid limit|并网限额|电网限额)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        "import_price_usd_kwh": r"(?:price|电价)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
    }
    for field, pattern in patterns.items():
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            setattr(s, field, float(match.group(1)))
    if re.search(r"weekend|周末", prompt, re.IGNORECASE):
        s.is_weekend = True
    if re.search(r"peak.?shav|削峰", prompt, re.IGNORECASE):
        s.control_mode = "peak_shaving"
    elif re.search(r"arbitrage|套利", prompt, re.IGNORECASE):
        s.control_mode = "price_arbitrage"
    return s


class MicrogridAgent:
    def __init__(self, registry: ModelRegistry, llm: LocalLLM):
        self.registry, self.llm = registry, llm

    def tool(self, prompt: str) -> dict[str, Any]:
        lower = prompt.lower()
        if any(k in lower for k in ("pattern", "模式", "基荷", "峰值时段", "工作日", "周末", "温度敏感", "ev", "异常")):
            return {"tool": "load_pattern", "result_source": "DETERMINISTIC_TIME_SERIES_ANALYSIS", "profile": self.registry.profile or {"error": "No analyzed profile is active; upload a CSV/XLSX first."}}
        scenario = scenario_from_prompt(prompt)
        if any(k in lower for k in ("surrogate", "神经网络", "代理预测", "mlp")):
            if not self.registry.bundle:
                return {"tool": "surrogate", "error": "Surrogate model is not available."}
            return {"tool": "surrogate", "scenario": asdict(scenario), "result": predict(self.registry.bundle, scenario), "warning": "NEURAL_NETWORK_APPROXIMATION — use the physics simulator for authoritative accounting."}
        result = simulate_day(scenario)
        return {"tool": "microgrid_simulation", "scenario": result["scenario"], "result": result["summary"], "label": "PHYSICS_SIMULATION — deterministic hourly energy balance"}

    @staticmethod
    def deterministic_answer(tool: dict[str, Any]) -> str:
        if tool.get("error"):
            return tool["error"]
        if tool["tool"] == "load_pattern":
            p = tool["profile"]
            if p.get("error"):
                return p["error"]
            return (f"[确定性时序分析] 基荷 {p['base_load_kw']:.2f} kW，峰值 {p['peak_load_kw']:.2f} kW，负荷率 {p['load_factor']:.3f}；"
                    f"峰值小时 {p['peak_hours']}；周末相对工作日 {p.get('weekend_difference_percent') or 0:.1f}%；"
                    f"EV/夜间充电迹象：{'有' if p['ev_or_night_charging']['detected'] else '未检出'}；异常时段 {len(p['anomaly_periods'])} 个。")
        r = tool["result"]
        label = "神经网络近似" if tool["tool"] == "surrogate" else "物理仿真"
        return (f"[{label}] 日购电 {r['daily_grid_import_kwh']:.2f} kWh，峰值购电 {r['peak_grid_import_kw']:.2f} kW，"
                f"净成本 ${r['daily_cost_usd']:.2f}，可再生占比 {r['renewable_fraction']:.3f}，"
                f"未供电 {r['unserved_energy_kwh']:.2f} kWh。" + (" 这是神经网络近似，非物理仿真。" if tool["tool"] == "surrogate" else ""))

    def respond(self, prompt: str, history: list[dict[str, str]]) -> tuple[str, dict[str, Any]]:
        tool = self.tool(prompt)
        if self.llm.available():
            try:
                return self.llm.organize(prompt, tool, history), tool
            except (OSError, RuntimeError, KeyError, json.JSONDecodeError):
                pass
        return self.deterministic_answer(tool), tool
