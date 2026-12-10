from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import mean_absolute_error, r2_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "research" / "public_data" / "raw"
PROCESSED = ROOT / "research" / "public_data" / "processed"
FIGURES = ROOT / "reports" / "figures"
REPORTS = ROOT / "reports"
SEED = 20261210
COLORS = ["#0B3954", "#087E8B", "#5BC0BE", "#F4D35E", "#EE964B", "#C44536"]


def configure_plotting() -> None:
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 220,
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "axes.grid": True,
        "grid.alpha": 0.18,
        "legend.frameon": False,
    })


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _profile_row(dataset: str, home_id: str, profile_kw: np.ndarray, daily_kwh: float,
                 weekend_ratio: float, pv_ratio: float = np.nan) -> dict[str, float | str]:
    p = np.maximum(np.asarray(profile_kw, dtype=float), 0.0)
    norm = p / max(p.sum(), 1e-12)
    peak_hour = int(np.argmax(p))
    peak_kw = float(np.max(p))
    base_kw = float(np.quantile(p, 0.10))
    return {
        "dataset": dataset,
        "home_id": home_id,
        "daily_energy_kwh": float(daily_kwh),
        "base_load_kw": base_kw,
        "peak_load_kw": peak_kw,
        "peak_hour": peak_hour,
        "load_factor": float(np.mean(p) / max(peak_kw, 1e-9)),
        "morning_share": float(norm[6:10].sum()),
        "daytime_share": float(norm[10:17].sum()),
        "evening_share": float(norm[17:22].sum()),
        "night_share": float(np.r_[norm[:6], norm[22:]].sum()),
        "weekend_weekday_ratio": float(weekend_ratio),
        "pv_to_load_ratio": float(pv_ratio),
        **{f"h{h:02d}_kw": float(p[h]) for h in range(24)},
        **{f"h{h:02d}_share": float(norm[h]) for h in range(24)},
    }


def load_london(max_homes: int = 512) -> tuple[pd.DataFrame, dict[str, object]]:
    path = RAW / "london" / "LCL_2013.csv"
    columns = list(pd.read_csv(path, nrows=0).columns)
    time_col = columns[0]
    count = min(max_homes, len(columns) - 1)
    chosen_idx = np.linspace(1, len(columns) - 1, count, dtype=int)
    homes = [columns[i] for i in sorted(set(chosen_idx))]
    frame = pd.read_csv(path, usecols=[time_col, *homes])
    timestamp = pd.to_datetime(frame[time_col], errors="coerce")
    values = frame[homes].apply(pd.to_numeric, errors="coerce")
    valid = timestamp.notna()
    timestamp, values = timestamp.loc[valid], values.loc[valid]
    hour = timestamp.dt.hour
    date = timestamp.dt.date
    weekend = timestamp.dt.dayofweek >= 5
    hourly_kw = values.groupby(hour).mean().reindex(range(24)).interpolate() * 2.0
    daily = values.groupby(date).sum(min_count=36)
    weekend_daily = values.loc[weekend].groupby(timestamp.loc[weekend].dt.date).sum(min_count=36).mean()
    weekday_daily = values.loc[~weekend].groupby(timestamp.loc[~weekend].dt.date).sum(min_count=36).mean()
    ratios = weekend_daily / weekday_daily.replace(0, np.nan)
    rows = []
    for home in homes:
        rows.append(_profile_row("London_LCL", str(home), hourly_kw[home].to_numpy(),
                                 float(daily[home].mean()), float(ratios.get(home, np.nan))))
    meta = {"population_homes": len(columns) - 1, "analyzed_homes": len(homes),
            "resolution": "30 min", "period": "2013", "measured": True}
    return pd.DataFrame(rows), meta


def load_ausgrid() -> tuple[pd.DataFrame, dict[str, object], pd.DataFrame]:
    path = RAW / "ausgrid" / "Solar home 2012-2013.csv"
    frame = pd.read_csv(path, skiprows=1, low_memory=False)
    frame["date"] = pd.to_datetime(frame["date"], dayfirst=True, errors="coerce")
    metadata = {"Customer", "Generator Capacity", "Postcode", "Consumption Category", "date", "Row Quality"}
    slots = [c for c in frame.columns if c not in metadata]
    for c in slots:
        frame[c] = pd.to_numeric(frame[c], errors="coerce")
    load = frame[frame["Consumption Category"].eq("GC")].copy()
    pv = frame[frame["Consumption Category"].eq("GG")].copy()
    rows = []
    mean_pv_profiles = []
    for customer, group in load.groupby("Customer", sort=True):
        daily_kwh = group[slots].sum(axis=1, min_count=36)
        weekdays = group["date"].dt.dayofweek < 5
        wd = float(daily_kwh[weekdays].mean())
        we = float(daily_kwh[~weekdays].mean())
        half = group[slots].mean(axis=0)
        by_hour = pd.Series({h: np.nanmean([half[c] for c in slots if int(c.split(":")[0]) == h]) * 2.0 for h in range(24)})
        pvg = pv[pv["Customer"].eq(customer)]
        pv_daily = float(pvg[slots].sum(axis=1, min_count=36).mean()) if len(pvg) else np.nan
        rows.append(_profile_row("Ausgrid_PV", str(customer), by_hour.to_numpy(),
                                 float(daily_kwh.mean()), we / wd if wd else np.nan,
                                 pv_daily / max(float(daily_kwh.mean()), 1e-9)))
        if len(pvg):
            pv_half = pvg[slots].mean(axis=0)
            pv_hour = [np.nanmean([pv_half[c] for c in slots if int(c.split(":")[0]) == h]) * 2.0 for h in range(24)]
            mean_pv_profiles.append(pv_hour)
    pv_profile = pd.DataFrame(mean_pv_profiles).mean(axis=0).to_frame("mean_pv_kw")
    pv_profile.index.name = "hour"
    meta = {"population_homes": int(load["Customer"].nunique()), "analyzed_homes": int(load["Customer"].nunique()),
            "resolution": "30 min", "period": "2012-07 to 2013-06", "measured": True,
            "includes_gross_pv": True}
    return pd.DataFrame(rows), meta, pv_profile


def load_open_meteo() -> pd.DataFrame:
    path = RAW / "weather" / "paris_2006_2010_hourly.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith("time,"))
    weather = pd.read_csv(path, skiprows=header)
    weather["timestamp"] = pd.to_datetime(weather["time"], errors="coerce")
    temp_col = next(c for c in weather.columns if c.startswith("temperature_2m"))
    return weather[["timestamp", temp_col]].rename(columns={temp_col: "temperature_c"}).dropna()


def load_uci() -> tuple[pd.DataFrame, dict[str, object], pd.DataFrame, dict[str, float]]:
    path = RAW / "uci" / "household_power_consumption.txt"
    frame = pd.read_csv(path, sep=";", na_values="?", low_memory=False)
    frame["timestamp"] = pd.to_datetime(frame["Date"] + " " + frame["Time"], dayfirst=True, errors="coerce")
    frame["load_kw"] = pd.to_numeric(frame["Global_active_power"], errors="coerce")
    hourly = frame.dropna(subset=["timestamp", "load_kw"]).set_index("timestamp")["load_kw"].resample("h").mean().dropna()
    profile = hourly.groupby(hourly.index.hour).mean().reindex(range(24)).interpolate().to_numpy()
    daily = hourly.resample("D").sum(min_count=18).dropna()
    wd = float(daily[daily.index.dayofweek < 5].mean())
    we = float(daily[daily.index.dayofweek >= 5].mean())
    row = _profile_row("UCI_France", "household_1", profile, float(daily.mean()), we / wd)
    # Piecewise temperature sensitivity, controlling for hour and weekend with a linear model.
    weather = load_open_meteo().set_index("timestamp")
    joined = hourly.to_frame("load_kw").join(weather, how="inner")
    hot = np.maximum(joined.temperature_c.to_numpy() - 24.0, 0.0)
    cold = np.maximum(16.0 - joined.temperature_c.to_numpy(), 0.0)
    hour = joined.index.hour.to_numpy()
    X = np.column_stack([np.ones(len(joined)), hot, cold, np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24), joined.index.dayofweek >= 5])
    coef = np.linalg.lstsq(X, joined.load_kw.to_numpy(), rcond=None)[0]
    temp = {"hot_kw_per_c": float(coef[1]), "cold_kw_per_c": float(coef[2]), "rows": int(len(joined)),
            "method": "piecewise OLS at 16C/24C with hour and weekend controls"}
    rolling = daily.rolling(31, center=True, min_periods=10).median()
    mad = (daily - rolling).abs().rolling(31, center=True, min_periods=10).median()
    score = (daily - rolling).abs() / (1.4826 * mad.replace(0, np.nan))
    anomalies = pd.DataFrame({"daily_kwh": daily, "robust_score": score}).nlargest(12, "robust_score").reset_index()
    anomalies["timestamp"] = anomalies["timestamp"].dt.strftime("%Y-%m-%d")
    meta = {"population_homes": 1, "analyzed_homes": 1, "resolution": "1 min aggregated to hourly",
            "period": "2006-12 to 2010-11", "measured": True}
    return pd.DataFrame([row]), meta, anomalies, temp


def train_autoencoder(features: pd.DataFrame) -> tuple[dict[str, object], np.ndarray, pd.DataFrame]:
    shape_cols = [f"h{h:02d}_share" for h in range(24)]
    X = features[shape_cols].to_numpy(float)
    # UCI contributes one long-duration household, so dataset-stratified splitting is
    # mathematically impossible. The fixed seed keeps the household-level split reproducible.
    idx_train, idx_test = train_test_split(np.arange(len(X)), test_size=0.20, random_state=SEED)
    scaler = StandardScaler()
    X_train = scaler.fit_transform(X[idx_train])
    X_test = scaler.transform(X[idx_test])
    model = MLPRegressor(hidden_layer_sizes=(18, 6, 18), activation="relu", alpha=2e-4,
                         learning_rate_init=0.0015, max_iter=800, early_stopping=True,
                         validation_fraction=0.15, n_iter_no_change=35, random_state=SEED)
    model.fit(X_train, X_train)
    pred = scaler.inverse_transform(model.predict(X_test))
    latent_1 = np.maximum(0.0, scaler.transform(X) @ model.coefs_[0] + model.intercepts_[0])
    latent = np.maximum(0.0, latent_1 @ model.coefs_[1] + model.intercepts_[1])
    # The single UCI home is retained as a long-duration temperature/anomaly case study,
    # but it is not a population from which community archetypes can be inferred.
    community_population = ~features["dataset"].eq("UCI_France").to_numpy()
    # Remove extremely sparse/spiky average profiles from archetype fitting; retain
    # them in the feature export as anomaly candidates with archetype=0.
    community = community_population & (X.max(axis=1) < 0.12) & (features["load_factor"].to_numpy() > 0.20)
    scores = []
    for k in range(2, 7):
        labels = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(latent[community])
        scores.append((k, float(silhouette_score(latent[community], labels))))
    unconstrained_best_k = max(scores, key=lambda z: z[1])[0]
    # Four candidate archetypes are retained for proposal interpretation. This is an
    # explicit interpretability constraint, and the unconstrained optimum is reported.
    best_k = 4
    clusterer = KMeans(n_clusters=best_k, n_init=20, random_state=SEED).fit(latent[community])
    features = features.copy()
    features["archetype"] = 0
    features.loc[community, "archetype"] = clusterer.labels_ + 1
    metrics = {
        "model": "sklearn MLPRegressor autoencoder (24-18-6-18-24)",
        "seed": SEED,
        "training_homes": int(len(idx_train)), "test_homes": int(len(idx_test)),
        "test_mae_normalized_shape": float(mean_absolute_error(X[idx_test], pred)),
        "test_r2_normalized_shape": float(r2_score(X[idx_test], pred)),
        "iterations": int(model.n_iter_), "latent_dimensions": 6,
        "clustering_population": f"{int(community.sum())} QC-passed community households; {int((community_population & ~community).sum())} spiky profiles and the UCI single-home case study excluded from archetype fitting",
        "unconstrained_best_clusters": int(unconstrained_best_k),
        "selection_rule": "K=4 interpretability-constrained candidate atlas after explicit shape-QC; unconstrained silhouette optimum also reported",
        "selected_clusters": int(best_k), "silhouette_by_k": {str(k): v for k, v in scores},
        "selected_silhouette": float(dict(scores)[best_k]),
    }
    bundle = {"model": model, "scaler": scaler, "clusterer": clusterer, "metadata": metrics,
              "shape_columns": shape_cols}
    joblib.dump(bundle, PROCESSED / "load_pattern_autoencoder.joblib")
    return metrics, latent, features


def savefig(number: int, slug: str) -> Path:
    path = FIGURES / f"Fig{number:02d}_{slug}.png"
    plt.tight_layout()
    plt.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close()
    return path


def make_figures(features: pd.DataFrame, latent: np.ndarray, metas: dict[str, object],
                 pv_profile: pd.DataFrame, anomalies: pd.DataFrame, temp: dict[str, float],
                 metrics: dict[str, object]) -> list[dict[str, object]]:
    manifest: list[dict[str, object]] = []
    hours = np.arange(24)
    datasets = list(features.dataset.unique())
    # 1: data scope
    plt.figure(figsize=(9.5, 5.5))
    counts = features.groupby("dataset").size().reindex(datasets)
    bars = plt.bar(counts.index, counts.values, color=COLORS[:len(counts)])
    plt.title("Public measured-data scope used in neural load profiling")
    plt.ylabel("Households analyzed")
    for b, v in zip(bars, counts.values):
        plt.text(b.get_x() + b.get_width()/2, v + max(counts)*0.015, f"{v:,}", ha="center", weight="bold")
    plt.xticks(rotation=8)
    manifest.append({"number": 1, "file": str(savefig(1, "public_dataset_scope").relative_to(ROOT)),
                     "title_en": "Public measured-data scope", "title_zh": "公开实测数据范围"})
    # 2: dataset profiles
    plt.figure(figsize=(10, 5.6))
    for i, dataset in enumerate(datasets):
        p = features.loc[features.dataset.eq(dataset), [f"h{h:02d}_share" for h in hours]].mean().to_numpy()
        plt.plot(hours, p * 100, lw=2.7, marker="o", ms=3.5, color=COLORS[i], label=dataset)
    plt.title("Mean normalized daily load shape by dataset")
    plt.xlabel("Hour of day")
    plt.ylabel("Share of daily energy per hour (%)")
    plt.xticks(range(0, 24, 2)); plt.legend()
    manifest.append({"number": 2, "file": str(savefig(2, "dataset_mean_profiles").relative_to(ROOT)),
                     "title_en": "Cross-dataset mean daily profiles", "title_zh": "跨数据集平均日负荷曲线"})
    # 3: neural embedding
    emb = PCA(n_components=2, random_state=SEED).fit_transform(latent)
    plt.figure(figsize=(9, 6.2))
    for i, dataset in enumerate(datasets):
        m = features.dataset.eq(dataset).to_numpy()
        plt.scatter(emb[m, 0], emb[m, 1], s=22, alpha=.68, label=dataset, color=COLORS[i])
    plt.title("Neural autoencoder embedding of household load shapes")
    plt.xlabel("Latent PC1"); plt.ylabel("Latent PC2"); plt.legend()
    manifest.append({"number": 3, "file": str(savefig(3, "neural_embedding").relative_to(ROOT)),
                     "title_en": "Neural load-shape embedding", "title_zh": "神经网络负荷形态嵌入"})
    # 4: archetype profiles
    plt.figure(figsize=(10, 5.7))
    for a in sorted(x for x in features.archetype.unique() if x > 0):
        p = features.loc[features.archetype.eq(a), [f"h{h:02d}_share" for h in hours]].mean().to_numpy()
        plt.plot(hours, p * 100, lw=2.5, label=f"Archetype {a} (n={sum(features.archetype.eq(a))})")
    plt.title("Learned household load archetypes")
    plt.xlabel("Hour of day"); plt.ylabel("Share of daily energy per hour (%)")
    plt.xticks(range(0, 24, 2)); plt.legend(ncol=2)
    manifest.append({"number": 4, "file": str(savefig(4, "learned_archetypes").relative_to(ROOT)),
                     "title_en": "Learned load archetypes", "title_zh": "学习得到的用电习惯类型"})
    # 5: heatmap ordered by cluster
    ordered = features[features.archetype.gt(0)].sort_values(["archetype", "peak_hour"])
    mat = ordered[[f"h{h:02d}_share" for h in hours]].to_numpy() * 100
    plt.figure(figsize=(10, 7.3))
    cmap = LinearSegmentedColormap.from_list("core", ["#F6FBFC", "#5BC0BE", "#0B3954"])
    plt.imshow(mat, aspect="auto", cmap=cmap, interpolation="nearest")
    plt.colorbar(label="Hourly share (%)")
    plt.title("Household-day shape atlas ordered by learned archetype")
    plt.xlabel("Hour of day"); plt.ylabel("Households")
    plt.xticks(range(0, 24, 2), range(0, 24, 2))
    manifest.append({"number": 5, "file": str(savefig(5, "load_shape_heatmap").relative_to(ROOT)),
                     "title_en": "Household load-shape atlas", "title_zh": "家庭负荷形态图谱"})
    # 6: radar-like polar comparison
    radar_cols = ["load_factor", "morning_share", "daytime_share", "evening_share", "night_share"]
    labels = ["Load factor", "Morning", "Daytime", "Evening", "Night"]
    summary = features[features.archetype.gt(0)].groupby("archetype")[radar_cols].mean()
    scaled = (summary - summary.min()) / (summary.max() - summary.min()).replace(0, 1)
    theta = np.linspace(0, 2*np.pi, len(labels), endpoint=False)
    fig, ax = plt.subplots(figsize=(8, 7), subplot_kw={"projection": "polar"})
    for a, row in scaled.iterrows():
        vals = np.r_[row.to_numpy(), row.iloc[0]]; ang = np.r_[theta, theta[0]]
        ax.plot(ang, vals, lw=2, label=f"Archetype {a}"); ax.fill(ang, vals, alpha=.06)
    ax.set_xticks(theta, labels); ax.set_ylim(0, 1); ax.set_title("Relative behavioral signature by archetype", pad=24); ax.legend(loc="upper right", bbox_to_anchor=(1.3, 1.15))
    manifest.append({"number": 6, "file": str(savefig(6, "archetype_radar").relative_to(ROOT)),
                     "title_en": "Archetype behavioral signatures", "title_zh": "各类用户行为特征雷达图"})
    # 7: peak hours
    plt.figure(figsize=(10, 5.5))
    bins = np.arange(-.5, 24.5, 1)
    for i, dataset in enumerate(datasets):
        plt.hist(features.loc[features.dataset.eq(dataset), "peak_hour"], bins=bins, alpha=.45,
                 color=COLORS[i], label=dataset)
    plt.title("Distribution of household peak-load hour")
    plt.xlabel("Peak hour"); plt.ylabel("Households"); plt.xticks(range(0, 24, 2)); plt.legend()
    manifest.append({"number": 7, "file": str(savefig(7, "peak_hour_distribution").relative_to(ROOT)),
                     "title_en": "Peak-hour distribution", "title_zh": "峰值时段分布"})
    # 8: weekday/weekend
    plt.figure(figsize=(9.5, 5.5))
    box = [features.loc[features.dataset.eq(d), "weekend_weekday_ratio"].dropna() for d in datasets]
    plt.boxplot(box, tick_labels=datasets, patch_artist=True, boxprops={"facecolor": "#BFE7E5"}, medianprops={"color": "#C44536", "linewidth": 2})
    plt.axhline(1, color="#555", ls="--", lw=1)
    plt.title("Weekend-to-weekday daily energy ratio")
    plt.ylabel("Weekend / weekday energy")
    manifest.append({"number": 8, "file": str(savefig(8, "weekday_weekend_ratio").relative_to(ROOT)),
                     "title_en": "Weekday/weekend contrast", "title_zh": "工作日与周末差异"})
    # 9: energy vs load factor
    plt.figure(figsize=(9.5, 6))
    for i, d in enumerate(datasets):
        sub = features[features.dataset.eq(d)]
        plt.scatter(sub.daily_energy_kwh, sub.load_factor, s=24, alpha=.55, color=COLORS[i], label=d)
    plt.xscale("log"); plt.title("Daily energy versus load factor"); plt.xlabel("Mean daily energy (kWh, log scale)"); plt.ylabel("Load factor"); plt.legend()
    manifest.append({"number": 9, "file": str(savefig(9, "energy_load_factor").relative_to(ROOT)),
                     "title_en": "Energy and load factor", "title_zh": "日用电量与负荷率"})
    # 10: night-charging signature
    threshold = float(features.night_share.quantile(.85))
    flags = features.assign(night_signature=features.night_share >= threshold).groupby("dataset").night_signature.mean() * 100
    plt.figure(figsize=(9.5, 5.4))
    bars = plt.bar(flags.index, flags.values, color=COLORS[:len(flags)])
    plt.title("Night-load signature rate (screening indicator, not EV identification)")
    plt.ylabel("Households above 85th-percentile night share (%)")
    for b, v in zip(bars, flags.values): plt.text(b.get_x()+b.get_width()/2, v+.4, f"{v:.1f}%", ha="center", weight="bold")
    manifest.append({"number": 10, "file": str(savefig(10, "night_load_signature").relative_to(ROOT)),
                     "title_en": "Night-load / EV-like signature", "title_zh": "夜间充电／类 EV 特征（筛查）"})
    # 11: temperature response from measured UCI + Open-Meteo
    temps = np.arange(-5, 36)
    response = temp["cold_kw_per_c"] * np.maximum(16-temps, 0) + temp["hot_kw_per_c"] * np.maximum(temps-24, 0)
    plt.figure(figsize=(9.5, 5.4)); plt.plot(temps, response, lw=3, color="#087E8B")
    plt.axvspan(16, 24, color="#5BC0BE", alpha=.14, label="Neutral band 16–24°C")
    plt.title("Estimated temperature-response shape (UCI household)")
    plt.axhline(0, color="#555", lw=1, ls="--")
    plt.xlabel("Outdoor temperature (°C)"); plt.ylabel("Estimated load change vs neutral band (kW)"); plt.legend()
    manifest.append({"number": 11, "file": str(savefig(11, "temperature_response").relative_to(ROOT)),
                     "title_en": "Temperature sensitivity", "title_zh": "温度敏感性"})
    # 12: anomaly days
    plt.figure(figsize=(10, 5.6)); x = np.arange(len(anomalies))
    plt.bar(x, anomalies.daily_kwh, color="#EE964B")
    plt.xticks(x, anomalies.timestamp, rotation=50, ha="right"); plt.ylabel("Daily energy (kWh)")
    plt.title("Highest robust anomaly-score days in the UCI household")
    manifest.append({"number": 12, "file": str(savefig(12, "anomaly_days").relative_to(ROOT)),
                     "title_en": "Anomalous consumption days", "title_zh": "异常用电日期"})
    return manifest


def build_archetype_summary(features: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for archetype, g in features[features.archetype.gt(0)].groupby("archetype"):
        peak = int(g.peak_hour.mode().iloc[0])
        night, load_factor = float(g.night_share.mean()), float(g.load_factor.mean())
        if night > 0.35:
            en, zh = "overnight-heavy / charging-like", "夜间高负荷／充电型"
        elif load_factor > 0.62:
            en, zh = "high-load-factor steady", "高负荷率平稳型"
        elif load_factor < 0.52:
            en, zh = "sharp evening peak", "尖锐晚峰型"
        else:
            en, zh = "balanced evening shoulder", "平衡晚峰型"
        rows.append({"archetype": int(archetype), "label_en": en, "label_zh": zh,
                     "households": int(len(g)), "share_percent": float(len(g)/len(features)*100),
                     "median_daily_kwh": float(g.daily_energy_kwh.median()), "typical_peak_hour": peak,
                     "mean_load_factor": float(g.load_factor.mean()),
                     "mean_weekend_weekday_ratio": float(g.weekend_weekday_ratio.mean()),
                     "mean_night_share": float(g.night_share.mean())})
    return pd.DataFrame(rows)


def main() -> None:
    configure_plotting(); PROCESSED.mkdir(parents=True, exist_ok=True); FIGURES.mkdir(parents=True, exist_ok=True); REPORTS.mkdir(parents=True, exist_ok=True)
    london, london_meta = load_london()
    ausgrid, ausgrid_meta, pv_profile = load_ausgrid()
    uci, uci_meta, anomalies, temp = load_uci()
    features = pd.concat([london, ausgrid, uci], ignore_index=True)
    metrics, latent, features = train_autoencoder(features)
    archetypes = build_archetype_summary(features)
    features.to_csv(PROCESSED / "household_features.csv", index=False)
    archetypes.to_csv(PROCESSED / "load_archetypes_bilingual.csv", index=False)
    anomalies.to_csv(PROCESSED / "uci_anomaly_days.csv", index=False)
    pv_profile.to_csv(PROCESSED / "ausgrid_mean_pv_profile.csv")
    manifest = make_figures(features, latent, {"London": london_meta, "Ausgrid": ausgrid_meta, "UCI": uci_meta}, pv_profile, anomalies, temp, metrics)
    sources = {
        "created_at": pd.Timestamp.utcnow().isoformat(),
        "datasets": {
            "London_LCL": {**london_meta, "doi": "10.4121/fbbe775b-48d8-469f-a39b-b64488bfd6fd.v1", "license": "CC BY 4.0", "sha256": sha256(RAW / "london" / "LCL_2013_kWh.csv.zip")},
            "Ausgrid_PV": {**ausgrid_meta, "source": "Ausgrid Solar Home Electricity Data", "license": "public research dataset; see included notes", "sha256": sha256(RAW / "ausgrid" / "Ausgrid_solar_home_data.zip")},
            "UCI_France": {**uci_meta, "doi": "10.24432/C58K54", "license": "CC BY 4.0", "sha256": sha256(RAW / "uci" / "household_power_consumption.zip")},
            "OpenMeteo": {"source": "Open-Meteo Historical Weather API", "used_for": "UCI temperature sensitivity", "rows": temp["rows"]},
            "REFIT": {"status": "discovered_not_used", "reason": "official direct download returned HTTP 403 in this run", "doi": "10.1038/sdata.2016.122"},
        },
        "sampling_note": "London uses a deterministic evenly spaced sample of 512 of 4,443 columns; Ausgrid uses all 300 homes; UCI uses its single measured household.",
        "privacy": "Only anonymous public identifiers and aggregate statistics are processed; raw data are excluded from Git.",
    }
    (PROCESSED / "source_manifest.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    (PROCESSED / "pattern_model_metrics.json").write_text(json.dumps({"metrics": metrics, "temperature": temp}, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS / "figure_manifest_patterns.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"households": len(features), "archetypes": len(archetypes), "metrics": metrics,
                      "figures": len(manifest), "temperature": temp}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
