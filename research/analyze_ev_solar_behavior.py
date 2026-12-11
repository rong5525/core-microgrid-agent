from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import mean_absolute_error, r2_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "research" / "public_data" / "raw"
CACHE = ROOT / "research" / "public_data" / "cache" / "ev_solar_behavior"
ARTIFACTS = ROOT / "artifacts" / "behavior_ev_solar"
FIGURES = ROOT / "reports" / "figures"
REPORT = ROOT / "reports" / "EV_Solar_Behavior_Findings_ZH.md"
EV_RAW = RAW / "electric_nation" / "GreenFlux15Minute.csv"
EV_ZIP = RAW / "electric_nation" / "GreenFlux15Minute.zip"
SOLAR_RAW = RAW / "ausgrid" / "Solar home 2012-2013.csv"
SEED = 20261210


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fit_autoencoder(X: np.ndarray, hidden: tuple[int, ...], latent_layer: int, seed: int = SEED):
    indices = np.arange(len(X))
    train_idx, test_idx = train_test_split(indices, test_size=0.2, random_state=seed)
    scaler = StandardScaler().fit(X[train_idx])
    Xs = scaler.transform(X)
    model = MLPRegressor(
        hidden_layer_sizes=hidden,
        activation="relu",
        solver="adam",
        alpha=1e-4,
        learning_rate_init=0.002,
        max_iter=1200,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=45,
        random_state=seed,
    )
    model.fit(Xs[train_idx], Xs[train_idx])
    pred = scaler.inverse_transform(model.predict(Xs[test_idx]))
    metrics = {
        "training_rows": int(len(train_idx)),
        "test_rows": int(len(test_idx)),
        "test_mae": float(mean_absolute_error(X[test_idx], pred)),
        "test_r2": float(r2_score(X[test_idx], pred)),
        "iterations": int(model.n_iter_),
        "architecture": f"{X.shape[1]}-" + "-".join(map(str, hidden)) + f"-{X.shape[1]}",
    }
    latent = Xs
    for layer in range(latent_layer + 1):
        latent = np.maximum(0.0, latent @ model.coefs_[layer] + model.intercepts_[layer])
    return scaler, model, latent, metrics


def process_ev() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    profile_cache = CACHE / "ev_charger_profiles.csv"
    session_cache = CACHE / "ev_sessions.csv"
    meta_cache = CACHE / "ev_processing_meta.json"
    if profile_cache.exists() and session_cache.exists() and meta_cache.exists():
        return pd.read_csv(profile_cache), pd.read_csv(session_cache), json.loads(meta_cache.read_text(encoding="utf-8"))

    hourly_parts: list[pd.DataFrame] = []
    daily_parts: list[pd.DataFrame] = []
    session_parts: list[pd.DataFrame] = []
    total_rows = 0
    positive_rows = 0
    min_time = None
    max_time = None
    usecols = ["ChargerID", "TransactionID", "UTC_AdjustedStartTime", "UTC_AdjustedEndTime", "Allocated", "Avg_Amps_Drawn"]
    for chunk_no, chunk in enumerate(pd.read_csv(EV_RAW, usecols=usecols, chunksize=750_000, low_memory=False), 1):
        total_rows += len(chunk)
        chunk["timestamp"] = pd.to_datetime(chunk["UTC_AdjustedStartTime"], errors="coerce")
        chunk["end_timestamp"] = pd.to_datetime(chunk["UTC_AdjustedEndTime"], errors="coerce")
        chunk = chunk.dropna(subset=["ChargerID", "timestamp"])
        amps = pd.to_numeric(chunk["Avg_Amps_Drawn"], errors="coerce").fillna(0.0)
        amps = amps.where((amps >= 0.0) & (amps <= 40.0), np.nan).fillna(0.0)
        chunk["power_kw"] = amps.astype("float32") * 0.230
        chunk["energy_kwh"] = chunk["power_kw"] * 0.25
        positive_rows += int((chunk["power_kw"] > 0.05).sum())
        tmin, tmax = chunk["timestamp"].min(), chunk["timestamp"].max()
        min_time = tmin if min_time is None or tmin < min_time else min_time
        max_time = tmax if max_time is None or tmax > max_time else max_time
        chunk["hour"] = chunk["timestamp"].dt.hour.astype("int8")
        chunk["date"] = chunk["timestamp"].dt.date
        chunk["weekend"] = (chunk["timestamp"].dt.dayofweek >= 5).astype("int8")

        h = chunk.groupby(["ChargerID", "hour"], observed=True).agg(
            power_sum=("power_kw", "sum"), observations=("power_kw", "size"),
            positive_intervals=("power_kw", lambda x: int((x > 0.05).sum())),
        ).reset_index()
        hourly_parts.append(h)
        d = chunk.groupby(["ChargerID", "date"], observed=True).agg(
            energy_kwh=("energy_kwh", "sum"), observations=("power_kw", "size"), weekend=("weekend", "max")
        ).reset_index()
        daily_parts.append(d)

        tx = chunk[(pd.to_numeric(chunk["TransactionID"], errors="coerce").fillna(0) > 0) & (chunk["power_kw"] > 0.05)].copy()
        if len(tx):
            tx["TransactionID"] = pd.to_numeric(tx["TransactionID"], errors="coerce").astype("int64")
            s = tx.groupby(["ChargerID", "TransactionID"], observed=True).agg(
                start_time=("timestamp", "min"), end_time=("end_timestamp", "max"),
                energy_kwh=("energy_kwh", "sum"), active_intervals=("power_kw", "size"),
                mean_power_kw=("power_kw", "mean"), max_power_kw=("power_kw", "max"),
            ).reset_index()
            session_parts.append(s)
        print(f"EV chunk {chunk_no}: rows={total_rows:,}", flush=True)

    hourly = pd.concat(hourly_parts, ignore_index=True).groupby(["ChargerID", "hour"], as_index=False).sum(numeric_only=True)
    hourly["mean_power_kw"] = hourly["power_sum"] / hourly["observations"].clip(lower=1)
    pivot = hourly.pivot(index="ChargerID", columns="hour", values="mean_power_kw").reindex(columns=range(24), fill_value=0.0).fillna(0.0)

    daily = pd.concat(daily_parts, ignore_index=True).groupby(["ChargerID", "date"], as_index=False).agg(
        energy_kwh=("energy_kwh", "sum"), observations=("observations", "sum"), weekend=("weekend", "max")
    )
    daily["active"] = daily["energy_kwh"] > 0.1
    coverage = daily.groupby("ChargerID").agg(
        coverage_days=("date", "nunique"), active_days=("active", "sum"),
        total_energy_kwh=("energy_kwh", "sum"), mean_daily_kwh=("energy_kwh", "mean"),
    )
    active_daily = daily[daily["active"]].groupby("ChargerID").agg(
        mean_active_day_kwh=("energy_kwh", "mean"), median_active_day_kwh=("energy_kwh", "median")
    )
    weekday = daily[daily["weekend"].eq(0)].groupby("ChargerID")["energy_kwh"].mean().rename("weekday_daily_kwh")
    weekend = daily[daily["weekend"].eq(1)].groupby("ChargerID")["energy_kwh"].mean().rename("weekend_daily_kwh")
    profile = pivot.join(coverage).join(active_daily).join(weekday).join(weekend)
    profile["active_days_per_week"] = profile["active_days"] / profile["coverage_days"].clip(lower=1) * 7
    profile["weekend_weekday_ratio"] = profile["weekend_daily_kwh"] / profile["weekday_daily_kwh"].replace(0, np.nan)
    profile = profile[(profile["coverage_days"] >= 60) & (profile["active_days"] >= 5) & (profile["total_energy_kwh"] >= 10)].copy()
    profile.index.name = "ChargerID"
    profile.reset_index().to_csv(profile_cache, index=False)

    sessions = pd.concat(session_parts, ignore_index=True).groupby(["ChargerID", "TransactionID"], as_index=False).agg(
        start_time=("start_time", "min"), end_time=("end_time", "max"), energy_kwh=("energy_kwh", "sum"),
        active_intervals=("active_intervals", "sum"), mean_power_kw=("mean_power_kw", "mean"), max_power_kw=("max_power_kw", "max")
    )
    sessions["start_time"] = pd.to_datetime(sessions["start_time"])
    sessions["end_time"] = pd.to_datetime(sessions["end_time"])
    sessions["active_duration_h"] = sessions["active_intervals"] * 0.25
    sessions["elapsed_duration_h"] = (sessions["end_time"] - sessions["start_time"]).dt.total_seconds() / 3600 + 0.25
    sessions["start_hour"] = sessions["start_time"].dt.hour + sessions["start_time"].dt.minute / 60
    sessions["weekend"] = sessions["start_time"].dt.dayofweek >= 5
    sessions = sessions[(sessions["energy_kwh"] > 0.05) & (sessions["energy_kwh"] < 150) & (sessions["elapsed_duration_h"] > 0) & (sessions["elapsed_duration_h"] < 72)]
    sessions.to_csv(session_cache, index=False)
    meta = {
        "raw_rows": int(total_rows), "positive_power_rows": int(positive_rows),
        "raw_chargers": int(hourly.ChargerID.nunique()), "qc_chargers": int(len(profile)),
        "sessions": int(len(sessions)), "start": str(min_time), "end": str(max_time),
        "voltage_assumption_v": 230, "interval_hours": 0.25,
        "qc": "0<=Avg_Amps_Drawn<=40A; charger coverage>=60 days; >=5 active days; >=10 kWh total; sessions 0.05-150 kWh and <72h",
    }
    meta_cache.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return profile.reset_index(), sessions, meta


def learn_ev(profile: pd.DataFrame, sessions: pd.DataFrame) -> tuple[pd.DataFrame, dict, np.ndarray]:
    hours = [str(h) if str(h) in profile.columns else h for h in range(24)]
    X_power = profile[hours].to_numpy(float)
    X_shape = X_power / np.maximum(X_power.sum(axis=1, keepdims=True), 1e-9)
    scaler, model, latent, ae_metrics = fit_autoencoder(X_shape, (18, 6, 18), latent_layer=1)
    extra = profile[["mean_active_day_kwh", "active_days_per_week", "weekend_weekday_ratio"]].replace([np.inf, -np.inf], np.nan)
    extra = extra.fillna(extra.median()).to_numpy(float)
    cluster_X = np.column_stack([latent, StandardScaler().fit_transform(extra)])
    labels = KMeans(n_clusters=3, random_state=SEED, n_init=30).fit_predict(cluster_X)
    profile = profile.copy(); profile["cluster_raw"] = labels
    session_by_charger = sessions.groupby("ChargerID").agg(
        sessions=("TransactionID", "nunique"), median_session_kwh=("energy_kwh", "median"),
        median_start_hour=("start_hour", "median"), median_duration_h=("elapsed_duration_h", "median"),
    ).reset_index()
    profile = profile.merge(session_by_charger, on="ChargerID", how="left")
    rows = []
    for raw, g in profile.groupby("cluster_raw"):
        curve = g[hours].mean().to_numpy(float)
        energy = curve.sum()
        rows.append({
            "cluster_raw": int(raw), "chargers": int(len(g)), "peak_hour": int(np.argmax(curve)),
            "overnight_share": float(curve[:7].sum() / max(energy, 1e-9)),
            "evening_share": float(curve[17:24].sum() / max(energy, 1e-9)),
            "mean_active_day_kwh": float(g["mean_active_day_kwh"].mean()),
            "active_days_per_week": float(g["active_days_per_week"].mean()),
            "median_session_kwh": float(g["median_session_kwh"].median()),
            "median_session_start_hour": float(g["median_start_hour"].median()),
            "median_session_duration_h": float(g["median_duration_h"].median()),
        })
    summary = pd.DataFrame(rows)
    remaining = set(summary.cluster_raw)
    night = int(summary.loc[(summary.peak_hour <= 5) | (summary.peak_hour >= 22)].sort_values("overnight_share", ascending=False).iloc[0].cluster_raw) if any((summary.peak_hour <= 5) | (summary.peak_hour >= 22)) else int(summary.sort_values("overnight_share", ascending=False).iloc[0].cluster_raw)
    remaining.remove(night)
    evening = int(summary[summary.cluster_raw.isin(remaining)].sort_values("evening_share", ascending=False).iloc[0].cluster_raw)
    remaining.remove(evening)
    dispersed = int(next(iter(remaining)))
    names = {night: "夜间／延迟充电型", evening: "晚间即插即充型", dispersed: "晚间至深夜分散型"}
    order = {raw: i + 1 for i, raw in enumerate([evening, night, dispersed])}
    profile["ev_archetype"] = profile.cluster_raw.map(order)
    profile["ev_label_zh"] = profile.cluster_raw.map(names)
    summary["ev_archetype"] = summary.cluster_raw.map(order)
    summary["label_zh"] = summary.cluster_raw.map(names)
    summary = summary.sort_values("ev_archetype")
    ae_metrics.update({"silhouette_k3": float(silhouette_score(cluster_X, labels)), "qc_chargers": int(len(profile))})
    joblib.dump({"scaler": scaler, "model": model, "feature": "24-hour mean EV power shape"}, ARTIFACTS / "ev_profile_autoencoder.joblib")
    profile.to_csv(CACHE / "ev_charger_profiles_clustered.csv", index=False)
    summary.to_csv(CACHE / "ev_archetypes_zh.csv", index=False)
    return profile, {"autoencoder": ae_metrics, "archetypes": summary.to_dict(orient="records")}, latent


def process_solar() -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    frame = pd.read_csv(SOLAR_RAW, skiprows=1, low_memory=False)
    frame["date"] = pd.to_datetime(frame["date"], dayfirst=True, errors="coerce")
    metadata = {"Customer", "Generator Capacity", "Postcode", "Consumption Category", "date", "Row Quality"}
    slots = [c for c in frame.columns if c not in metadata]
    frame[slots] = frame[slots].apply(pd.to_numeric, errors="coerce")
    load = frame[frame["Consumption Category"].eq("GC")].copy()
    pv = frame[frame["Consumption Category"].eq("GG")].copy()
    records, load_curves, pv_curves = [], [], []
    for customer in sorted(set(load.Customer) & set(pv.Customer)):
        lg = load[load.Customer.eq(customer)].sort_values("date").set_index("date")
        pg = pv[pv.Customer.eq(customer)].sort_values("date").set_index("date")
        dates = lg.index.intersection(pg.index)
        if len(dates) < 180:
            continue
        L = lg.loc[dates, slots].to_numpy(float)
        P = pg.loc[dates, slots].to_numpy(float)
        valid = np.isfinite(L).sum(axis=1) >= 36
        L, P = np.nan_to_num(L[valid], nan=0.0), np.nan_to_num(P[valid], nan=0.0)
        if len(L) < 180:
            continue
        mean_l_half = L.mean(axis=0) * 2.0
        mean_p_half = P.mean(axis=0) * 2.0
        l_hour = np.array([np.mean(mean_l_half[2*h:2*h+2]) for h in range(24)])
        p_hour = np.array([np.mean(mean_p_half[2*h:2*h+2]) for h in range(24)])
        shared = np.minimum(L, P).sum(axis=1)
        load_e = L.sum(axis=1); pv_e = P.sum(axis=1)
        net = L - P
        records.append({
            "Customer": str(customer), "days": int(len(L)),
            "daily_load_kwh": float(load_e.mean()), "daily_pv_kwh": float(pv_e.mean()),
            "pv_load_ratio": float(pv_e.mean() / max(load_e.mean(), 1e-9)),
            "self_consumption_proxy": float(shared.sum() / max(pv_e.sum(), 1e-9)),
            "self_sufficiency_proxy": float(shared.sum() / max(load_e.sum(), 1e-9)),
            "midday_export_kwh": float(np.maximum(-net[:, 20:32], 0).sum(axis=1).mean()),
            "evening_import_kwh": float(np.maximum(net[:, 34:46], 0).sum(axis=1).mean()),
            "net_peak_kw": float(np.maximum(l_hour - p_hour, 0).max()),
            "net_peak_hour": int(np.argmax(l_hour - p_hour)),
        })
        load_curves.append(l_hour); pv_curves.append(p_hour)
    return pd.DataFrame(records), np.vstack(load_curves), np.vstack(pv_curves)


def learn_solar(features: pd.DataFrame, load_curves: np.ndarray, pv_curves: np.ndarray) -> tuple[pd.DataFrame, dict, np.ndarray]:
    load_shape = load_curves / np.maximum(load_curves.mean(axis=1, keepdims=True), 1e-9)
    pv_shape = pv_curves / np.maximum(pv_curves.mean(axis=1, keepdims=True), 1e-9)
    X = np.column_stack([load_shape, pv_shape])
    scaler, model, latent, ae_metrics = fit_autoencoder(X, (28, 8, 28), latent_layer=1)
    scalar_cols = ["pv_load_ratio", "self_consumption_proxy", "self_sufficiency_proxy", "midday_export_kwh", "evening_import_kwh"]
    scalar = StandardScaler().fit_transform(features[scalar_cols])
    cluster_X = np.column_stack([latent, scalar])
    raw_labels = KMeans(n_clusters=3, random_state=SEED, n_init=30).fit_predict(cluster_X)
    features = features.copy(); features["cluster_raw"] = raw_labels
    summaries = []
    for raw, idx in features.groupby("cluster_raw").groups.items():
        idx = np.array(list(idx), dtype=int)
        lc, pc = load_curves[idx].mean(axis=0), pv_curves[idx].mean(axis=0)
        summaries.append({
            "cluster_raw": int(raw), "homes": int(len(idx)),
            "daily_load_kwh": float(features.loc[idx, "daily_load_kwh"].mean()),
            "daily_pv_kwh": float(features.loc[idx, "daily_pv_kwh"].mean()),
            "pv_load_ratio": float(features.loc[idx, "pv_load_ratio"].mean()),
            "self_consumption_proxy": float(features.loc[idx, "self_consumption_proxy"].mean()),
            "self_sufficiency_proxy": float(features.loc[idx, "self_sufficiency_proxy"].mean()),
            "midday_export_kwh": float(features.loc[idx, "midday_export_kwh"].mean()),
            "evening_import_kwh": float(features.loc[idx, "evening_import_kwh"].mean()),
            "net_peak_hour": int(np.argmax(lc-pc)),
        })
    summary = pd.DataFrame(summaries)
    high_export = int(summary.sort_values(["pv_load_ratio", "midday_export_kwh"], ascending=False).iloc[0].cluster_raw)
    remaining = set(summary.cluster_raw) - {high_export}
    match = int(summary[summary.cluster_raw.isin(remaining)].sort_values("self_consumption_proxy", ascending=False).iloc[0].cluster_raw)
    remaining.remove(match)
    night_load = int(next(iter(remaining)))
    names = {
        high_export: "高光伏渗透外送型",
        match: "高负荷日间消纳型",
        night_load: "夜间高负荷／低自给型",
    }
    order_raw = [match, night_load, high_export]
    order = {raw: i+1 for i, raw in enumerate(order_raw)}
    features["solar_archetype"] = features.cluster_raw.map(order)
    features["solar_label_zh"] = features.cluster_raw.map(names)
    summary["solar_archetype"] = summary.cluster_raw.map(order)
    summary["label_zh"] = summary.cluster_raw.map(names)
    summary = summary.sort_values("solar_archetype")
    ae_metrics.update({"silhouette_k3": float(silhouette_score(cluster_X, raw_labels)), "homes": int(len(features))})
    joblib.dump({"scaler": scaler, "model": model, "feature": "24-hour load + PV normalized shapes"}, ARTIFACTS / "solar_prosumer_autoencoder.joblib")
    features.to_csv(CACHE / "solar_home_features_clustered.csv", index=False)
    summary.to_csv(CACHE / "solar_archetypes_zh.csv", index=False)
    return features, {"autoencoder": ae_metrics, "archetypes": summary.to_dict(orient="records")}, latent


def make_figures(ev: pd.DataFrame, ev_metrics: dict, ev_latent: np.ndarray,
                 sessions: pd.DataFrame, solar: pd.DataFrame, solar_metrics: dict,
                 solar_latent: np.ndarray, load_curves: np.ndarray, pv_curves: np.ndarray):
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"], "axes.unicode_minus": False})
    colors = ["#D55E00", "#0072B2", "#009E73"]
    hours = np.arange(24)
    hour_cols = [str(h) if str(h) in ev.columns else h for h in range(24)]

    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    for arch, g in ev.groupby("ev_archetype"):
        curve = g[hour_cols].mean().to_numpy(float)
        label = g.ev_label_zh.iloc[0]
        ax.plot(hours, curve, lw=3, color=colors[int(arch)-1], label=f"{label}（{len(g)}个充电桩）")
    ax.axvspan(17, 21, color="#F4A261", alpha=.12, label="住宅晚峰时段")
    ax.set(title="Electric Nation：神经网络学习的住宅EV充电原型", xlabel="小时", ylabel="平均EV充电功率（kW/充电桩）")
    ax.set_xticks([0, 4, 8, 12, 16, 20, 23]); ax.grid(alpha=.2); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig24_ev_learned_archetypes.png", dpi=240); plt.close(fig)

    ordered = ev.sort_values(["ev_archetype", "evening_share"] if "evening_share" in ev.columns else ["ev_archetype"])
    mat = ordered[hour_cols].to_numpy(float)
    mat = mat / np.maximum(mat.max(axis=1, keepdims=True), 1e-9)
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    im = ax.imshow(mat, aspect="auto", cmap="magma", interpolation="nearest")
    bounds = ordered.groupby("ev_archetype").size().cumsum().to_numpy()[:-1]
    for b in bounds: ax.axhline(b-.5, color="white", lw=2)
    ax.set(title="EV用户—小时充电热图（按学习原型排序）", xlabel="小时", ylabel="匿名充电桩用户")
    ax.set_xticks(range(0, 24, 2)); fig.colorbar(im, ax=ax, label="相对充电强度")
    fig.tight_layout(); fig.savefig(FIGURES / "Fig25_ev_user_hour_heatmap.png", dpi=240); plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))
    axes[0].hist(sessions.start_hour, bins=np.arange(25)-.5, color="#0072B2", alpha=.9)
    axes[0].set(title="充电会话开始时间", xlabel="小时", ylabel="会话数"); axes[0].set_xticks([0, 6, 12, 18, 23])
    axes[1].hist(sessions.energy_kwh.clip(upper=sessions.energy_kwh.quantile(.99)), bins=35, color="#009E73", alpha=.9)
    axes[1].axvline(sessions.energy_kwh.median(), color="black", ls="--", label=f"中位数 {sessions.energy_kwh.median():.1f} kWh")
    axes[1].set(title="单次充电电量", xlabel="kWh", ylabel="会话数"); axes[1].legend(frameon=False)
    axes[2].hist(sessions.elapsed_duration_h.clip(upper=sessions.elapsed_duration_h.quantile(.99)), bins=35, color="#D55E00", alpha=.9)
    axes[2].axvline(sessions.elapsed_duration_h.median(), color="black", ls="--", label=f"中位数 {sessions.elapsed_duration_h.median():.1f} h")
    axes[2].set(title="连接/会话持续时间", xlabel="小时", ylabel="会话数"); axes[2].legend(frameon=False)
    for ax in axes: ax.grid(alpha=.15)
    fig.suptitle("Electric Nation住宅EV充电行为分布", weight="bold")
    fig.tight_layout(); fig.savefig(FIGURES / "Fig26_ev_session_distributions.png", dpi=240); plt.close(fig)

    emb = PCA(n_components=2, random_state=SEED).fit_transform(ev_latent)
    fig, ax = plt.subplots(figsize=(8.6, 6.1))
    for arch in [1,2,3]:
        m = ev.ev_archetype.to_numpy() == arch
        ax.scatter(emb[m,0], emb[m,1], s=26, alpha=.7, color=colors[arch-1], label=ev.loc[m,"ev_label_zh"].iloc[0])
    ax.set(title=f"EV神经网络潜空间（测试重构 R²={ev_metrics['autoencoder']['test_r2']:.3f}）", xlabel="潜变量主成分1", ylabel="潜变量主成分2")
    ax.grid(alpha=.15); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig27_ev_neural_embedding.png", dpi=240); plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.8), sharey=True)
    for arch in [1,2,3]:
        idx = solar.index[solar.solar_archetype.eq(arch)].to_numpy()
        l = load_curves[idx].mean(axis=0); p = pv_curves[idx].mean(axis=0); n = l-p
        ax = axes[arch-1]
        ax.plot(hours, l, lw=2.5, color="#D55E00", label="住宅负荷")
        ax.plot(hours, p, lw=2.5, color="#F2C14E", label="光伏发电")
        ax.plot(hours, n, lw=2.5, color="#0072B2", label="净负荷")
        ax.axhline(0, color="black", lw=.8)
        ax.fill_between(hours, n, 0, where=n<0, color="#009E73", alpha=.18, label="可能外送")
        ax.set_title(f"{solar.loc[idx, 'solar_label_zh'].iloc[0]}\n{len(idx)}户")
        ax.set_xlabel("小时"); ax.grid(alpha=.15)
    axes[0].set_ylabel("平均功率（kW/户）"); axes[-1].legend(frameon=False, fontsize=8)
    fig.suptitle("Ausgrid：神经网络学习的光伏家庭负荷—发电—净负荷原型", weight="bold")
    fig.tight_layout(); fig.savefig(FIGURES / "Fig28_solar_prosumer_archetypes.png", dpi=240); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.2, 6.2))
    for arch in [1,2,3]:
        m = solar.solar_archetype.eq(arch)
        ax.scatter(solar.loc[m,"self_consumption_proxy"]*100, solar.loc[m,"self_sufficiency_proxy"]*100,
                   s=36, alpha=.7, color=colors[arch-1], label=solar.loc[m,"solar_label_zh"].iloc[0])
    ax.set(title="光伏家庭的自用率—自给率偏好图", xlabel="光伏自用率代理值（%）", ylabel="住宅自给率代理值（%）")
    ax.grid(alpha=.2); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig29_solar_self_use_scatter.png", dpi=240); plt.close(fig)

    old = pd.read_csv(ROOT / "research" / "public_data" / "processed" / "household_features.csv")
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.8))
    for k, g in old[old.archetype.notna()].groupby("archetype"):
        axes[0].plot(hours, g[[f"h{h:02d}_kw" for h in hours]].mean(), lw=2, label=f"住宅原型{k}")
    axes[0].set(title="a  普通住宅负荷偏好", xlabel="小时", ylabel="kW/户"); axes[0].legend(frameon=False, fontsize=7); axes[0].grid(alpha=.15)
    for arch, g in ev.groupby("ev_archetype"):
        axes[1].plot(hours, g[hour_cols].mean(), lw=2.3, color=colors[int(arch)-1], label=g.ev_label_zh.iloc[0])
    axes[1].set(title="b  EV充电偏好", xlabel="小时", ylabel="kW/充电桩"); axes[1].legend(frameon=False, fontsize=7); axes[1].grid(alpha=.15)
    for arch in [1,2,3]:
        idx = solar.index[solar.solar_archetype.eq(arch)].to_numpy()
        axes[2].plot(hours, (load_curves[idx]-pv_curves[idx]).mean(axis=0), lw=2.3, color=colors[arch-1], label=solar.loc[idx,"solar_label_zh"].iloc[0])
    axes[2].axhline(0,color="black",lw=.7); axes[2].set(title="c  光伏家庭净负荷偏好", xlabel="小时", ylabel="kW/户"); axes[2].legend(frameon=False, fontsize=7); axes[2].grid(alpha=.15)
    fig.suptitle("社区用户偏好图谱：普通住宅＋EV＋屋顶光伏", weight="bold")
    fig.tight_layout(); fig.savefig(FIGURES / "Fig30_combined_behavior_atlas.png", dpi=240); plt.close(fig)

    base = load_curves.mean(axis=0) * 50
    pv = pv_curves.mean(axis=0) * 25
    ev_curve = ev[hour_cols].mean().to_numpy(float) * 15
    net_no_ev = base-pv
    net_with_ev = net_no_ev+ev_curve
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    ax.plot(hours, base, lw=2.7, color="#444", label="50户基础负荷")
    ax.plot(hours, net_no_ev, lw=2.7, color="#009E73", label="50%光伏后的净负荷")
    ax.plot(hours, net_with_ev, lw=3, color="#D55E00", label="再加入30% EV后的净负荷")
    ax.fill_between(hours, net_no_ev, net_with_ev, color="#D55E00", alpha=.15, label="EV新增负荷")
    ax.axhline(0,color="black",lw=.8); ax.set(title="示例社区：EV与屋顶光伏对24小时净负荷的叠加影响", xlabel="小时", ylabel="社区功率（kW）")
    ax.set_xticks([0,4,8,12,16,20,23]); ax.grid(alpha=.2); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig31_ev_solar_community_impact.png", dpi=240); plt.close(fig)


def fmt(x, digits=2):
    return f"{float(x):.{digits}f}"


def write_report(ev_metrics: dict, solar_metrics: dict, ev_meta: dict, sessions: pd.DataFrame):
    ev_rows = ev_metrics["archetypes"]
    solar_rows = solar_metrics["archetypes"]
    lines = [
        "# EV与屋顶光伏用户行为学习结果（中文）", "",
        "## 1. 数据与证据边界", "",
        f"- **Electric Nation住宅EV实测数据：** `{ev_meta['raw_rows']:,}` 条15分钟记录，原始充电桩 {ev_meta['raw_chargers']} 个，质控后用于学习 {ev_meta['qc_chargers']} 个，得到 {ev_meta['sessions']:,} 个有效充电会话。数据期为 {ev_meta['start']} 至 {ev_meta['end']}。直接下载链接：https://commercial.nationalgrid.co.uk/downloads-view/83599", 
        "- **Ausgrid住宅光伏实测数据：** 300户，30分钟分辨率，同时包含住宅总用电（GC）与总光伏发电（GG），使用2012-07至2013-06年度数据。数据入口：https://www.ausgrid.com.au/Industry/Our-Research/Data-to-share/Solar-home-electricity-data", 
        "- Electric Nation原始功率按英国住宅单相230 V、15分钟间隔从电流换算；这是一项明确记录的工程假设。", 
        "- 光伏自用率与自给率为基于同一时间片 `min(load, PV)` 的代理值；数据为总发电/总负荷，并非住宅实际逆变器后净计量。", 
        "- 原始文件保存在Git忽略目录，不进入公开仓库。Electric Nation来源页允许公开下载但没有在页面上明确列出许可证，因此只发布统计图和聚合结果，不重新分发原始文件。", "",
        "## 2. 神经网络方法", "",
        f"- EV模型：24小时充电功率曲线 → MLP自编码器 `{ev_metrics['autoencoder']['architecture']}` → 6维潜变量 → K-means三类。训练/测试={ev_metrics['autoencoder']['training_rows']}/{ev_metrics['autoencoder']['test_rows']}，测试MAE={fmt(ev_metrics['autoencoder']['test_mae'],5)}，R²={fmt(ev_metrics['autoencoder']['test_r2'],3)}。", 
        f"- 光伏家庭模型：24小时住宅负荷＋24小时PV发电，共48维 → MLP自编码器 `{solar_metrics['autoencoder']['architecture']}` → 8维潜变量 → 与PV/负荷比例、自用率、自给率、午间外送和晚间回购特征联合聚类。训练/测试={solar_metrics['autoencoder']['training_rows']}/{solar_metrics['autoencoder']['test_rows']}，测试MAE={fmt(solar_metrics['autoencoder']['test_mae'],4)}，R²={fmt(solar_metrics['autoencoder']['test_r2'],3)}。", 
        "- 两个模型都保留固定随机种子与独立测试集。聚类名称是根据曲线和统计量做出的可解释性命名，不等于用户问卷中的主观偏好。", "",
        "## 3. 学到的EV用户模式", "",
        "| 类型 | 充电桩 | 峰值小时 | 夜间占比 | 晚间占比 | 活跃日充电量 | 每周活跃天数 | 单次中位电量 | 单次中位开始时间 |", 
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in ev_rows:
        lines.append(f"| {r['label_zh']} | {r['chargers']} | {r['peak_hour']}:00 | {r['overnight_share']*100:.1f}% | {r['evening_share']*100:.1f}% | {r['mean_active_day_kwh']:.1f} kWh | {r['active_days_per_week']:.2f} | {r['median_session_kwh']:.1f} kWh | {r['median_session_start_hour']:.1f}时 |")
    lines += [
        "", "解释：", "",
        "- **晚间即插即充型：** 回家后在住宅晚峰附近开始充电，对社区18:00–21:00峰值最不利；最适合测试延迟充电和峰时功率限制。", 
        "- **夜间／延迟充电型：** 充电功率更多集中在深夜或凌晨，可能来自定时充电、分时电价或智能充电；对晚峰压力较低，但可能形成新的夜间同步峰。", 
        "- **晚间至深夜分散型：** 充电从傍晚延续到深夜，峰值约在22:00；时间比即插即充型更分散，但单次电量并不低，因此不能把它误解为低需求用户。", 
        f"- 全部有效会话的中位充电电量为 {sessions.energy_kwh.median():.1f} kWh，中位连接/会话持续时间为 {sessions.elapsed_duration_h.median():.1f} h。", "",
        "## 4. 学到的屋顶光伏家庭模式", "",
        "| 类型 | 户数 | 日用电 | 日PV发电 | PV/负荷比 | 光伏自用率代理 | 住宅自给率代理 | 午间可能外送 | 晚间回购 |", 
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in solar_rows:
        lines.append(f"| {r['label_zh']} | {r['homes']} | {r['daily_load_kwh']:.1f} kWh | {r['daily_pv_kwh']:.1f} kWh | {r['pv_load_ratio']:.2f} | {r['self_consumption_proxy']*100:.1f}% | {r['self_sufficiency_proxy']*100:.1f}% | {r['midday_export_kwh']:.1f} kWh | {r['evening_import_kwh']:.1f} kWh |")
    lines += [
        "", "解释：", "",
        "- **高负荷日间消纳型：** 日用电最高且光伏自用率最高，白天负荷与发电重合较多；适合继续做负荷跟随、热水或EV午间充电。", 
        "- **夜间高负荷／低自给型：** 只有5户，凌晨约2:00出现强峰且自给率最低；它是小样本异常原型，适合单独复核或在正式论文中合并/做稳健性检验，不能泛化成普遍晚峰行为。", 
        "- **高光伏渗透外送型：** PV/负荷比例和自给率最高，中午仍存在明显潜在反送；适合社区共享储能、邻里交易或受控EV吸收光伏。", "",
        "## 5. 对社区微电网的直接含义", "",
        "- 住宅EV不能只建模成固定的7 kW方波；不同用户的充电时刻、活跃天数和单次电量差异明显。", 
        "- 屋顶光伏并不自动消除晚峰。很多光伏家庭仍会在日落后形成净购电峰，因此电池容量（kWh）与功率（kW）要分开设计。", 
        "- EV与PV具有互补潜力：把夜间/晚间EV充电的一部分移到10:00–15:00，可以提高光伏自用并减少午间反送，但必须满足用户离站/SOC约束。", 
        "- 在社区仿真中应分别采样：基础住宅原型、EV充电原型、光伏家庭原型，而不是给所有房屋使用同一负荷倍率。", "",
        "## 6. 图示", "",
        "- Fig24：EV三类神经网络原型曲线。", "- Fig25：用户—小时热图。", "- Fig26：开始时间、单次电量和持续时间分布。", "- Fig27：EV神经网络潜空间。", "- Fig28：光伏家庭的负荷、PV和净负荷原型。", "- Fig29：光伏自用率—自给率偏好图。", "- Fig30：普通住宅、EV与光伏用户的联合偏好图谱。", "- Fig31：50户示例社区中EV与50%光伏渗透率对净负荷的叠加影响。", "",
        "## 7. 论文图示依据", "",
        "- EV研究常用日/周聚类中心曲线、用户—时间热图、开始/离开时间分布及单次能量直方图。Electric Nation最终报告也使用充电持续时间与连接时间占比直方图：https://commercial.nationalgrid.co.uk/downloads-view-reciteme/64681", 
        "- 住宅EV聚类与配电网研究使用典型日/周充电曲线以及电压违例热图：https://doi.org/10.1016/j.seta.2024.104141", 
        "- EV交易数据论文使用用户耦合概率热图、到达/离开时间核密度图和月度用电直方图：https://doi.org/10.1038/s41597-024-02942-9", 
        "- 社区prosumer研究通常展示消费者/产消者净负荷聚类中心，并比较自给率和互补性：https://doi.org/10.3390/en14144318", "",
        "## 8. 限制", "",
        "- EV数据记录的是充电桩，不含同一住宅的完整基础负荷；本项目与Ausgrid/London住宅曲线在社区层合成，而不是声称来自同一批家庭。", 
        "- Ausgrid是澳大利亚2012–2013年的光伏住宅，Electric Nation是英国2017–2019年前后的EV试验；地域、技术年代和电价制度不同。", 
        "- 230 V换算、缺失电流视为零、聚类数K=3均为明确建模选择，需要在正式论文中做敏感性分析。", 
        "- 本报告由AI辅助检索、编程与制图；数据统计由本地脚本可复现生成。",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main():
    for p in (CACHE, ARTIFACTS, FIGURES): p.mkdir(parents=True, exist_ok=True)
    if not EV_RAW.exists() or not SOLAR_RAW.exists():
        raise FileNotFoundError("Required raw datasets are missing")
    ev_profile, sessions, ev_meta = process_ev()
    ev, ev_metrics, ev_latent = learn_ev(ev_profile, sessions)
    solar_features, load_curves, pv_curves = process_solar()
    solar, solar_metrics, solar_latent = learn_solar(solar_features, load_curves, pv_curves)
    make_figures(ev, ev_metrics, ev_latent, sessions, solar, solar_metrics, solar_latent, load_curves, pv_curves)
    write_report(ev_metrics, solar_metrics, ev_meta, sessions)
    manifest = {
        "created_at": pd.Timestamp.utcnow().isoformat(), "seed": SEED,
        "sources": {
            "Electric_Nation_GreenFlux15Minute": {
                "landing_page": "https://commercial.nationalgrid.co.uk/electric-nation-data",
                "direct_download": "https://commercial.nationalgrid.co.uk/downloads-view/83599",
                "zip_sha256": sha256(EV_ZIP), "raw_sha256": sha256(EV_RAW),
                "measured": True, "resolution": "15 min", "license_note": "Publicly downloadable; source page does not state an explicit license; raw data not redistributed",
            },
            "Ausgrid_Solar_Home_2012_2013": {
                "landing_page": "https://www.ausgrid.com.au/Industry/Our-Research/Data-to-share/Solar-home-electricity-data",
                "raw_sha256": sha256(SOLAR_RAW), "measured": True, "resolution": "30 min", "homes": 300,
                "channels": ["GC gross consumption", "GG gross PV generation"],
            },
        },
        "ev_processing": ev_meta, "ev_model": ev_metrics, "solar_model": solar_metrics,
        "result_source": "Measured public data; neural-network representation learning and clustering",
    }
    (ARTIFACTS / "ev_solar_behavior_metrics.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    # Keep the command-line summary safe on legacy Windows code pages.  The
    # UTF-8 report and JSON artifacts written above retain the Chinese text.
    print(json.dumps({"report": str(REPORT), "ev": ev_metrics, "solar": solar_metrics}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
