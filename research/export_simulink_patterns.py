from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))

from screen_clear_h1_h7_patterns import (  # noqa: E402
    battery_cluster_x,
    battery_names,
    h1_data,
    h2_data,
    h3_data,
    load_storenet,
    screen,
    storenet_daily,
)


OUT = ROOT / "matlab" / "inputs"
OUT.mkdir(parents=True, exist_ok=True)


def close_and_interpolate(hourly: np.ndarray) -> np.ndarray:
    """Convert a 24-point hourly mean to a closed 15-minute profile."""
    hourly = np.asarray(hourly, dtype=float)
    closed = np.r_[hourly, hourly[0]]
    target = np.arange(0.0, 24.0001, 0.25)
    return PchipInterpolator(np.arange(25, dtype=float), closed)(target)


def mean_by_name(curves: np.ndarray, labels: np.ndarray, names: dict[int, str], phrase: str) -> np.ndarray:
    for raw, name in names.items():
        if phrase in name:
            return curves[labels == raw].mean(axis=0)
    raise KeyError(f"No cluster containing {phrase!r}: {names}")


def main() -> None:
    # H1: the two statistically separable variants are visually close.  The
    # proposal therefore uses their pooled measured mean as one conventional
    # household reference, matching the user's final figure decision.
    _, h1_curves, h1_scores, h1_k, _, _ = h1_data()
    conventional = h1_curves.mean(axis=0)
    # H1 profiles are fractions of daily energy. Scale to a transparent
    # 12 kWh/day demonstration household; the SHAPE remains data-derived.
    conventional_kw = conventional * 12.0

    _, ev_curves, h2_scores, h2_k, h2_labels, h2_names = h2_data()
    ev_delayed = mean_by_name(ev_curves, h2_labels, h2_names, "凌晨")
    try:
        ev_late = mean_by_name(ev_curves, h2_labels, h2_names, "晚间至深夜")
    except KeyError:
        ev_late = mean_by_name(ev_curves, h2_labels, h2_names, "晚间即插")

    _, pv_load, pv_generation, h3_scores, h3_k, _, _ = h3_data()
    pv_home_load = pv_load.mean(axis=0)
    pv_generation_mean = pv_generation.mean(axis=0)

    hourly, _, _ = load_storenet()
    h5_daily, _, h5_cubes, _ = storenet_daily(hourly, "H5")
    h5_x = battery_cluster_x(
        h5_daily,
        h5_cubes,
        ROOT / "artifacts" / "h1_h7_behavior" / "h5_battery_autoencoder.joblib",
        ["load_kwh", "battery_throughput_kwh", "grid_import_kwh", "soc_swing", "night_charge_share", "evening_discharge_share"],
    )
    h5_scores, h5_k, h5_labels = screen(h5_x)
    h5_names = battery_names(h5_daily, h5_labels, "H5")

    def h5_curve(phrase: str, cube_index: int) -> np.ndarray:
        for raw, name in h5_names.items():
            if phrase in name:
                return h5_cubes[cube_index][h5_labels == raw].mean(axis=0)
        raise KeyError(f"No H5 cluster containing {phrase!r}: {h5_names}")

    battery_night_load = h5_curve("夜充", 0)
    battery_night_net = h5_curve("夜充", 2) - h5_curve("夜充", 3)
    battery_low_load = h5_curve("低循环", 0)
    battery_low_net = h5_curve("低循环", 2) - h5_curve("低循环", 3)

    t = np.arange(0.0, 24.0001, 0.25)
    data = pd.DataFrame(
        {
            "time_h": t,
            "conventional_load_kw": close_and_interpolate(conventional_kw),
            "ev_delayed_kw": close_and_interpolate(ev_delayed),
            "ev_late_kw": close_and_interpolate(ev_late),
            "pv_home_load_kw": close_and_interpolate(pv_home_load),
            "pv_generation_kw": close_and_interpolate(pv_generation_mean),
            "battery_night_load_kw": close_and_interpolate(battery_night_load),
            "battery_night_net_kw": close_and_interpolate(battery_night_net),
            "battery_low_load_kw": close_and_interpolate(battery_low_load),
            "battery_low_net_kw": close_and_interpolate(battery_low_net),
        }
    )
    # Synthetic demonstration tariff, kept separate from measured behavior.
    hour = data.time_h.to_numpy()
    data["tariff_usd_per_kwh"] = np.where(
        (hour >= 16) & (hour < 21), 0.32, np.where((hour >= 0) & (hour < 6), 0.12, 0.20)
    )
    data.to_csv(OUT / "learned_patterns_15min.csv", index=False)

    provenance = {
        "created_by": "export_simulink_patterns.py",
        "time_step_hours": 0.25,
        "profile_points": int(len(data)),
        "closed_endpoint": "row at 24:00 repeats 00:00 so plots and Simulink cover the full day",
        "pattern_sources": {
            "conventional": "measured public household load; pooled H1 mean; scaled to 12 kWh/day for simulation",
            "ev": "measured public EV charger profiles; charger-only incremental demand",
            "pv": "measured same-home load and PV generation profiles",
            "battery": "measured same-home load, charge and discharge profiles",
            "tariff": "SYNTHETIC DEMO; not inferred from public user data",
        },
        "cluster_screening": {
            "H1_best_k": int(h1_k),
            "H1_scores": {str(k): float(v) for k, v in h1_scores.items()},
            "H2_best_k": int(h2_k),
            "H2_scores": {str(k): float(v) for k, v in h2_scores.items()},
            "H3_best_k": int(h3_k),
            "H3_scores": {str(k): float(v) for k, v in h3_scores.items()},
            "H5_best_k": int(h5_k),
            "H5_scores": {str(k): float(v) for k, v in h5_scores.items()},
        },
        "simulation_composition_note": (
            "For the six-house community scenario, EV charger-only profiles are added to the H1 conventional base. "
            "This is an explicit component-composition projection, not a claim of same-home joint measurement."
        ),
    }
    (OUT / "learned_patterns_provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(OUT / "learned_patterns_15min.csv")


if __name__ == "__main__":
    main()
