from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np

from .community import FEATURES, TARGETS, CommunityScenario, scenario_features


def augment(raw: np.ndarray) -> np.ndarray:
    x = np.asarray(raw, float); c = {n: x[:, i] for i, n in enumerate(FEATURES)}
    total_load = c["houses"]*c["mean_house_daily_kwh"]*(1+.014*np.maximum(c["temperature_c"]-24, 0)+.010*np.maximum(16-c["temperature_c"], 0))
    pv_proxy = c["pv_capacity_kw"]*c["solar_factor"]*7.25
    outage_load = total_load*c["outage_duration_h"]/24
    usable_battery = c["battery_capacity_kwh"]*np.maximum(c["initial_soc"]-c["min_soc"], 0)*np.sqrt(c["battery_roundtrip_efficiency"])
    grid_day = c["grid_limit_kw"]*24
    backup_energy = c["fuel_cell_capacity_kw"]*c["outage_duration_h"] + c["diesel_capacity_kw"]*c["outage_duration_h"] + usable_battery
    derived = np.column_stack([
        total_load, pv_proxy, pv_proxy/np.maximum(total_load, 1), outage_load, usable_battery,
        grid_day, total_load-grid_day, np.maximum(total_load-grid_day, 0), backup_energy,
        outage_load-backup_energy, np.maximum(outage_load-backup_energy, 0),
        c["pv_capacity_kw"]/np.maximum(c["grid_limit_kw"], 1),
        c["battery_power_kw"]/np.maximum(c["grid_limit_kw"], 1),
        c["fuel_cell_capacity_kw"]*c["fuel_cell_dispatch_fraction"],
        c["diesel_capacity_kw"]*c["diesel_min_load_fraction"],
        c["import_price_usd_kwh"]*c["peak_price_multiplier"],
    ])
    return np.column_stack([x, derived])


def load_community_surrogate(path: Path) -> dict[str, Any]:
    return joblib.load(path)


def predict_community(bundle: dict[str, Any], scenario: CommunityScenario) -> dict[str, Any]:
    raw = np.asarray([scenario_features(scenario)], float)
    scaled = bundle["model"].predict(bundle["x_scaler"].transform(augment(raw)))
    values = bundle["y_scaler"].inverse_transform(scaled)[0]
    out = {name: float(values[i]) for i, name in enumerate(TARGETS)}
    for key in TARGETS:
        if key not in ("operating_cost_usd",):
            out[key] = max(out[key], 0.0)
    out["renewable_fraction"] = float(np.clip(out["renewable_fraction"], 0, 1))
    out["result_source"] = "NEURAL_NETWORK_APPROXIMATION"
    out["model_version"] = bundle["metadata"]["version"]
    return out
