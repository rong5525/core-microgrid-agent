from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .llm import LocalLLM
from .ml import load_surrogate, predict
from .simulation import Scenario, simulate_day
from .community import CommunityScenario, load_archetypes, simulate_community
from .community_ml import load_community_surrogate, predict_community


class ModelRegistry:
    def __init__(self, root: Path):
        self.root = root
        self.bundle: dict[str, Any] | None = None
        self.community_bundle: dict[str, Any] | None = None
        self.archetypes = None
        self.archetype_summary: list[dict[str, Any]] = []
        self.profile: dict[str, Any] | None = None
        self.reload()

    def reload(self) -> None:
        model = self.root / "runtime/models/surrogate.joblib"
        if not model.exists():
            model = self.root / "artifacts/surrogate.joblib"
        self.bundle = load_surrogate(model) if model.exists() else None
        community_model = self.root / "runtime/models/community_surrogate.joblib"
        if not community_model.exists():
            community_model = self.root / "artifacts/community_v2/community_surrogate.joblib"
        self.community_bundle = load_community_surrogate(community_model) if community_model.exists() else None
        feature_path = self.root / "research/public_data/processed/household_features.csv"
        self.archetypes = load_archetypes(feature_path)
        summary_path = self.root / "research/public_data/processed/load_archetypes_bilingual.csv"
        if summary_path.exists():
            import pandas as pd
            self.archetype_summary = pd.read_csv(summary_path).to_dict(orient="records")
        profile = self.root / "runtime/profile.json"
        if not profile.exists():
            profile = self.root / "artifacts/demo_pattern_profile.json"
        self.profile = json.loads(profile.read_text(encoding="utf-8")) if profile.exists() else None

    def status(self) -> dict[str, Any]:
        return {"surrogate": {"available": bool(self.bundle), "metadata": self.bundle["metadata"] if self.bundle else None},
                "community_surrogate": {"available": bool(self.community_bundle), "metadata": self.community_bundle["metadata"] if self.community_bundle else None},
                "public_pattern_atlas": {"available": bool(self.archetype_summary), "archetypes": len(self.archetype_summary), "households": int(sum(x.get("households", 0) for x in self.archetype_summary))},
                "pattern_profile": {"available": bool(self.profile), "source": self.profile.get("source") if self.profile else None}}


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


def community_from_payload(data: dict[str, Any]) -> CommunityScenario:
    allowed = set(CommunityScenario.__dataclass_fields__)
    clean = {k: v for k, v in data.items() if k in allowed}
    if "houses" in clean:
        clean["houses"] = int(clean["houses"])
    return CommunityScenario(**clean)


def community_from_prompt(prompt: str) -> CommunityScenario:
    s = CommunityScenario()
    patterns = {
        "houses": r"(?:houses?|homes?|户|房屋)[^0-9]{0,10}([0-9]+)",
        "mean_house_daily_kwh": r"(?:per.?house|每户)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        "pv_capacity_kw": r"(?:PV|solar|光伏)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        "battery_capacity_kwh": r"(?:battery|电池)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        "fuel_cell_capacity_kw": r"(?:fuel.?cell|燃料电池)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        "diesel_capacity_kw": r"(?:diesel|柴油机|柴油发电机)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        "grid_limit_kw": r"(?:grid.?limit|并网限额|电网限额)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        "outage_duration_h": r"(?:outage|停电)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
    }
    for field, pattern in patterns.items():
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            setattr(s, field, int(match.group(1)) if field == "houses" else float(match.group(1)))
    if re.search(r"resilien|韧性|停电", prompt, re.IGNORECASE): s.control_mode = "resilience"
    elif re.search(r"low.?carbon|低碳", prompt, re.IGNORECASE): s.control_mode = "low_carbon"
    return s


class MicrogridAgent:
    def __init__(self, registry: ModelRegistry, llm: LocalLLM):
        self.registry, self.llm = registry, llm

    def tool(self, prompt: str) -> dict[str, Any]:
        lower = prompt.lower()
        if any(k in lower for k in ("public pattern", "公开数据", "用户画像", "archetype", "原型")):
            return {"tool": "public_pattern_atlas", "result_source": "PUBLIC_MEASURED_DATA_PLUS_NEURAL_AUTOENCODER",
                    "archetypes": self.registry.archetype_summary,
                    "method": "813 measured households/case studies; 24-18-6-18-24 autoencoder; 4 interpretability-constrained community archetypes"}
        if any(k in lower for k in ("pattern", "模式", "基荷", "峰值时段", "工作日", "周末", "温度敏感", "ev", "异常")):
            return {"tool": "load_pattern", "result_source": "DETERMINISTIC_TIME_SERIES_ANALYSIS", "profile": self.registry.profile or {"error": "No analyzed profile is active; upload a CSV/XLSX first."}}
        if any(k in lower for k in ("community", "社区", "fuel cell", "燃料电池", "diesel", "柴油")):
            scenario = community_from_prompt(prompt)
            if any(k in lower for k in ("surrogate", "神经网络", "代理预测", "mlp")):
                if not self.registry.community_bundle:
                    return {"tool": "community_surrogate", "error": "Community surrogate model is not available."}
                return {"tool": "community_surrogate", "scenario": asdict(scenario),
                        "result": predict_community(self.registry.community_bundle, scenario),
                        "warning": "NEURAL_NETWORK_APPROXIMATION — verify critical cases with the deterministic physics simulator."}
            result = simulate_community(scenario, self.registry.archetypes)
            return {"tool": "community_simulation", "scenario": result["scenario"], "result": result["summary"],
                    "label": "PHYSICS_SIMULATION — deterministic 15-minute multi-house energy balance"}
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
        if tool["tool"] == "public_pattern_atlas":
            parts = [f"A{int(a['archetype'])} {a['label_zh']}/{a['label_en']}：{int(a['households'])} 户，典型峰值 {int(a['typical_peak_hour'])}:00，负荷率 {a['mean_load_factor']:.3f}" for a in tool["archetypes"]]
            return "[公开实测数据＋神经自编码画像] " + "；".join(parts) + "。K=4 是 proposal 可解释性约束；未约束 silhouette 最优为 K=2。"
        r = tool["result"]
        if tool["tool"].startswith("community"):
            label = "社区代理神经网络近似" if tool["tool"] == "community_surrogate" else "社区物理仿真"
            return (f"[{label}] 日购电 {r['grid_import_kwh']:.2f} kWh，峰值购电 {r['peak_grid_import_kw']:.2f} kW，"
                    f"运行成本 ${r['operating_cost_usd']:.2f}，可再生占比 {r['renewable_fraction']:.3f}，"
                    f"未供电 {r['unserved_energy_kwh']:.2f} kWh，柴油 {r['diesel_energy_kwh']:.2f} kWh，燃料电池 {r['fuel_cell_energy_kwh']:.2f} kWh。"
                    + (" 这是神经网络近似，非物理仿真。" if tool["tool"] == "community_surrogate" else ""))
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
