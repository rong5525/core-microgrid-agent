from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


DT_H = 0.25
STEPS = 96
TIME_H = np.arange(STEPS) * DT_H


@dataclass
class CommunityScenario:
    houses: int = 12
    mean_house_daily_kwh: float = 24.0
    archetype_1_share: float = 0.55
    archetype_2_share: float = 0.20
    archetype_3_share: float = 0.15
    archetype_4_share: float = 0.10
    temperature_c: float = 24.0
    solar_factor: float = 0.82
    pv_capacity_kw: float = 90.0
    battery_capacity_kwh: float = 180.0
    battery_power_kw: float = 60.0
    initial_soc: float = 0.55
    min_soc: float = 0.12
    max_soc: float = 0.92
    battery_roundtrip_efficiency: float = 0.90
    fuel_cell_capacity_kw: float = 25.0
    fuel_cell_dispatch_fraction: float = 0.35
    fuel_cell_efficiency: float = 0.50
    hydrogen_price_usd_kg: float = 6.5
    diesel_capacity_kw: float = 45.0
    diesel_min_load_fraction: float = 0.25
    diesel_price_usd_l: float = 1.35
    grid_limit_kw: float = 80.0
    outage_start_hour: float = 0.0
    outage_duration_h: float = 0.0
    import_price_usd_kwh: float = 0.16
    peak_price_multiplier: float = 2.2
    export_price_usd_kwh: float = 0.04
    critical_load_fraction: float = 0.55
    reserve_soc: float = 0.25
    control_mode: str = "economic"


FEATURES = [
    "houses", "mean_house_daily_kwh", "archetype_1_share", "archetype_2_share",
    "archetype_3_share", "archetype_4_share", "temperature_c", "solar_factor",
    "pv_capacity_kw", "battery_capacity_kwh", "battery_power_kw", "initial_soc",
    "min_soc", "max_soc", "battery_roundtrip_efficiency", "fuel_cell_capacity_kw",
    "fuel_cell_dispatch_fraction", "fuel_cell_efficiency", "hydrogen_price_usd_kg",
    "diesel_capacity_kw", "diesel_min_load_fraction", "diesel_price_usd_l",
    "grid_limit_kw", "outage_start_hour", "outage_duration_h", "import_price_usd_kwh",
    "peak_price_multiplier", "export_price_usd_kwh", "critical_load_fraction", "reserve_soc",
    "control_mode_code",
]

TARGETS = [
    "grid_import_kwh", "peak_grid_import_kw", "operating_cost_usd", "renewable_fraction",
    "unserved_energy_kwh", "curtailed_energy_kwh", "diesel_energy_kwh", "diesel_fuel_l",
    "fuel_cell_energy_kwh", "hydrogen_kg", "battery_throughput_kwh", "co2_kg",
]

CONTROL_CODES = {"economic": 0.0, "resilience": 1.0, "low_carbon": 2.0}


def default_archetypes() -> np.ndarray:
    h = np.arange(24)
    profiles = [
        0.45 + 0.45*np.exp(-0.5*((h-7.5)/2.0)**2) + 0.90*np.exp(-0.5*((h-19)/2.8)**2),
        0.70 + 0.90*np.exp(-0.5*((h-1.0)/2.5)**2) + 0.55*np.exp(-0.5*((h-11)/3.5)**2),
        0.45 + 0.95*np.exp(-0.5*((h-8)/1.8)**2) + 0.55*np.exp(-0.5*((h-17.5)/2.2)**2),
        0.55 + 0.85*np.exp(-0.5*((h-13)/3.8)**2) + 0.55*np.exp(-0.5*((h-21)/2.0)**2),
    ]
    return np.asarray([p / np.sum(p) for p in profiles])


def load_archetypes(path: Path | None = None) -> np.ndarray:
    if path and path.exists():
        frame = pd.read_csv(path)
        cols = [f"h{h:02d}_share" for h in range(24)]
        profiles = []
        for _, group in frame[frame["archetype"].gt(0)].groupby("archetype"):
            p = group[cols].mean().to_numpy(float)
            profiles.append(p / max(p.sum(), 1e-12))
        if len(profiles) >= 4:
            return np.asarray(profiles[:4])
    return default_archetypes()


def _quarter_hour_profile(hourly_share: np.ndarray) -> np.ndarray:
    x = np.interp(TIME_H, np.arange(24), np.asarray(hourly_share), period=24)
    return x / max(x.sum(), 1e-12)


def _tariff(s: CommunityScenario) -> np.ndarray:
    price = np.full(STEPS, s.import_price_usd_kwh)
    price[(TIME_H >= 16) & (TIME_H < 21)] *= s.peak_price_multiplier
    price[(TIME_H >= 0) & (TIME_H < 6)] *= 0.70
    return price


def simulate_community(s: CommunityScenario, archetypes: np.ndarray | None = None) -> dict[str, Any]:
    arch = default_archetypes() if archetypes is None else np.asarray(archetypes, dtype=float)
    shares = np.maximum(np.array([s.archetype_1_share, s.archetype_2_share, s.archetype_3_share, s.archetype_4_share]), 0)
    shares = shares / max(shares.sum(), 1e-12)
    shape = sum(shares[i] * _quarter_hour_profile(arch[i]) for i in range(4))
    temp_multiplier = 1.0 + 0.014*max(s.temperature_c-24, 0) + 0.010*max(16-s.temperature_c, 0)
    load = shape * s.houses * s.mean_house_daily_kwh * temp_multiplier / DT_H
    solar = np.maximum(np.sin(np.pi*np.clip((TIME_H-6)/12, 0, 1)), 0) ** 1.55
    cloud = 0.93 + 0.07*np.cos((TIME_H-13)*np.pi/5)
    pv = s.pv_capacity_kw * s.solar_factor * solar * cloud
    price = _tariff(s)
    outage = (TIME_H >= s.outage_start_hour) & (TIME_H < s.outage_start_hour+s.outage_duration_h)
    grid, export, charge, discharge = (np.zeros(STEPS) for _ in range(4))
    fc, diesel, unserved, curtail = (np.zeros(STEPS) for _ in range(4))
    soc = np.zeros(STEPS+1); soc[0] = np.clip(s.initial_soc, s.min_soc, s.max_soc)
    eta = np.sqrt(np.clip(s.battery_roundtrip_efficiency, .4, 1))
    cap = max(s.battery_capacity_kwh, 0); bp = max(s.battery_power_kw, 0)
    h2_kg = np.zeros(STEPS); diesel_l = np.zeros(STEPS)

    for k in range(STEPS):
        net = load[k] - pv[k]
        energy = soc[k] * cap
        if net < 0 and cap > 0:
            room_kw = max((s.max_soc*cap-energy)/(eta*DT_H), 0)
            charge[k] = min(-net, bp, room_kw)
            net += charge[k]
        if net > 0 and s.fuel_cell_capacity_kw > 0:
            target = s.fuel_cell_capacity_kw * np.clip(s.fuel_cell_dispatch_fraction, 0, 1)
            if outage[k] or s.control_mode == "resilience":
                target = s.fuel_cell_capacity_kw
            elif s.control_mode == "low_carbon":
                target = max(target, 0.65*s.fuel_cell_capacity_kw)
            fc[k] = min(net, target)
            net -= fc[k]
            h2_kg[k] = fc[k]*DT_H / max(33.33*s.fuel_cell_efficiency, 1e-9)
        if net > 0 and cap > 0:
            reserve = max(s.min_soc, s.reserve_soc if (s.control_mode == "resilience" and not outage[k]) else s.min_soc)
            available_kw = max((energy-reserve*cap)*eta/DT_H, 0)
            high_price = price[k] >= s.import_price_usd_kwh*1.3
            if outage[k] or high_price or net > s.grid_limit_kw:
                discharge[k] = min(net, bp, available_kw)
                net -= discharge[k]
        if net > 0 and s.diesel_capacity_kw > 0 and (outage[k] or net > s.grid_limit_kw):
            request = min(net, s.diesel_capacity_kw)
            diesel[k] = min(s.diesel_capacity_kw, max(request, s.diesel_min_load_fraction*s.diesel_capacity_kw))
            used = min(net, diesel[k]); net -= used
            if diesel[k] > used:
                curtail[k] += (diesel[k]-used)
            diesel_l[k] = (0.08 + 0.24*diesel[k]) * DT_H
        if net > 0 and not outage[k]:
            grid[k] = min(net, max(s.grid_limit_kw, 0)); net -= grid[k]
        if net > 0:
            unserved[k] = net
        elif net < 0:
            if not outage[k]:
                export[k] = min(-net, max(s.grid_limit_kw, 0)); net += export[k]
            curtail[k] += max(-net, 0)
        if cap > 0:
            energy += charge[k]*eta*DT_H - discharge[k]/eta*DT_H
            soc[k+1] = np.clip(energy/cap, s.min_soc, s.max_soc)
        else:
            soc[k+1] = 0

    load_kwh = float(load.sum()*DT_H)
    pv_kwh = float(pv.sum()*DT_H)
    grid_kwh = float(grid.sum()*DT_H)
    export_kwh = float(export.sum()*DT_H)
    curtail_kwh = float(curtail.sum()*DT_H)
    unserved_kwh = float(unserved.sum()*DT_H)
    diesel_kwh = float(diesel.sum()*DT_H)
    fc_kwh = float(fc.sum()*DT_H)
    diesel_l_total = float(diesel_l.sum())
    h2_total = float(h2_kg.sum())
    battery_throughput = float((charge.sum()+discharge.sum())*DT_H)
    renewable_used = max(pv_kwh-export_kwh-curtail_kwh, 0)
    cost = float((grid*price).sum()*DT_H - export_kwh*s.export_price_usd_kwh +
                 diesel_l_total*s.diesel_price_usd_l + h2_total*s.hydrogen_price_usd_kg)
    co2 = grid_kwh*0.35 + diesel_l_total*2.68 + h2_total*1.0
    summary = {
        "grid_import_kwh": grid_kwh, "peak_grid_import_kw": float(grid.max()),
        "operating_cost_usd": cost, "renewable_fraction": float(np.clip(renewable_used/max(load_kwh-unserved_kwh, 1e-9), 0, 1)),
        "unserved_energy_kwh": unserved_kwh, "curtailed_energy_kwh": curtail_kwh,
        "diesel_energy_kwh": diesel_kwh, "diesel_fuel_l": diesel_l_total,
        "fuel_cell_energy_kwh": fc_kwh, "hydrogen_kg": h2_total,
        "battery_throughput_kwh": battery_throughput, "co2_kg": float(co2),
        "load_energy_kwh": load_kwh, "pv_energy_kwh": pv_kwh, "grid_export_kwh": export_kwh,
        "outage_hours": float(outage.sum()*DT_H),
        "result_source": "DETERMINISTIC_PHYSICS_SIMULATION_15MIN_V2",
    }
    timeseries = pd.DataFrame({
        "time_h": TIME_H, "load_kw": load, "pv_kw": pv, "fuel_cell_kw": fc,
        "battery_charge_kw": charge, "battery_discharge_kw": discharge, "soc": soc[1:],
        "diesel_kw": diesel, "grid_import_kw": grid, "grid_export_kw": export,
        "unserved_kw": unserved, "curtailment_kw": curtail, "outage": outage.astype(int),
        "price_usd_kwh": price,
    })
    return {"scenario": asdict(s), "summary": summary, "timeseries": timeseries}


def scenario_features(s: CommunityScenario) -> list[float]:
    d = asdict(s); d["control_mode_code"] = CONTROL_CODES.get(s.control_mode, 0.0)
    return [float(d[k]) for k in FEATURES]


def random_scenario(rng: np.random.Generator) -> CommunityScenario:
    shares = rng.dirichlet([5, 2.5, 2, 1.5])
    outage_duration = float(rng.choice([0, 0, 0, rng.uniform(1, 12)]))
    return CommunityScenario(
        houses=int(rng.integers(4, 41)), mean_house_daily_kwh=float(rng.uniform(10, 55)),
        archetype_1_share=float(shares[0]), archetype_2_share=float(shares[1]),
        archetype_3_share=float(shares[2]), archetype_4_share=float(shares[3]),
        temperature_c=float(rng.uniform(-8, 40)), solar_factor=float(rng.uniform(.15, 1.08)),
        pv_capacity_kw=float(rng.uniform(0, 320)), battery_capacity_kwh=float(rng.uniform(0, 700)),
        battery_power_kw=float(rng.uniform(0, 220)), initial_soc=float(rng.uniform(.15, .88)),
        min_soc=float(rng.uniform(.05, .18)), max_soc=float(rng.uniform(.82, .98)),
        battery_roundtrip_efficiency=float(rng.uniform(.76, .96)),
        fuel_cell_capacity_kw=float(rng.choice([0, rng.uniform(5, 120)])),
        fuel_cell_dispatch_fraction=float(rng.uniform(0, 1)), fuel_cell_efficiency=float(rng.uniform(.40, .62)),
        hydrogen_price_usd_kg=float(rng.uniform(3.5, 12)), diesel_capacity_kw=float(rng.choice([0, rng.uniform(10, 180)])),
        diesel_min_load_fraction=float(rng.uniform(.15, .40)), diesel_price_usd_l=float(rng.uniform(.9, 2.2)),
        grid_limit_kw=float(rng.uniform(15, 280)), outage_start_hour=float(rng.uniform(0, 20)),
        outage_duration_h=outage_duration, import_price_usd_kwh=float(rng.uniform(.08, .40)),
        peak_price_multiplier=float(rng.uniform(1, 4)), export_price_usd_kwh=float(rng.uniform(0, .15)),
        critical_load_fraction=float(rng.uniform(.35, .85)), reserve_soc=float(rng.uniform(.15, .55)),
        control_mode=("economic", "resilience", "low_carbon")[int(rng.integers(0, 3))],
    )


def generate_community_cases(count: int, seed: int, archetypes: np.ndarray) -> pd.DataFrame:
    rng = np.random.default_rng(seed); rows = []
    for case_id in range(count):
        s = random_scenario(rng); summary = simulate_community(s, archetypes)["summary"]
        row = {k: v for k, v in zip(FEATURES, scenario_features(s), strict=True)}
        row.update({k: float(summary[k]) for k in TARGETS})
        row.update({"case_id": case_id, "synthetic_demo": True,
                    "truth_source": "deterministic_python_15min_physics_simulation_v2"})
        rows.append(row)
    return pd.DataFrame(rows)
