from __future__ import annotations

import json
import re
import csv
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
        self.h1_h7_atlas: dict[str, Any] | None = None
        self.clear_pattern_screening: dict[str, Any] | None = None
        self.simulink_policy_evidence: dict[str, Any] | None = None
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
        atlas_path = self.root / "artifacts/h1_h7_behavior/h1_h7_agent_atlas.json"
        self.h1_h7_atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.exists() else None
        clear_path = self.root / "artifacts/clear_h1_h7_patterns/clear_pattern_screening.json"
        self.clear_pattern_screening = json.loads(clear_path.read_text(encoding="utf-8")) if clear_path.exists() else None
        policy_path = self.root / "matlab/results_learned_patterns/community_policy_comparison.csv"
        provenance_path = self.root / "matlab/results_learned_patterns/SIMULINK_EXECUTION_PROVENANCE.txt"
        self.simulink_policy_evidence = None
        if policy_path.exists():
            with policy_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            indexed = {str(row.get("case") or row.get("policy") or "").strip().lower(): row for row in rows}
            if "unmanaged" in indexed and "managed" in indexed:
                def number(case: str, key: str) -> float:
                    return float(indexed[case][key])
                unmanaged = {
                    "grid_import_kwh": number("unmanaged", "grid_import_kwh"),
                    "peak_grid_import_kw": number("unmanaged", "peak_grid_import_kw"),
                    "operating_cost_usd": number("unmanaged", "operating_cost_usd"),
                }
                managed = {
                    "grid_import_kwh": number("managed", "grid_import_kwh"),
                    "peak_grid_import_kw": number("managed", "peak_grid_import_kw"),
                    "operating_cost_usd": number("managed", "operating_cost_usd"),
                }
                self.simulink_policy_evidence = {
                    "source": "ACTUAL_SIMULINK_EXECUTION_R2026A",
                    "model": "CORE_LearnedPattern_Microgrid.slx",
                    "unmanaged": unmanaged,
                    "managed": managed,
                    "peak_reduction_percent": 100.0 * (1.0 - managed["peak_grid_import_kw"] / unmanaged["peak_grid_import_kw"]),
                    "cost_reduction_percent": 100.0 * (1.0 - managed["operating_cost_usd"] / unmanaged["operating_cost_usd"]),
                    "energy_change_percent": 100.0 * (managed["grid_import_kwh"] / unmanaged["grid_import_kwh"] - 1.0),
                    "policy": "Preserve daily EV energy; shift flexible charging to overnight/PV hours; apply a balanced 6 kWh community-battery charge/discharge shift.",
                    "limitations": "Measured public profile shapes; synthetic tariff and demonstration policy. This is actual Simulink execution, not neural-surrogate output.",
                    "provenance_available": provenance_path.exists(),
                }
        profile = self.root / "runtime/profile.json"
        if not profile.exists():
            profile = self.root / "artifacts/demo_pattern_profile.json"
        self.profile = json.loads(profile.read_text(encoding="utf-8")) if profile.exists() else None

    def status(self) -> dict[str, Any]:
        return {"surrogate": {"available": bool(self.bundle), "metadata": self.bundle["metadata"] if self.bundle else None},
                "community_surrogate": {"available": bool(self.community_bundle), "metadata": self.community_bundle["metadata"] if self.community_bundle else None},
                "public_pattern_atlas": {"available": bool(self.archetype_summary), "archetypes": len(self.archetype_summary), "households": int(sum(x.get("households", 0) for x in self.archetype_summary))},
                "h1_h7_atlas": {"available": bool(self.h1_h7_atlas), "classes": len(self.h1_h7_atlas.get("classes", [])) if self.h1_h7_atlas else 0},
                "clear_pattern_screening": {"available": bool(self.clear_pattern_screening)},
                "simulink_policy_evidence": {"available": bool(self.simulink_policy_evidence), "source": self.simulink_policy_evidence.get("source") if self.simulink_policy_evidence else None},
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
        "houses": [
            r"([0-9]+)\s*(?:houses?|homes?|户|房屋)",
            r"(?:houses?|homes?|户数|房屋数)[^0-9]{0,10}([0-9]+)",
        ],
        "mean_house_daily_kwh": [
            r"(?:per.?house|每户)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        ],
        "pv_capacity_kw": [
            r"([0-9]+(?:\.[0-9]+)?)\s*(?:kW)?\s*(?:PV|solar|光伏)",
            r"(?:PV|solar|光伏)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        ],
        "battery_capacity_kwh": [
            r"([0-9]+(?:\.[0-9]+)?)\s*(?:kWh)?\s*(?:battery|电池|储能)",
            r"(?:battery|电池|储能)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        ],
        "fuel_cell_capacity_kw": [
            r"([0-9]+(?:\.[0-9]+)?)\s*(?:kW)?\s*(?:fuel.?cell|燃料电池)",
            r"(?:fuel.?cell|燃料电池)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        ],
        "diesel_capacity_kw": [
            r"([0-9]+(?:\.[0-9]+)?)\s*(?:kW)?\s*(?:diesel|柴油机|柴油发电机)",
            r"(?:diesel|柴油机|柴油发电机)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)",
        ],
        "grid_limit_kw": [
            r"(?:grid.?limit|并网限额|电网限额)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        ],
        "outage_start_hour": [
            r"([0-9]+(?:\.[0-9]+)?)\s*(?:点|时|:00)?\s*(?:开始)?(?:停电|outage)",
            r"(?:outage.?start|停电开始)[^0-9]{0,10}([0-9]+(?:\.[0-9]+)?)",
        ],
        "outage_duration_h": [
            r"(?:停电|outage)[^0-9]{0,12}([0-9]+(?:\.[0-9]+)?)\s*(?:hours?|h|小时)",
        ],
    }
    for field, candidates in patterns.items():
        for pattern in candidates:
            match = re.search(pattern, prompt, re.IGNORECASE)
            if match:
                setattr(s, field, int(match.group(1)) if field == "houses" else float(match.group(1)))
                break
    if re.search(r"resilien|韧性|停电", prompt, re.IGNORECASE): s.control_mode = "resilience"
    elif re.search(r"low.?carbon|低碳", prompt, re.IGNORECASE): s.control_mode = "low_carbon"
    return s


class MicrogridAgent:
    def __init__(self, registry: ModelRegistry, llm: LocalLLM):
        self.registry, self.llm = registry, llm

    def tool(self, prompt: str) -> dict[str, Any]:
        lower = prompt.lower()
        if "simulink" in lower and any(k in lower for k in ("policy", "策略", "协调", "移峰", "peak", "峰值", "cost", "成本", "preliminary", "初步结果")):
            return {"tool": "simulink_policy_evidence", "result_source": "ACTUAL_SIMULINK_EXECUTION_R2026A",
                    "result": self.registry.simulink_policy_evidence or {"error": "Simulink policy evidence is not available in this installation."}}
        if re.search(r"\bh[1-7]\b|h1.?h7|h1.?到.?h7", lower) and any(k in lower for k in ("清晰", "可分", "分开", "筛选")):
            return {"tool": "clear_pattern_screening", "result_source": "CONSERVATIVE_SILHOUETTE_SCREENING",
                    "screening": self.registry.clear_pattern_screening or {"error": "Clear-pattern screening is not available."}}
        if re.search(r"\bh[1-7]\b|h1.?h7|h1.?到.?h7|电池用户|全配置", lower):
            return {"tool": "h1_h7_atlas", "result_source": "MEASURED_DATA_PLUS_NEURAL_AUTOENCODER_WITH_EVIDENCE_GRADES",
                    "atlas": self.registry.h1_h7_atlas or {"error": "H1-H7 atlas is not available."}}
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
        if tool["tool"] == "h1_h7_atlas":
            atlas = tool["atlas"]
            if atlas.get("error"):
                return atlas["error"]
            parts = []
            for cls in atlas["classes"]:
                labels = [str(x.get("label_zh", "未命名")) for x in cls.get("subtypes", [])]
                parts.append(f"{cls['id']}（{cls['system']}，{cls['evidence']}）：" + "、".join(labels))
            return "[H1–H7 数据驱动家庭能源画像] " + "；".join(parts) + "。H4为反事实，H6/H7为探索性日运行工况。"
        if tool["tool"] == "clear_pattern_screening":
            screening = tool["screening"]
            if screening.get("error"):
                return screening["error"]
            return ("[最终H–P分类] 共4类家庭配置、6个运行模式："
                    "H1普通住宅—H1-P1典型住宅负荷；"
                    "H2 EV住宅—H2-P1凌晨延迟充电、H2-P2晚间充电；"
                    "H3 PV住宅—H3-P1自发自用与午间外送；"
                    "H4电池住宅—H4-P1夜充日放、H4-P2低循环。"
                    "H表示Household class，P表示data-driven operating pattern。"
                    "历史数据内部的H5仅作为来源ID保留，对外统一映射为H4。")
        if tool["tool"] == "simulink_policy_evidence":
            r = tool["result"]
            if r.get("error"):
                return r["error"]
            u, m = r["unmanaged"], r["managed"]
            return ("[实际 Simulink R2026a 运行，不是神经网络近似] "
                    f"未协调：购电 {u['grid_import_kwh']:.2f} kWh、峰值 {u['peak_grid_import_kw']:.2f} kW、成本 ${u['operating_cost_usd']:.2f}；"
                    f"协调后：购电 {m['grid_import_kwh']:.2f} kWh、峰值 {m['peak_grid_import_kw']:.2f} kW、成本 ${m['operating_cost_usd']:.2f}。"
                    f"峰值降低 {r['peak_reduction_percent']:.1f}%，成本降低 {r['cost_reduction_percent']:.1f}%，日购电变化 {r['energy_change_percent']:+.3f}%。"
                    "策略保持每日 EV 能量不变，把可调充电移至夜间/PV 时段，并执行社区电池 6 kWh 平衡移峰。"
                    "公开实测曲线形状用于输入；电价和策略是合成演示假设，因此这是可复现的初步政策证据，不是最优控制结论。")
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
