"""Learn interpretable H1-H7 residential energy behavior archetypes.

Measured sources are kept separate from component-composed and counterfactual
classes.  Neural autoencoders learn daily operating representations; K-means is
used only after an independent train/test reconstruction check.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import mean_absolute_error, r2_score, silhouette_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "research" / "public_data" / "raw"
PROCESSED = ROOT / "research" / "public_data" / "processed"
CACHE = ROOT / "research" / "public_data" / "cache" / "h1_h7_behavior"
ARTIFACTS = ROOT / "artifacts" / "h1_h7_behavior"
FIGURES = ROOT / "reports" / "figures"
REPORT = ROOT / "reports" / "H1_H7_Behavior_Findings_ZH.md"
SEED = 20261210


def fit_autoencoder(X: np.ndarray, hidden: tuple[int, ...], latent_layer: int = 1):
    idx = np.arange(len(X))
    train, test = train_test_split(idx, test_size=0.2, random_state=SEED)
    scaler = StandardScaler().fit(X[train])
    Xs = scaler.transform(X)
    model = MLPRegressor(
        hidden_layer_sizes=hidden, activation="relu", solver="adam",
        alpha=1e-4, learning_rate_init=0.002, max_iter=700,
        early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=35, random_state=SEED,
    )
    model.fit(Xs[train], Xs[train])
    pred = scaler.inverse_transform(model.predict(Xs[test]))
    latent = Xs
    for layer in range(latent_layer + 1):
        latent = np.maximum(0.0, latent @ model.coefs_[layer] + model.intercepts_[layer])
    return scaler, model, latent, {
        "training_rows": int(len(train)), "test_rows": int(len(test)),
        "test_mae": float(mean_absolute_error(X[test], pred)),
        "test_r2": float(r2_score(X[test], pred)),
        "iterations": int(model.n_iter_),
        "architecture": f"{X.shape[1]}-" + "-".join(map(str, hidden)) + f"-{X.shape[1]}",
    }


def normalize_channels(cubes: list[np.ndarray]) -> np.ndarray:
    channels = []
    for cube in cubes:
        denom = np.maximum(cube.sum(axis=1, keepdims=True), 1e-9)
        channels.append(cube / denom)
    return np.hstack(channels)


def load_storenet() -> tuple[pd.DataFrame, dict[str, np.ndarray], dict]:
    cache = CACHE / "storenet_hourly.csv"
    if cache.exists():
        hourly = pd.read_csv(cache, parse_dates=["date"])
    else:
        parts = []
        for path in sorted((RAW / "storenet").glob("H*_Wh.csv"), key=lambda p: int(p.stem[1:-3])):
            house = path.stem.split("_")[0]
            df = pd.read_csv(path)
            df.columns = [c.strip() for c in df.columns]
            df["timestamp"] = pd.to_datetime(df.pop("date"), errors="coerce")
            df = df.dropna(subset=["timestamp"])
            rename = {
                "Discharge(Wh)": "discharge", "Charge(Wh)": "charge",
                "Production(Wh)": "pv", "Consumption(Wh)": "load",
                "Feed-in(Wh)": "export", "From grid(Wh)": "grid_import",
                "State of Charge(%)": "soc",
            }
            df = df.rename(columns=rename)
            cols = ["discharge", "charge", "pv", "load", "export", "grid_import", "soc"]
            for c in cols:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            df["date"] = df.timestamp.dt.floor("D")
            df["hour"] = df.timestamp.dt.hour
            h = df.groupby(["date", "hour"], as_index=False).agg(
                load=("load", "sum"), pv=("pv", "sum"), charge=("charge", "sum"),
                discharge=("discharge", "sum"), grid_import=("grid_import", "sum"),
                export=("export", "sum"), soc=("soc", "mean"), observations=("timestamp", "size"),
            )
            for c in ["load", "pv", "charge", "discharge", "grid_import", "export"]:
                h[c] /= 1000.0
            h["house"] = house
            parts.append(h)
            print(f"StoreNet processed {house}", flush=True)
        hourly = pd.concat(parts, ignore_index=True)
        CACHE.mkdir(parents=True, exist_ok=True)
        hourly.to_csv(cache, index=False)

    annual_pv = hourly.groupby("house").pv.sum()
    pv_houses = set(annual_pv[annual_pv > 100].index)
    hourly["h_class"] = np.where(hourly.house.isin(pv_houses), "H6", "H5")
    metrics = {
        "houses": int(hourly.house.nunique()), "h5_houses": int(hourly.loc[hourly.h_class.eq("H5"), "house"].nunique()),
        "h6_houses": int(hourly.loc[hourly.h_class.eq("H6"), "house"].nunique()),
        "start": str(hourly.date.min().date()), "end": str(hourly.date.max().date()),
        "resolution": "1 minute raw, aggregated to hourly",
    }
    arrays = {}
    return hourly, arrays, metrics


def storenet_daily(hourly: pd.DataFrame, h_class: str):
    sub = hourly[hourly.h_class.eq(h_class)].copy()
    coverage = sub.groupby(["house", "date"]).hour.nunique()
    valid = coverage[coverage >= 22].index
    sub = sub.set_index(["house", "date"]).loc[valid].reset_index()
    channels = ["load", "pv", "charge", "discharge", "grid_import", "export"]
    cubes, keys = [], None
    for c in channels:
        pivot = sub.pivot_table(index=["house", "date"], columns="hour", values=c, aggfunc="sum").reindex(columns=range(24), fill_value=0).fillna(0)
        keys = pivot.index
        cubes.append(pivot.to_numpy(float))
    daily = pd.DataFrame(index=keys).reset_index()
    for c, cube in zip(channels, cubes):
        daily[f"{c}_kwh"] = cube.sum(axis=1)
    soc = sub.groupby(["house", "date"]).soc.agg(["mean", "min", "max"]).reindex(keys)
    daily["soc_mean"] = soc["mean"].to_numpy()
    daily["soc_swing"] = (soc["max"] - soc["min"]).to_numpy()
    daily["battery_throughput_kwh"] = daily.charge_kwh + daily.discharge_kwh
    daily["night_charge_share"] = cubes[2][:, :7].sum(axis=1) / np.maximum(cubes[2].sum(axis=1), 1e-9)
    daily["evening_discharge_share"] = cubes[3][:, 17:23].sum(axis=1) / np.maximum(cubes[3].sum(axis=1), 1e-9)
    daily["export_pv_ratio"] = daily.export_kwh / daily.pv_kwh.replace(0, np.nan)
    daily["pv_charge_overlap"] = np.minimum(cubes[1], cubes[2]).sum(axis=1) / np.maximum(cubes[2].sum(axis=1), 1e-9)
    X = normalize_channels(cubes)
    scaler, model, latent, ae = fit_autoencoder(X, (48, 10, 48))
    extras_cols = ["load_kwh", "pv_kwh", "battery_throughput_kwh", "grid_import_kwh", "export_kwh", "soc_swing", "night_charge_share", "evening_discharge_share"]
    extras = daily[extras_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    cluster_X = np.column_stack([latent, StandardScaler().fit_transform(extras)])
    labels = KMeans(n_clusters=3, random_state=SEED, n_init=30).fit_predict(cluster_X)
    daily["cluster_raw"] = labels
    summary = daily.groupby("cluster_raw").agg(
        days=("date", "size"), houses=("house", "nunique"), load_kwh=("load_kwh", "mean"),
        pv_kwh=("pv_kwh", "mean"), charge_kwh=("charge_kwh", "mean"),
        discharge_kwh=("discharge_kwh", "mean"), grid_import_kwh=("grid_import_kwh", "mean"),
        export_kwh=("export_kwh", "mean"), soc_mean=("soc_mean", "mean"),
        soc_swing=("soc_swing", "mean"), night_charge_share=("night_charge_share", "mean"),
        evening_discharge_share=("evening_discharge_share", "mean"),
        pv_charge_overlap=("pv_charge_overlap", "mean"),
    ).reset_index()
    if h_class == "H5":
        standby = int(summary.sort_values("charge_kwh").iloc[0].cluster_raw)
        remaining = summary[~summary.cluster_raw.eq(standby)]
        night = int(remaining.sort_values("night_charge_share", ascending=False).iloc[0].cluster_raw)
        other = int(next(iter(set(summary.cluster_raw) - {standby, night})))
        names = {standby: "低活动／备用保留型", night: "夜间充电—日间放电型", other: "全天负荷跟随／削峰型"}
    else:
        low_solar = int(summary.sort_values("pv_kwh").iloc[0].cluster_raw)
        remaining = summary[~summary.cluster_raw.eq(low_solar)].copy()
        remaining["export_ratio"] = remaining.export_kwh / remaining.pv_kwh.clip(lower=.01)
        high_export = int(remaining.sort_values("export_ratio", ascending=False).iloc[0].cluster_raw)
        selfuse = int(next(iter(set(summary.cluster_raw) - {low_solar, high_export})))
        names = {low_solar: "低光伏／电网支撑型", high_export: "电池满后外送型", selfuse: "光伏充电—晚间自用型"}
    ordered_raw = sorted(names, key=lambda raw: list(names).index(raw))
    order = {raw: i + 1 for i, raw in enumerate(ordered_raw)}
    daily["archetype"] = daily.cluster_raw.map(order)
    daily["label_zh"] = daily.cluster_raw.map(names)
    summary["archetype"] = summary.cluster_raw.map(order)
    summary["label_zh"] = summary.cluster_raw.map(names)
    summary = summary.sort_values("archetype")
    ae["silhouette_k3"] = float(silhouette_score(cluster_X, labels))
    ae["days"] = int(len(daily)); ae["houses"] = int(daily.house.nunique())
    joblib.dump({"scaler": scaler, "model": model, "channels": channels}, ARTIFACTS / f"{h_class.lower()}_battery_autoencoder.joblib")
    return daily, summary, cubes, ae


def load_dingle():
    parts = []
    for path in sorted((RAW / "dingle_ambassadors" / "energy").glob("*.csv")):
        df = pd.read_csv(path)
        df["timestamp"] = pd.to_datetime(df.timestamp, utc=True, errors="coerce")
        for c in ["solar_kWh", "as230_import_kWh", "as230_export_kWh", "heatpump_kWh", "battery_charge_kWh", "battery_discharge_kWh", "battery_soc"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.dropna(subset=["timestamp", "as230_import_kWh", "as230_export_kWh", "battery_charge_kWh", "battery_discharge_kWh", "battery_soc"])
        df["heatpump_kWh"] = df.heatpump_kWh.fillna(0)
        df["load_kWh"] = df.as230_import_kWh + df.solar_kWh + df.battery_discharge_kWh - df.battery_charge_kWh - df.as230_export_kWh
        df["load_kWh"] = df.load_kWh.where(df.load_kWh.between(0, 50))
        df["base_ev_kWh"] = (df.load_kWh - df.heatpump_kWh).clip(lower=0)
        df["date"] = df.timestamp.dt.floor("D").dt.tz_localize(None)
        df["hour"] = df.timestamp.dt.hour
        parts.append(df)
    intervals = pd.concat(parts, ignore_index=True).dropna(subset=["load_kWh"])

    mobility_parts = []
    for path in sorted((RAW / "dingle_ambassadors" / "mobility").glob("*.csv")):
        m = pd.read_csv(path)
        m = m[m.event_type.eq("charging")].copy()
        m["start_time"] = pd.to_datetime(m.start_time, errors="coerce")
        m["ENERGY"] = pd.to_numeric(m.ENERGY, errors="coerce")
        m["date"] = m.start_time.dt.floor("D")
        mobility_parts.append(m)
    mobility = pd.concat(mobility_parts, ignore_index=True)
    ev_daily = mobility.groupby(["id", "date"]).ENERGY.sum().rename("ev_kwh")

    agg = intervals.groupby(["id", "date", "hour"], as_index=False).agg(
        load=("load_kWh", "sum"), base_ev=("base_ev_kWh", "sum"), pv=("solar_kWh", "sum"),
        charge=("battery_charge_kWh", "sum"), discharge=("battery_discharge_kWh", "sum"),
        grid_import=("as230_import_kWh", "sum"), export=("as230_export_kWh", "sum"),
        heatpump=("heatpump_kWh", "sum"), soc=("battery_soc", "mean"), observations=("timestamp", "size"),
    )
    coverage = intervals.groupby(["id", "date"]).timestamp.size()
    valid = coverage[coverage >= 44].index
    agg = agg.set_index(["id", "date"]).loc[valid].reset_index()
    channels = ["base_ev", "pv", "charge", "discharge", "grid_import", "export", "heatpump"]
    cubes, keys = [], None
    for c in channels:
        p = agg.pivot_table(index=["id", "date"], columns="hour", values=c, aggfunc="sum").reindex(columns=range(24), fill_value=0).fillna(0)
        keys = p.index; cubes.append(p.to_numpy(float))
    daily = pd.DataFrame(index=keys).reset_index()
    for c, cube in zip(channels, cubes): daily[f"{c}_kwh"] = cube.sum(axis=1)
    daily = daily.join(ev_daily, on=["id", "date"])
    daily["ev_kwh"] = daily.ev_kwh.fillna(0)
    daily["battery_throughput_kwh"] = daily.charge_kwh + daily.discharge_kwh
    daily["h4_counterfactual_grid_kwh"] = (daily.base_ev_kwh - daily.pv_kwh).clip(lower=0)
    X = normalize_channels(cubes)
    scaler, model, latent, ae = fit_autoencoder(X, (56, 10, 56))
    extras_cols = ["base_ev_kwh", "pv_kwh", "battery_throughput_kwh", "grid_import_kwh", "export_kwh", "heatpump_kwh", "ev_kwh"]
    extras = daily[extras_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    cluster_X = np.column_stack([latent, StandardScaler().fit_transform(extras)])
    labels = KMeans(n_clusters=3, random_state=SEED, n_init=30).fit_predict(cluster_X)
    daily["cluster_raw"] = labels
    summary = daily.groupby("cluster_raw").agg(
        days=("date", "size"), houses=("id", "nunique"), base_ev_kwh=("base_ev_kwh", "mean"),
        pv_kwh=("pv_kwh", "mean"), charge_kwh=("charge_kwh", "mean"),
        discharge_kwh=("discharge_kwh", "mean"), grid_import_kwh=("grid_import_kwh", "mean"),
        export_kwh=("export_kwh", "mean"), heatpump_kwh=("heatpump_kwh", "mean"),
        ev_kwh=("ev_kwh", "mean"), h4_counterfactual_grid_kwh=("h4_counterfactual_grid_kwh", "mean"),
    ).reset_index()
    ev_raw = int(summary.sort_values("ev_kwh", ascending=False).iloc[0].cluster_raw)
    remaining = summary[~summary.cluster_raw.eq(ev_raw)]
    solar_raw = int(remaining.sort_values("pv_kwh", ascending=False).iloc[0].cluster_raw)
    support_raw = int(next(iter(set(summary.cluster_raw) - {ev_raw, solar_raw})))
    names = {ev_raw: "EV集中充电协同型", solar_raw: "光伏—电池自消协同型", support_raw: "低光伏／热泵电网支撑型"}
    order = {raw: i + 1 for i, raw in enumerate([ev_raw, solar_raw, support_raw])}
    daily["archetype"] = daily.cluster_raw.map(order); daily["label_zh"] = daily.cluster_raw.map(names)
    summary["archetype"] = summary.cluster_raw.map(order); summary["label_zh"] = summary.cluster_raw.map(names)
    summary = summary.sort_values("archetype")
    ae["silhouette_k3"] = float(silhouette_score(cluster_X, labels)); ae["days"] = int(len(daily)); ae["houses"] = 4
    house_summary = daily.groupby("id").agg(
        days=("date", "size"), base_ev_kwh=("base_ev_kwh", "mean"), pv_kwh=("pv_kwh", "mean"),
        battery_throughput_kwh=("battery_throughput_kwh", "mean"), grid_import_kwh=("grid_import_kwh", "mean"),
        export_kwh=("export_kwh", "mean"), heatpump_kwh=("heatpump_kwh", "mean"), ev_kwh=("ev_kwh", "mean"),
    ).reset_index()
    sessions = mobility.groupby("id").agg(ev_sessions=("ENERGY", "size"), median_session_kwh=("ENERGY", "median"), mean_session_kwh=("ENERGY", "mean")).reset_index()
    house_summary = house_summary.merge(sessions, on="id", how="left")
    joblib.dump({"scaler": scaler, "model": model, "channels": channels}, ARTIFACTS / "h7_joint_autoencoder.joblib")
    return intervals, agg, daily, summary, house_summary, cubes, ae


def cluster_curves(daily: pd.DataFrame, cubes: list[np.ndarray], summary: pd.DataFrame, cluster: int, channels: list[str]):
    mask = daily.archetype.to_numpy() == cluster
    return {c: cube[mask].mean(axis=0) for c, cube in zip(channels, cubes)}


def make_figures(h5, h5s, h5c, h6, h6s, h6c, d7, d7s, d7c, h7_house):
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"], "axes.unicode_minus": False})
    colors = ["#D55E00", "#0072B2", "#009E73"]
    hours = np.arange(24)
    # Evidence matrix
    classes = ["H1 普通", "H2 +EV", "H3 +PV", "H4 +EV+PV", "H5 +电池", "H6 +PV+电池", "H7 全配置"]
    components = ["基础负荷", "EV", "PV", "电池", "热泵"]
    matrix = np.array([[1,0,0,0,0],[1,1,0,0,0],[1,0,1,0,0],[1,1,1,0,0],[1,0,0,1,0],[1,0,1,1,0],[1,1,1,1,1]])
    fig, ax = plt.subplots(figsize=(10,5.2)); ax.imshow(matrix, cmap="YlGn", vmin=0, vmax=1, aspect="auto")
    for i in range(7):
        for j in range(5): ax.text(j, i, "实测/支持" if matrix[i,j] else "—", ha="center", va="center", fontsize=9, color="white" if matrix[i,j] else "#555")
    ax.set_xticks(range(5), components); ax.set_yticks(range(7), classes); ax.set_title("H1–H7家庭能源配置与数据证据矩阵", weight="bold")
    ax.text(4.7, 3, "H2/H4含组件组合或反事实\nH7为4户同户联合实测", va="center", fontsize=10)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig32_h1_h7_evidence_matrix.png", dpi=240); plt.close(fig)

    # StoreNet regimes
    fig, axes = plt.subplots(2,3,figsize=(14.5,8),sharex=True)
    channels = ["load","pv","charge","discharge","grid_import","export"]
    for row, (daily, summary, cubes, title) in enumerate([(h5,h5s,h5c,"H5 普通＋电池"),(h6,h6s,h6c,"H6 普通＋PV＋电池")]):
        for arch in [1,2,3]:
            ax=axes[row,arch-1]; curves=cluster_curves(daily,cubes,summary,arch,channels); label=summary.loc[summary.archetype.eq(arch),"label_zh"].iloc[0]
            ax.plot(hours,curves["load"],color="#444",lw=2,label="家庭负荷"); ax.plot(hours,curves["pv"],color="#E69F00",lw=2,label="PV")
            ax.plot(hours,curves["charge"],color="#0072B2",lw=2,label="电池充电"); ax.plot(hours,-curves["discharge"],color="#009E73",lw=2,label="电池放电")
            ax.set_title(f"{title}\n{label}"); ax.axhline(0,color="black",lw=.7); ax.grid(alpha=.18)
    axes[1,0].set_xlabel("小时"); axes[1,1].set_xlabel("小时"); axes[1,2].set_xlabel("小时"); axes[0,0].set_ylabel("平均能量（kWh/h）"); axes[1,0].set_ylabel("平均能量（kWh/h）")
    axes[0,2].legend(frameon=False,fontsize=8); fig.suptitle("StoreNet神经网络学习的住宅电池运行原型",weight="bold")
    fig.tight_layout(); fig.savefig(FIGURES / "Fig33_storenet_battery_regimes.png",dpi=240); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.5,6))
    for daily, marker, prefix in [(h5,"o","H5"),(h6,"^","H6")]:
        for arch in [1,2,3]:
            m=daily.archetype.eq(arch); ax.scatter(daily.loc[m,"grid_import_kwh"],daily.loc[m,"battery_throughput_kwh"],s=16,alpha=.28,marker=marker,color=colors[arch-1],label=f"{prefix}-{arch}")
    ax.set(title="电池日循环强度与电网购电关系",xlabel="日电网购电（kWh）",ylabel="电池日吞吐量（充电＋放电，kWh）"); ax.grid(alpha=.18); ax.legend(ncol=2,frameon=False)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig34_battery_grid_scatter.png",dpi=240); plt.close(fig)

    # H7 house profiles
    fig, axes=plt.subplots(2,2,figsize=(13,8),sharex=True)
    h7_channels=["base_ev","pv","charge","discharge","grid_import","export","heatpump"]
    for ax, house in zip(axes.ravel(), sorted(d7.id.unique())):
        mask=d7.id.eq(house).to_numpy(); curves={c:cube[mask].mean(axis=0) for c,cube in zip(h7_channels,d7c)}
        ax.plot(hours,curves["base_ev"],color="#444",lw=2.2,label="基础＋EV负荷"); ax.plot(hours,curves["pv"],color="#E69F00",lw=2.2,label="PV")
        ax.plot(hours,curves["grid_import"],color="#D55E00",lw=2,label="电网进口"); ax.plot(hours,curves["charge"]-curves["discharge"],color="#0072B2",lw=2,label="电池净充电")
        ax.set_title(f"{house} 同户联合实测"); ax.axhline(0,color="black",lw=.7); ax.grid(alpha=.18)
    axes[0,0].set_ylabel("kWh/h"); axes[1,0].set_ylabel("kWh/h"); axes[1,0].set_xlabel("小时"); axes[1,1].set_xlabel("小时"); axes[0,1].legend(frameon=False,fontsize=8)
    fig.suptitle("H7：EV＋PV＋电池＋热泵四户联合运行曲线",weight="bold"); fig.tight_layout(); fig.savefig(FIGURES / "Fig35_h7_joint_house_profiles.png",dpi=240); plt.close(fig)

    fig, axes=plt.subplots(1,3,figsize=(14.5,4.8),sharey=True)
    for arch in [1,2,3]:
        ax=axes[arch-1]; curves=cluster_curves(d7,d7c,d7s,arch,h7_channels); row=d7s[d7s.archetype.eq(arch)].iloc[0]
        ax.plot(hours,curves["grid_import"],color="#D55E00",lw=2.4,label="电网进口"); ax.plot(hours,curves["pv"],color="#E69F00",lw=2.4,label="PV")
        ax.plot(hours,curves["charge"]-curves["discharge"],color="#0072B2",lw=2.2,label="电池净充电"); ax.set_title(f"{row.label_zh}\n{int(row.days)}个家庭日"); ax.axhline(0,color="black",lw=.7); ax.grid(alpha=.18)
    axes[0].set_ylabel("平均能量（kWh/h）"); axes[1].set_xlabel("小时"); axes[2].legend(frameon=False,fontsize=8)
    fig.suptitle("H7神经网络学习的多能源家庭日运行原型",weight="bold"); fig.tight_layout(); fig.savefig(FIGURES / "Fig36_h7_joint_operating_regimes.png",dpi=240); plt.close(fig)


def markdown_table(df: pd.DataFrame, cols: list[tuple[str,str]], formats: dict[str,str] | None = None):
    formats=formats or {}; lines=["| "+" | ".join(label for _,label in cols)+" |","|"+"|".join(["---"]+["---:"]*(len(cols)-1))+"|"]
    for _,r in df.iterrows():
        vals=[]
        for key,_ in cols:
            value=r[key]; vals.append(formats.get(key,"{}").format(value))
        lines.append("| "+" | ".join(vals)+" |")
    return lines


def write_report(h1,h2,h3,h5s,h6s,h7s,h7house,metrics):
    lines=["# H1–H7住宅能源行为学习结果（中文）","","## 1. 分类与证据等级","",
        "| 类别 | 系统配置 | 当前数据证据 | 本次学习对象 |","|---|---|---|---|",
        "| H1 | 普通住宅 | London/UCI等直接实测 | 住宅24小时负荷原型 |",
        "| H2 | 普通＋EV | 普通负荷与Electric Nation EV组件组合；Dingle提供少量联合校验 | EV充电用户原型 |",
        "| H3 | 普通＋PV | Ausgrid 300户同户实测 | 负荷—PV产消原型 |",
        "| H4 | 普通＋EV＋PV | 由Dingle H7实测流量移除电池/热泵形成数据条件反事实 | 电池缺席时的净负荷日型 |",
        "| H5 | 普通＋电池 | StoreNet 10户无PV家庭直接实测 | 电池日运行原型 |",
        "| H6 | 普通＋PV＋电池 | StoreNet 10户PV家庭直接实测 | PV—电池协同日型 |",
        "| H7 | 普通＋EV＋PV＋电池＋热泵 | Dingle 4户同户联合实测 | 多能源联合运行日型 |","",
        "H1–H7是设备配置类别；每类内部的“偏好”是由时序行为得到的可解释原型，不是问卷式主观偏好。H4为反事实派生，必须与物理实测结果分开标注。","",
        "## 2. H1–H3既有行为原型","","### H1 普通住宅",""]
    lines += markdown_table(h1,[("label_zh","原型"),("households","户数"),("share_percent","占比"),("median_daily_kwh","日用电中位数"),("typical_peak_hour","峰值小时")],{"share_percent":"{:.1f}%","median_daily_kwh":"{:.1f} kWh","typical_peak_hour":"{:.0f}:00"})
    lines += ["","### H2 普通＋EV（EV组件偏好）",""]
    lines += markdown_table(h2,[("label_zh","EV原型"),("chargers","充电桩"),("peak_hour","峰值小时"),("mean_active_day_kwh","活跃日充电量"),("active_days_per_week","每周活跃天数")],{"peak_hour":"{:.0f}:00","mean_active_day_kwh":"{:.1f} kWh","active_days_per_week":"{:.2f}"})
    lines += ["","### H3 普通＋PV",""]
    lines += markdown_table(h3,[("label_zh","PV原型"),("homes","户数"),("daily_load_kwh","日负荷"),("daily_pv_kwh","日PV"),("self_consumption_proxy","自用率代理"),("self_sufficiency_proxy","自给率代理")],{"daily_load_kwh":"{:.1f}","daily_pv_kwh":"{:.1f}","self_consumption_proxy":"{:.1%}","self_sufficiency_proxy":"{:.1%}"})
    lines += ["","## 3. H4数据条件反事实原型","",
        "H4不是额外假造一批完全独立曲线，而是从H7同户实测能量平衡中重建家庭总负荷，扣除热泵，并令电池充放电为零，再计算 `max(base+EV−PV, 0)`。它用于回答“这些真实家庭如果没有电池，电网进口需求会是多少”。",""]
    h4_table = h7s.copy()
    h4_table["h4_label"] = h4_table.label_zh.map({
        "EV集中充电协同型": "EV集中充电＋PV净负荷型",
        "光伏—电池自消协同型": "高光伏午间消纳型",
        "低光伏／热泵电网支撑型": "低光伏／高基础需求型",
    })
    lines += markdown_table(h4_table,[("h4_label","反事实原型"),("days","家庭日"),("base_ev_kwh","基础＋EV"),("pv_kwh","PV"),("h4_counterfactual_grid_kwh","无电池购电需求")],{"base_ev_kwh":"{:.1f}","pv_kwh":"{:.1f}","h4_counterfactual_grid_kwh":"{:.1f}"})
    lines += ["","注意：这里保存的是购电需求代理，不包含负值外送量；‘高光伏午间消纳型’的潜在反送需从24小时净负荷曲线另行计算。","",
        "## 4. H5 普通＋电池：StoreNet实测",""]
    lines += markdown_table(h5s,[("label_zh","运行原型"),("days","家庭日"),("houses","覆盖户"),("load_kwh","日负荷"),("charge_kwh","充电"),("discharge_kwh","放电"),("grid_import_kwh","电网进口"),("soc_swing","SOC摆幅")],{"load_kwh":"{:.1f}","charge_kwh":"{:.1f}","discharge_kwh":"{:.1f}","grid_import_kwh":"{:.1f}","soc_swing":"{:.1f}%"})
    lines += ["","解释：低活动型更接近备用保留；夜间充电型体现电价或控制时序；全天负荷跟随型主要执行平滑与削峰。","",
        "## 5. H6 普通＋PV＋电池：StoreNet实测",""]
    lines += markdown_table(h6s,[("label_zh","运行原型"),("days","家庭日"),("houses","覆盖户"),("load_kwh","日负荷"),("pv_kwh","日PV"),("charge_kwh","充电"),("discharge_kwh","放电"),("export_kwh","外送")],{"load_kwh":"{:.1f}","pv_kwh":"{:.1f}","charge_kwh":"{:.1f}","discharge_kwh":"{:.1f}","export_kwh":"{:.1f}"})
    lines += ["","解释：低光伏日依赖电网；光伏充电—晚间自用型体现典型能量时移；电池满后外送型说明仅配置电池也不能保证零反送。","",
        "## 6. H7 全配置家庭：Dingle四户联合实测","","### 学到的家庭日运行原型","" ]
    lines += markdown_table(h7s,[("label_zh","运行原型"),("days","家庭日"),("base_ev_kwh","基础＋EV"),("pv_kwh","PV"),("charge_kwh","电池充电"),("discharge_kwh","电池放电"),("heatpump_kwh","热泵"),("ev_kwh","EV会话电量")],{"base_ev_kwh":"{:.1f}","pv_kwh":"{:.1f}","charge_kwh":"{:.1f}","discharge_kwh":"{:.1f}","heatpump_kwh":"{:.1f}","ev_kwh":"{:.1f}"})
    lines += ["","### 四户差异","" ]
    lines += markdown_table(h7house,[("id","家庭"),("days","完整家庭日"),("base_ev_kwh","基础＋EV日负荷"),("pv_kwh","日PV"),("battery_throughput_kwh","电池吞吐"),("grid_import_kwh","电网进口"),("ev_sessions","EV会话数"),("median_session_kwh","单次EV中位电量")],{"base_ev_kwh":"{:.1f}","pv_kwh":"{:.1f}","battery_throughput_kwh":"{:.1f}","grid_import_kwh":"{:.1f}","ev_sessions":"{:.0f}","median_session_kwh":"{:.1f}"})
    lines += ["","H7只有4户，因此三类结果应解释为“日运行工况”，不能宣称为大样本人口用户类型。","",
        "## 7. 神经网络与聚类验证","",
        f"- H5自编码器：`{metrics['H5']['architecture']}`，训练/测试={metrics['H5']['training_rows']}/{metrics['H5']['test_rows']}，MAE={metrics['H5']['test_mae']:.4f}，R²={metrics['H5']['test_r2']:.3f}，K=3轮廓系数={metrics['H5']['silhouette_k3']:.3f}。",
        f"- H6自编码器：`{metrics['H6']['architecture']}`，训练/测试={metrics['H6']['training_rows']}/{metrics['H6']['test_rows']}，MAE={metrics['H6']['test_mae']:.4f}，R²={metrics['H6']['test_r2']:.3f}，K=3轮廓系数={metrics['H6']['silhouette_k3']:.3f}。",
        f"- H7自编码器：`{metrics['H7']['architecture']}`，训练/测试={metrics['H7']['training_rows']}/{metrics['H7']['test_rows']}，MAE={metrics['H7']['test_mae']:.4f}，R²={metrics['H7']['test_r2']:.3f}，K=3轮廓系数={metrics['H7']['silhouette_k3']:.3f}。","",
        "自编码器衡量的是曲线重构能力；轮廓系数衡量聚类分离度。它们不能被解释为Simulink surrogate的预测精度。","",
        "## 8. 数据来源","",
        "- StoreNet论文：https://doi.org/10.1038/s41597-024-03454-2",
        "- StoreNet Figshare：https://doi.org/10.6084/m9.figshare.c.6829134",
        "- Dingle联合数据论文：https://doi.org/10.1038/s41597-026-07186-3",
        "- Dingle Figshare：https://doi.org/10.6084/m9.figshare.30294478","",
        "## 9. 限制","",
        "- H1–H3来自不同国家和年份；组合时必须施加季节、天气、价格与设备容量条件。",
        "- H2大样本仍是基础负荷和EV组件组合，不是大规模同户联合测量。",
        "- H4是由H7推导的电池缺席反事实，不是原始仪表直接观测。",
        "- H5/H6仅20户，H7仅4户；这里优先学习日运行工况，而不夸大人口统计代表性。",
        "- 聚类名称是对曲线和能量指标的解释性命名，不是居民问卷偏好。",
        "- 本报告由AI辅助检索、编程与制图；所有统计由本地脚本可复现生成。"]
    REPORT.write_text("\n".join(lines),encoding="utf-8")


def main():
    for p in [CACHE,ARTIFACTS,FIGURES]: p.mkdir(parents=True,exist_ok=True)
    h1=pd.read_csv(PROCESSED/"load_archetypes_bilingual.csv")
    h2=pd.read_csv(CACHE.parent/"ev_solar_behavior"/"ev_archetypes_zh.csv")
    h3=pd.read_csv(CACHE.parent/"ev_solar_behavior"/"solar_archetypes_zh.csv")
    store_hourly,_,store_meta=load_storenet()
    h5,h5s,h5c,h5m=storenet_daily(store_hourly,"H5")
    h6,h6s,h6c,h6m=storenet_daily(store_hourly,"H6")
    _,_,h7,h7s,h7house,h7c,h7m=load_dingle()
    h5.to_csv(CACHE/"h5_daily_clustered.csv",index=False); h6.to_csv(CACHE/"h6_daily_clustered.csv",index=False); h7.to_csv(CACHE/"h7_daily_clustered.csv",index=False)
    h5s.to_csv(ARTIFACTS/"h5_archetypes.csv",index=False); h6s.to_csv(ARTIFACTS/"h6_archetypes.csv",index=False); h7s.to_csv(ARTIFACTS/"h7_archetypes.csv",index=False); h7house.to_csv(ARTIFACTS/"h7_house_profiles.csv",index=False)
    make_figures(h5,h5s,h5c,h6,h6s,h6c,h7,h7s,h7c,h7house)
    metrics={"H5":h5m,"H6":h6m,"H7":h7m}
    write_report(h1,h2,h3,h5s,h6s,h7s,h7house,metrics)
    manifest={"seed":SEED,"sources":{
        "StoreNet":{"doi":"10.1038/s41597-024-03454-2","figshare":"10.6084/m9.figshare.c.6829134","license":"CC0 per file metadata","measured":True,"meta":store_meta},
        "Dingle":{"doi":"10.1038/s41597-026-07186-3","figshare":"10.6084/m9.figshare.30294478","measured":True,"license_note":"Figshare API currently returns null license; paper access terms apply"}},
        "evidence":{"H1":"measured","H2":"measured components + limited joint validation","H3":"joint measured","H4":"data-conditioned counterfactual","H5":"joint measured","H6":"joint measured","H7":"joint measured"},
        "models":metrics,"h5_archetypes":h5s.to_dict(orient="records"),"h6_archetypes":h6s.to_dict(orient="records"),"h7_archetypes":h7s.to_dict(orient="records"),"h7_houses":h7house.to_dict(orient="records")}
    (ARTIFACTS/"h1_h7_metrics.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    h4_subtypes = []
    h4_names = {
        "EV集中充电协同型": "EV集中充电＋PV净负荷型",
        "光伏—电池自消协同型": "高光伏午间消纳型",
        "低光伏／热泵电网支撑型": "低光伏／高基础需求型",
    }
    for row in h7s.to_dict(orient="records"):
        h4_subtypes.append({
            "label_zh": h4_names[row["label_zh"]],
            "family_days": int(row["days"]),
            "base_plus_ev_kwh": float(row["base_ev_kwh"]),
            "pv_kwh": float(row["pv_kwh"]),
            "counterfactual_grid_import_kwh": float(row["h4_counterfactual_grid_kwh"]),
        })
    atlas = {
        "version": "2026-12-10",
        "method": "Neural autoencoder embeddings plus K-means and deterministic energy indicators",
        "classes": [
            {"id": "H1", "system": "ordinary residential", "evidence": "measured", "subtypes": h1.to_dict(orient="records")},
            {"id": "H2", "system": "ordinary + EV", "evidence": "measured components + limited joint validation", "subtypes": h2.to_dict(orient="records")},
            {"id": "H3", "system": "ordinary + PV", "evidence": "joint measured", "subtypes": h3.to_dict(orient="records")},
            {"id": "H4", "system": "ordinary + EV + PV", "evidence": "data-conditioned counterfactual", "subtypes": h4_subtypes},
            {"id": "H5", "system": "ordinary + battery", "evidence": "joint measured", "subtypes": h5s.to_dict(orient="records")},
            {"id": "H6", "system": "ordinary + PV + battery", "evidence": "joint measured", "subtypes": h6s.to_dict(orient="records")},
            {"id": "H7", "system": "ordinary + EV + PV + battery + heat pump", "evidence": "joint measured; four households only", "subtypes": h7s.to_dict(orient="records")},
        ],
        "sources": manifest["sources"],
        "limitations": [
            "H4 is a counterfactual derived from H7, not a directly metered class.",
            "H5/H6 contain 10 households each and H7 contains four households.",
            "H6/H7 clusters are exploratory operating regimes because separation is weak.",
        ],
    }
    (ARTIFACTS/"h1_h7_agent_atlas.json").write_text(json.dumps(atlas,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    print(json.dumps({"report":str(REPORT),"models":metrics},ensure_ascii=True,indent=2))


if __name__=="__main__": main()
