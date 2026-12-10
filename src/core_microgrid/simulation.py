from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd


HOURS = np.arange(24, dtype=float)


@dataclass
class Scenario:
    daily_load_kwh: float = 720.0
    load_peak_factor: float = 1.7
    weekend_factor: float = 0.88
    temperature_c: float = 24.0
    pv_capacity_kw: float = 180.0
    solar_factor: float = 0.82
    battery_capacity_kwh: float = 300.0
    battery_power_kw: float = 100.0
    initial_soc: float = 0.50
    min_soc: float = 0.10
    max_soc: float = 0.90
    roundtrip_efficiency: float = 0.90
    import_price_usd_kwh: float = 0.16
    peak_price_multiplier: float = 2.0
    export_price_usd_kwh: float = 0.04
    grid_limit_kw: float = 250.0
    control_mode: str = "self_consumption"
    is_weekend: bool = False


def normalized_load_shape(peak_factor: float = 1.7, is_weekend: bool = False) -> np.ndarray:
    morning = np.exp(-0.5 * ((HOURS - (8.5 if not is_weekend else 10.0)) / 2.1) ** 2)
    evening = np.exp(-0.5 * ((HOURS - 18.5) / 2.8) ** 2)
    business = 0.42 * ((HOURS >= 9) & (HOURS <= 16))
    raw = 0.42 + (0.38 * peak_factor) * morning + (0.58 * peak_factor) * evening + business
    return raw / raw.sum()


def pv_shape(solar_factor: float = 0.82) -> np.ndarray:
    sun = np.sin(np.pi * np.clip((HOURS - 6.0) / 12.0, 0.0, 1.0)) ** 1.55
    clouds = 0.92 + 0.08 * np.cos((HOURS - 13.0) * np.pi / 5.0)
    return np.maximum(0.0, sun * clouds * solar_factor)


def tariff_profile(base: float, peak_multiplier: float) -> np.ndarray:
    price = np.full(24, base, dtype=float)
    price[(HOURS >= 16) & (HOURS < 21)] *= peak_multiplier
    price[(HOURS >= 0) & (HOURS < 6)] *= 0.72
    return price


def simulate_day(scenario: Scenario, load_shape: np.ndarray | None = None) -> dict[str, Any]:
    s = scenario
    shape = normalized_load_shape(s.load_peak_factor, s.is_weekend) if load_shape is None else np.asarray(load_shape, dtype=float)
    shape = np.maximum(shape, 0.0) / np.maximum(np.sum(shape), 1e-12)
    temp_multiplier = 1.0 + 0.012 * max(s.temperature_c - 24.0, 0.0) + 0.009 * max(16.0 - s.temperature_c, 0.0)
    load = shape * s.daily_load_kwh * temp_multiplier * (s.weekend_factor if s.is_weekend else 1.0)
    pv = pv_shape(s.solar_factor) * s.pv_capacity_kw
    price = tariff_profile(s.import_price_usd_kwh, s.peak_price_multiplier)
    grid = np.zeros(24)
    export = np.zeros(24)
    curtail = np.zeros(24)
    unserved = np.zeros(24)
    charge = np.zeros(24)
    discharge = np.zeros(24)
    soc = np.zeros(25)
    soc[0] = np.clip(s.initial_soc, s.min_soc, s.max_soc)
    eta = np.sqrt(np.clip(s.roundtrip_efficiency, 0.25, 1.0))
    cap = max(s.battery_capacity_kwh, 0.0)
    power = max(s.battery_power_kw, 0.0)

    for h in range(24):
        net = load[h] - pv[h]
        energy = soc[h] * cap
        if cap > 0 and power > 0:
            if net < 0:
                room = max((s.max_soc * cap - energy) / eta, 0.0)
                charge[h] = min(-net, power, room)
            else:
                available = max((energy - s.min_soc * cap) * eta, 0.0)
                discharge_target = net
                if s.control_mode == "peak_shaving":
                    discharge_target = max(net - 0.62 * s.grid_limit_kw, 0.0)
                elif s.control_mode == "price_arbitrage" and price[h] < s.import_price_usd_kwh * 1.15:
                    discharge_target = 0.0
                    room = max((s.max_soc * cap - energy) / eta, 0.0)
                    charge[h] = min(power, room, max(s.grid_limit_kw - net, 0.0))
                discharge[h] = min(discharge_target, power, available)
            energy = energy + charge[h] * eta - discharge[h] / eta
            soc[h + 1] = np.clip(energy / cap, s.min_soc, s.max_soc)
        else:
            soc[h + 1] = 0.0
        residual = load[h] + charge[h] - pv[h] - discharge[h]
        if residual >= 0:
            grid[h] = min(residual, max(s.grid_limit_kw, 0.0))
            unserved[h] = max(residual - grid[h], 0.0)
        else:
            export_capacity = max(s.grid_limit_kw, 0.0)
            export[h] = min(-residual, export_capacity)
            curtail[h] = max(-residual - export[h], 0.0)

    import_cost = float(np.sum(grid * price))
    export_revenue = float(np.sum(export * s.export_price_usd_kwh))
    served = float(np.sum(load) - np.sum(unserved))
    renewable_used = float(np.sum(pv) - np.sum(export) - np.sum(curtail))
    renewable_fraction = float(np.clip(renewable_used / max(served, 1e-9), 0.0, 1.0))
    timeseries = pd.DataFrame({
        "hour": np.arange(24), "load_kw": load, "pv_kw": pv, "battery_charge_kw": charge,
        "battery_discharge_kw": discharge, "soc": soc[1:], "grid_import_kw": grid,
        "grid_export_kw": export, "curtailment_kw": curtail, "unserved_kw": unserved,
        "price_usd_kwh": price,
    })
    summary = {
        "daily_grid_import_kwh": float(np.sum(grid)),
        "peak_grid_import_kw": float(np.max(grid)),
        "daily_cost_usd": import_cost - export_revenue,
        "renewable_fraction": renewable_fraction,
        "unserved_energy_kwh": float(np.sum(unserved)),
        "curtailed_energy_kwh": float(np.sum(curtail)),
        "grid_export_kwh": float(np.sum(export)),
        "load_energy_kwh": float(np.sum(load)),
        "pv_energy_kwh": float(np.sum(pv)),
        "physics_source": "deterministic_python_discrete_time_v1",
    }
    return {"scenario": asdict(s), "summary": summary, "timeseries": timeseries}


FEATURES = [
    "daily_load_kwh", "load_peak_factor", "weekend_factor", "temperature_c", "pv_capacity_kw",
    "solar_factor", "battery_capacity_kwh", "battery_power_kw", "initial_soc", "min_soc", "max_soc",
    "roundtrip_efficiency", "import_price_usd_kwh", "peak_price_multiplier", "export_price_usd_kwh",
    "grid_limit_kw", "is_weekend", "control_mode_code",
]

TARGETS = ["daily_grid_import_kwh", "peak_grid_import_kw", "daily_cost_usd", "renewable_fraction", "unserved_energy_kwh"]
CONTROL_CODES = {"self_consumption": 0, "peak_shaving": 1, "price_arbitrage": 2}


def scenario_features(s: Scenario) -> list[float]:
    d = asdict(s)
    d["is_weekend"] = float(s.is_weekend)
    d["control_mode_code"] = float(CONTROL_CODES.get(s.control_mode, 0))
    return [float(d[name]) for name in FEATURES]


def random_scenario(rng: np.random.Generator) -> Scenario:
    mode = ("self_consumption", "peak_shaving", "price_arbitrage")[int(rng.integers(0, 3))]
    return Scenario(
        daily_load_kwh=float(rng.uniform(180, 1800)), load_peak_factor=float(rng.uniform(0.8, 2.6)),
        weekend_factor=float(rng.uniform(0.72, 1.08)), temperature_c=float(rng.uniform(-8, 38)),
        pv_capacity_kw=float(rng.uniform(0, 520)), solar_factor=float(rng.uniform(0.18, 1.08)),
        battery_capacity_kwh=float(rng.choice([0.0, rng.uniform(40, 900)])), battery_power_kw=float(rng.uniform(20, 300)),
        initial_soc=float(rng.uniform(0.15, 0.85)), min_soc=float(rng.uniform(0.05, 0.2)),
        max_soc=float(rng.uniform(0.8, 0.98)), roundtrip_efficiency=float(rng.uniform(0.76, 0.96)),
        import_price_usd_kwh=float(rng.uniform(0.08, 0.34)), peak_price_multiplier=float(rng.uniform(1.0, 3.8)),
        export_price_usd_kwh=float(rng.uniform(0.0, 0.12)), grid_limit_kw=float(rng.uniform(35, 420)),
        control_mode=mode, is_weekend=bool(rng.integers(0, 2)),
    )


def generate_cases(count: int = 6000, seed: int = 20261209, load_shape: np.ndarray | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows: list[dict[str, float]] = []
    for case_id in range(count):
        s = random_scenario(rng)
        result = simulate_day(s, load_shape=load_shape)["summary"]
        row = {name: value for name, value in zip(FEATURES, scenario_features(s), strict=True)}
        row.update({name: float(result[name]) for name in TARGETS})
        row["case_id"] = case_id
        row["synthetic_demo"] = True
        rows.append(row)
    return pd.DataFrame(rows)

