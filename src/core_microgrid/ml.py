from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from .simulation import FEATURES, TARGETS, Scenario, generate_cases, scenario_features


def _augment(x: np.ndarray) -> np.ndarray:
    """Add deterministic physics-informed features while retaining the declared raw inputs."""
    x = np.asarray(x, dtype=float)
    col = {name: x[:, i] for i, name in enumerate(FEATURES)}
    temp_mult = 1 + 0.012 * np.maximum(col["temperature_c"] - 24, 0) + 0.009 * np.maximum(16 - col["temperature_c"], 0)
    effective_load = col["daily_load_kwh"] * temp_mult * np.where(col["is_weekend"] > 0.5, col["weekend_factor"], 1.0)
    grid_limit = np.maximum(col["grid_limit_kw"], 1e-3)
    peak_proxy = effective_load / 24 * (1.2 + 0.62 * col["load_peak_factor"])
    pv_proxy = col["pv_capacity_kw"] * col["solar_factor"] * 7.3
    battery_available = col["battery_capacity_kwh"] * np.maximum(col["initial_soc"] - col["min_soc"], 0) * np.sqrt(col["roundtrip_efficiency"])
    derived = np.column_stack([
        effective_load, effective_load / grid_limit, peak_proxy, peak_proxy - grid_limit,
        np.maximum(peak_proxy - grid_limit, 0), pv_proxy, pv_proxy / np.maximum(effective_load, 1),
        battery_available, grid_limit * 24, effective_load - grid_limit * 24,
        col["pv_capacity_kw"] / grid_limit, col["battery_power_kw"] / grid_limit,
    ])
    return np.column_stack([x, derived])


def train_surrogate(cases: pd.DataFrame, output_path: Path, seed: int = 20261209, source: str = "synthetic_demo") -> dict[str, Any]:
    x = _augment(cases[FEATURES].to_numpy(float))
    y = cases[TARGETS].to_numpy(float)
    x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.20, random_state=seed)
    xs, ys = StandardScaler(), StandardScaler()
    x_train_s, y_train_s = xs.fit_transform(x_train), ys.fit_transform(y_train)
    model = MLPRegressor(hidden_layer_sizes=(96, 64, 32), activation="relu", solver="adam", alpha=2e-4,
                         learning_rate_init=0.002, max_iter=700, early_stopping=True, validation_fraction=0.15,
                         n_iter_no_change=28, random_state=seed)
    model.fit(x_train_s, y_train_s)
    pred = ys.inverse_transform(model.predict(xs.transform(x_test)))
    metrics: dict[str, dict[str, float]] = {}
    for i, target in enumerate(TARGETS):
        metrics[target] = {
            "mae": float(mean_absolute_error(y_test[:, i], pred[:, i])),
            "rmse": float(mean_squared_error(y_test[:, i], pred[:, i]) ** 0.5),
            "r2": float(r2_score(y_test[:, i], pred[:, i])),
        }
    metadata = {
        "version": "1.0.0", "created_at": datetime.now(timezone.utc).isoformat(), "source": source,
        "synthetic_demo": source.startswith("synthetic"), "training_rows": int(len(x_train)), "test_rows": int(len(x_test)),
        "features": FEATURES, "feature_transform": "raw_plus_12_physics_informed_derived_features_v1", "targets": TARGETS, "metrics": metrics, "random_seed": seed,
        "model": "sklearn.neural_network.MLPRegressor", "iterations": int(model.n_iter_),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "x_scaler": xs, "y_scaler": ys, "metadata": metadata}, output_path)
    output_path.with_suffix(".metrics.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return metadata


def load_surrogate(path: Path) -> dict[str, Any]:
    return joblib.load(path)


def predict(bundle: dict[str, Any], scenario: Scenario) -> dict[str, Any]:
    x = _augment(np.asarray([scenario_features(scenario)], dtype=float))
    raw = bundle["model"].predict(bundle["x_scaler"].transform(x))
    values = bundle["y_scaler"].inverse_transform(raw)[0]
    result = {name: float(values[i]) for i, name in enumerate(TARGETS)}
    result["renewable_fraction"] = float(np.clip(result["renewable_fraction"], 0, 1))
    result["unserved_energy_kwh"] = max(result["unserved_energy_kwh"], 0.0)
    result["result_source"] = "neural_network_surrogate_approximation"
    result["model_version"] = bundle["metadata"]["version"]
    return result


def generate_and_train(output_dir: Path, count: int = 6000, seed: int = 20261209, load_shape: np.ndarray | None = None, source: str = "synthetic_demo") -> dict[str, Any]:
    cases = generate_cases(count=count, seed=seed, load_shape=load_shape)
    output_dir.mkdir(parents=True, exist_ok=True)
    cases.to_csv(output_dir / "simulation_cases_SYNTHETIC_DEMO.csv", index=False)
    return train_surrogate(cases, output_dir / "surrogate.joblib", seed=seed, source=source)
