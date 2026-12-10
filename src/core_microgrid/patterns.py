from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


TIME_NAMES = ("timestamp", "datetime", "date_time", "time", "日期", "时间")
LOAD_NAMES = ("load_kw", "power_kw", "demand_kw", "consumption_kw", "load", "负荷", "用电")
TEMP_NAMES = ("temperature_c", "temp_c", "temperature", "temp", "温度")


def _pick(columns: list[str], choices: tuple[str, ...]) -> str | None:
    lower = {str(c).strip().lower(): c for c in columns}
    for name in choices:
        if name in lower:
            return lower[name]
    for c in columns:
        if any(name in str(c).strip().lower() for name in choices):
            return c
    return None


def read_timeseries(path: str) -> pd.DataFrame:
    frame = pd.read_excel(path) if str(path).lower().endswith((".xlsx", ".xls")) else pd.read_csv(path)
    tcol, lcol, tempcol = _pick(list(frame.columns), TIME_NAMES), _pick(list(frame.columns), LOAD_NAMES), _pick(list(frame.columns), TEMP_NAMES)
    if not tcol or not lcol:
        raise ValueError("Upload must contain timestamp and load_kw columns (common English/Chinese aliases are accepted).")
    clean = pd.DataFrame({"timestamp": pd.to_datetime(frame[tcol], errors="coerce"), "load_kw": pd.to_numeric(frame[lcol], errors="coerce")})
    if tempcol:
        clean["temperature_c"] = pd.to_numeric(frame[tempcol], errors="coerce")
    clean = clean.dropna(subset=["timestamp", "load_kw"]).sort_values("timestamp").drop_duplicates("timestamp")
    if len(clean) < 48:
        raise ValueError("At least 48 valid time-series rows are required.")
    return clean


def analyze_patterns(df: pd.DataFrame) -> dict[str, Any]:
    x = df.copy()
    x["hour"] = x.timestamp.dt.hour
    x["weekday"] = x.timestamp.dt.day_of_week
    x["date"] = x.timestamp.dt.date
    weekday = x[x.weekday < 5]
    weekend = x[x.weekday >= 5]
    hourly = x.groupby("hour").load_kw.mean().reindex(range(24)).interpolate().bfill().ffill()
    daily = x.groupby("date").load_kw.agg(["mean", "max", "min", "sum"])
    base = float(x.load_kw.quantile(0.10))
    peak = float(x.load_kw.max())
    threshold = float(hourly.quantile(0.75))
    peak_hours = [int(h) for h, v in hourly.items() if v >= threshold]
    load_factor = float(x.load_kw.mean() / max(peak, 1e-9))
    weekday_mean = float(weekday.load_kw.mean()) if len(weekday) else None
    weekend_mean = float(weekend.load_kw.mean()) if len(weekend) else None
    weekend_delta = None if not weekday_mean or weekend_mean is None else float((weekend_mean / weekday_mean - 1) * 100)
    temp_sensitivity = None
    if "temperature_c" in x and x.temperature_c.notna().sum() >= 48:
        valid = x.dropna(subset=["temperature_c"])
        hot = np.maximum(valid.temperature_c.to_numpy() - 24.0, 0.0)
        cold = np.maximum(16.0 - valid.temperature_c.to_numpy(), 0.0)
        design = np.column_stack([np.ones(len(valid)), hot, cold])
        coef = np.linalg.lstsq(design, valid.load_kw.to_numpy(), rcond=None)[0]
        temp_sensitivity = {"hot_kw_per_c": float(coef[1]), "cold_kw_per_c": float(coef[2]), "method": "piecewise_OLS_16C_24C"}
    night = x[x.hour.isin([0, 1, 2, 3, 4])]
    night_profile = night.groupby("date").load_kw.mean()
    ev_threshold = base + max(0.15 * (peak - base), float(x.load_kw.std() * 0.45))
    ev_dates = [str(d) for d, v in night_profile.items() if v > ev_threshold]
    median = x.load_kw.median()
    mad = float(np.median(np.abs(x.load_kw - median)))
    z = np.abs(x.load_kw - median) / max(1.4826 * mad, 1e-6)
    anomalies = x.loc[z > 4.5, ["timestamp", "load_kw"]].nlargest(20, "load_kw")
    normalized_shape = (hourly / max(float(hourly.sum()), 1e-9)).tolist()
    return {
        "source": "uploaded_or_synthetic_time_series_deterministic_analysis_v1",
        "rows": int(len(x)), "start": x.timestamp.min().isoformat(), "end": x.timestamp.max().isoformat(),
        "base_load_kw": base, "peak_load_kw": peak, "peak_hours": peak_hours, "load_factor": load_factor,
        "weekday_mean_kw": weekday_mean, "weekend_mean_kw": weekend_mean, "weekend_difference_percent": weekend_delta,
        "temperature_sensitivity": temp_sensitivity,
        "ev_or_night_charging": {"detected": bool(ev_dates), "candidate_days": len(ev_dates), "examples": ev_dates[:10], "heuristic_threshold_kw": float(ev_threshold)},
        "anomaly_periods": [{"timestamp": r.timestamp.isoformat(), "load_kw": float(r.load_kw)} for r in anomalies.itertuples()],
        "daily_energy_mean_kwh_assuming_hourly": float(daily["sum"].mean()),
        "normalized_hourly_shape": normalized_shape,
        "limitations": "Patterns are statistical indicators, not appliance-level identification. EV detection is heuristic.",
    }

