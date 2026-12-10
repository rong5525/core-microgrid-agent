from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core_microgrid.ml import generate_and_train
from core_microgrid.patterns import analyze_patterns


def synthetic_load(seed: int = 20261209) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-01", periods=24 * 240, freq="h")
    hour, dow = ts.hour.to_numpy(), ts.day_of_week.to_numpy()
    season = 18 + 11 * np.sin(2 * np.pi * (ts.day_of_year.to_numpy() - 170) / 365)
    temperature = season + 5 * np.sin(2 * np.pi * (hour - 14) / 24) + rng.normal(0, 1.3, len(ts))
    business = ((hour >= 8) & (hour <= 18)).astype(float) * np.where(dow < 5, 62, 23)
    morning = 38 * np.exp(-0.5 * ((hour - 8) / 2.0) ** 2)
    evening = 55 * np.exp(-0.5 * ((hour - 19) / 2.5) ** 2)
    weather = 2.1 * np.maximum(temperature - 24, 0) + 1.3 * np.maximum(15 - temperature, 0)
    ev_days = rng.random(240) < 0.28
    ev = np.array([48 if ev_days[i // 24] and h in (0, 1, 2, 3) else 0 for i, h in enumerate(hour)])
    load = 78 + business + morning + evening + weather + ev + rng.normal(0, 6, len(ts))
    anomalies = rng.choice(len(ts), 12, replace=False)
    load[anomalies] *= rng.uniform(1.7, 2.4, len(anomalies))
    return pd.DataFrame({"timestamp": ts, "load_kw": np.maximum(load, 10), "temperature_c": temperature, "data_source": "SYNTHETIC_DEMO_NOT_MEASURED"})


def main() -> None:
    (ROOT / "data/templates").mkdir(parents=True, exist_ok=True)
    (ROOT / "artifacts").mkdir(parents=True, exist_ok=True)
    demo = synthetic_load()
    csv_path = ROOT / "data/templates/USER_LOAD_SYNTHETIC_DEMO.csv"
    xlsx_path = ROOT / "data/templates/USER_LOAD_SYNTHETIC_DEMO.xlsx"
    demo.to_csv(csv_path, index=False)
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        demo.to_excel(writer, index=False, sheet_name="Load_TimeSeries")
        pd.DataFrame({"field": ["NOTICE", "timestamp", "load_kw", "temperature_c"], "description": ["SYNTHETIC DEMO — not measured customer data", "hourly local timestamp", "synthetic average hourly demand", "synthetic ambient temperature"]}).to_excel(writer, index=False, sheet_name="README")
    profile = analyze_patterns(demo)
    profile["synthetic_demo"] = True
    (ROOT / "artifacts/demo_pattern_profile.json").write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    metrics = generate_and_train(ROOT / "artifacts", count=6000, seed=20261209, source="synthetic_demo_python_physics_simulation")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

