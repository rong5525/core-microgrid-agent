from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

from analyze_ev_solar_behavior import process_solar
from analyze_h1_h7_behavior import load_dingle, load_storenet, normalize_channels, storenet_daily


ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "research/public_data/processed"
CACHE = ROOT / "research/public_data/cache"
ARTIFACTS = ROOT / "artifacts/clear_h1_h7_patterns"
FIGURES = ROOT / "reports/figures"
REPORT = ROOT / "reports/H1_H7_Clear_Separable_Patterns_ZH.md"
SEED = 20261210
CLEAR_THRESHOLD = 0.30
H3_NAME = "PV自发自用—中午余电外送型"


def latent_from_bundle(bundle: dict, x: np.ndarray, layers: int = 2) -> np.ndarray:
    z = bundle["scaler"].transform(x)
    model = bundle["model"]
    for layer in range(layers):
        z = np.maximum(0.0, z @ model.coefs_[layer] + model.intercepts_[layer])
    return z


def screen(x: np.ndarray, max_k: int = 5) -> tuple[dict[int, float], int, np.ndarray]:
    scores: dict[int, float] = {}
    labels_by_k: dict[int, np.ndarray] = {}
    for k in range(2, min(max_k, len(x) - 1) + 1):
        labels = KMeans(n_clusters=k, n_init=30, random_state=SEED).fit_predict(x)
        counts = np.bincount(labels)
        if counts.min() < max(5, int(np.ceil(len(x) * 0.05))):
            continue
        scores[k] = float(silhouette_score(x, labels))
        labels_by_k[k] = labels
    best_k = max(scores, key=scores.get)
    return scores, best_k, labels_by_k[best_k]


def unique_names(base: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for name in base:
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else f"{name}{seen[name]}")
    return out


def h1_data():
    features = pd.read_csv(PROCESSED / "household_features.csv")
    cols = [f"h{h:02d}_share" for h in range(24)]
    x = features[cols].to_numpy(float)
    bundle = joblib.load(PROCESSED / "load_pattern_autoencoder.joblib")
    latent = latent_from_bundle(bundle, x)
    keep = (~features.dataset.eq("UCI_France")).to_numpy() & (x.max(axis=1) < 0.12) & (features.load_factor.to_numpy() > 0.20)
    f = features.loc[keep].reset_index(drop=True)
    curves = f[cols].to_numpy(float)
    scores, k, labels = screen(latent[keep])
    tmp = f.assign(cluster=labels).groupby("cluster").agg(evening=("evening_share", "mean"), night=("night_share", "mean"), load_factor=("load_factor", "mean"))
    evening_raw = int(tmp.evening.idxmax())
    names = {raw: ("尖锐晚峰型" if raw == evening_raw else "平缓晚峰／全天分散型") for raw in tmp.index}
    return f, curves, scores, k, labels, names


def h2_data():
    f = pd.read_csv(CACHE / "ev_solar_behavior/ev_charger_profiles.csv")
    hour_cols = [str(h) for h in range(24)]
    curves = f[hour_cols].to_numpy(float)
    shape = curves / np.maximum(curves.sum(axis=1, keepdims=True), 1e-9)
    bundle = joblib.load(ROOT / "artifacts/behavior_ev_solar/ev_profile_autoencoder.joblib")
    latent = latent_from_bundle(bundle, shape)
    extra = f[["mean_active_day_kwh", "active_days_per_week", "weekend_weekday_ratio"]].replace([np.inf, -np.inf], np.nan)
    extra = extra.fillna(extra.median())
    cluster_x = np.column_stack([latent, StandardScaler().fit_transform(extra)])
    scores, k, labels = screen(cluster_x)
    raw_names = []
    for raw in range(k):
        curve = curves[labels == raw].mean(axis=0)
        peak = int(np.argmax(curve))
        if peak <= 5:
            raw_names.append("凌晨集中／延迟充电型")
        elif peak >= 22:
            raw_names.append("晚间至深夜充电型")
        else:
            raw_names.append("晚间即插即充型")
    names = dict(enumerate(unique_names(raw_names)))
    return f, curves, scores, k, labels, names


def h3_data():
    f, load, pv = process_solar()
    x = np.column_stack([
        load / np.maximum(load.mean(axis=1, keepdims=True), 1e-9),
        pv / np.maximum(pv.mean(axis=1, keepdims=True), 1e-9),
    ])
    bundle = joblib.load(ROOT / "artifacts/behavior_ev_solar/solar_prosumer_autoencoder.joblib")
    latent = latent_from_bundle(bundle, x)
    scalar_cols = ["pv_load_ratio", "self_consumption_proxy", "self_sufficiency_proxy", "midday_export_kwh", "evening_import_kwh"]
    cluster_x = np.column_stack([latent, StandardScaler().fit_transform(f[scalar_cols])])
    scores, k, labels = screen(cluster_x)
    means = f.assign(cluster=labels).groupby("cluster").pv_load_ratio.mean()
    high = int(means.idxmax())
    names = {raw: ("高PV渗透／外送型" if raw == high else "高负荷／较低PV渗透型") for raw in means.index}
    names = dict(zip(names, unique_names(list(names.values()))))
    return f, load, pv, scores, k, labels, names


def battery_cluster_x(daily: pd.DataFrame, cubes: list[np.ndarray], bundle_path: Path, extra_cols: list[str]):
    x = normalize_channels(cubes)
    bundle = joblib.load(bundle_path)
    latent = latent_from_bundle(bundle, x)
    extra = daily[extra_cols].replace([np.inf, -np.inf], np.nan).fillna(0)
    return np.column_stack([latent, StandardScaler().fit_transform(extra)])


def battery_names(daily: pd.DataFrame, labels: np.ndarray, hclass: str) -> dict[int, str]:
    d = daily.assign(cluster=labels)
    s = d.groupby("cluster").agg(
        pv=("pv_kwh", "mean"), throughput=("battery_throughput_kwh", "mean"),
        night=("night_charge_share", "mean"), overlap=("pv_charge_overlap", "mean"),
    )
    names: dict[int, str] = {}
    if hclass == "H5":
        low = int(s.throughput.idxmin())
        high_night = int(s.drop(index=low).night.idxmax()) if len(s) > 1 else low
        for raw in s.index:
            names[int(raw)] = "低循环／备用型" if raw == low else ("夜充—日放型" if raw == high_night else "负荷跟随／削峰型")
    else:
        high_pv = int((s.pv * (0.5 + s.overlap)).idxmax())
        low_pv = int(s.pv.idxmin())
        for raw in s.index:
            names[int(raw)] = "PV充电—晚间放电型" if raw == high_pv else ("低PV／电网支撑型" if raw == low_pv else "混合时序控制型")
    return dict(zip(names, unique_names(list(names.values()))))


def make_report(results: dict, catalog: pd.DataFrame):
    lines = [
        "# H1–H7清晰可分行为筛选", "",
        f"筛选规则：在K=2–5中选择满足每簇至少5%样本的最高轮廓系数；`silhouette >= {CLEAR_THRESHOLD:.2f}`称为A级清晰可分。H3的K=2轮廓系数仅0.296，且两组曲线形状与PV自用率接近，因此不再细分，合并为一个普通住宅＋PV物理行为类。H4因反事实、H7因仅4户，不作为稳定用户子类。", "",
        "| 类别 | 最佳K | 最佳轮廓系数 | 结论 | 保留子类 |", "|---|---:|---:|---|---|",
    ]
    for hid in [f"H{i}" for i in range(1, 8)]:
        r = results[hid]
        k = "—" if r.get("best_k") is None else str(r["best_k"])
        score = "—" if r.get("best_score") is None else f"{r['best_score']:.3f}"
        names = "；".join(r.get("names", [])) or "不保留"
        lines.append(f"| {hid} | {k} | {score} | {r['decision']} | {names} |")
    lines += ["", "## 保留类别的信号特征", "",
              "| 类别 | 子类 | 样本 | 主信号峰值 | 充电峰 | 放电峰 | 日充电 | 日放电 |",
              "|---|---|---:|---|---|---|---:|---:|"]
    for _, row in catalog.iterrows():
        def cell(key):
            value = row[key]
            return "—" if pd.isna(value) else str(value)
        lines.append(f"| {row['class']} | {row['subtype']} | {int(row['samples'])} | {cell('main_peak')} | {cell('charge_peak')} | {cell('discharge_peak')} | {cell('daily_charge_kwh')} | {cell('daily_discharge_kwh')} |")
    lines += ["", "## H3 PV边界类型", "",
              f"H3统一为“{H3_NAME}”。H3没有电池，不能称为充电/放电；应表达为PV发电、家庭自用、电网购电和剩余PV外送。负净负荷表示PV外送。", "",
              "说明：轮廓系数衡量同类紧密和异类分离程度；这是保守的工程筛选门槛，不是普适统计定律。H5的类别是日运行工况，不应表述为人口学偏好。"]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def build_catalog(data: dict, results: dict) -> pd.DataFrame:
    rows = []
    for hid in ("H1", "H2", "H3", "H5"):
        if not results[hid]["accepted"]:
            continue
        item = data[hid]
        groups = [(None, H3_NAME)] if hid == "H3" else list(item["names"].items())
        for raw, name in groups:
            mask = np.ones(len(item["labels"]), dtype=bool) if raw is None else item["labels"] == raw
            row = {"class": hid, "subtype": name, "samples": int(mask.sum()),
                   "main_peak": np.nan, "charge_peak": np.nan, "discharge_peak": np.nan,
                   "daily_charge_kwh": np.nan, "daily_discharge_kwh": np.nan}
            if hid == "H1":
                curve = item["curves"][mask].mean(axis=0)
                row["main_peak"] = f"负荷 {int(np.argmax(curve))}:00"
            elif hid == "H2":
                curve = item["curves"][mask].mean(axis=0)
                row["main_peak"] = f"EV {int(np.argmax(curve))}:00"
                row["charge_peak"] = f"{int(np.argmax(curve))}:00"
            elif hid == "H3":
                load = item["load"][mask].mean(axis=0)
                pv = item["pv"][mask].mean(axis=0)
                net = load - pv
                row["main_peak"] = f"PV {int(np.argmax(pv))}:00；外送 {int(np.argmin(net))}:00"
            else:
                charge = item["cubes"][2][mask].mean(axis=0)
                discharge = item["cubes"][3][mask].mean(axis=0)
                row["main_peak"] = f"电池循环"
                row["charge_peak"] = f"{int(np.argmax(charge))}:00"
                row["discharge_peak"] = f"{int(np.argmax(discharge))}:00"
                row["daily_charge_kwh"] = round(float(item["daily"].loc[mask, "charge_kwh"].mean()), 2)
                row["daily_discharge_kwh"] = round(float(item["daily"].loc[mask, "discharge_kwh"].mean()), 2)
            rows.append(row)
    return pd.DataFrame(rows)


def build_h3_catalog(data: dict) -> pd.DataFrame:
    item=data["H3"]; f=item["features"]; labels=item["labels"]
    rows=[]
    for raw,name in [(None,H3_NAME)]:
        mask=np.ones(len(labels),dtype=bool); load=item["load"][mask].mean(axis=0); pv=item["pv"][mask].mean(axis=0); net=load-pv
        rows.append({
            "subtype":name,"homes":int(mask.sum()),
            "daily_load_kwh":float(f.loc[mask,"daily_load_kwh"].mean()),
            "daily_pv_kwh":float(f.loc[mask,"daily_pv_kwh"].mean()),
            "pv_load_ratio":float(f.loc[mask,"pv_load_ratio"].mean()),
            "self_consumption_proxy":float(f.loc[mask,"self_consumption_proxy"].mean()),
            "self_sufficiency_proxy":float(f.loc[mask,"self_sufficiency_proxy"].mean()),
            "midday_export_kwh":float(f.loc[mask,"midday_export_kwh"].mean()),
            "evening_import_kwh":float(f.loc[mask,"evening_import_kwh"].mean()),
            "pv_peak_hour":int(np.argmax(pv)),"export_peak_hour":int(np.argmin(net)),
        })
    return pd.DataFrame(rows)


def make_figures(data: dict, results: dict):
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"], "axes.unicode_minus": False})
    colors = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#56B4E9"]
    hours = np.arange(24)

    # Fig37: screening audit
    ids = [f"H{i}" for i in range(1, 8)]
    scores = [results[h].get("best_score") or 0 for h in ids]
    accepted = [results[h]["accepted"] for h in ids]
    fig, ax = plt.subplots(figsize=(10.2, 5.6))
    bar_colors = ["#E69F00" if h == "H3" else ("#009E73" if ok else "#B8B8B8") for h,ok in zip(ids,accepted)]
    bars = ax.bar(ids, scores, color=bar_colors)
    ax.axhline(CLEAR_THRESHOLD, color="#D55E00", ls="--", lw=2, label=f"清晰门槛 {CLEAR_THRESHOLD:.2f}")
    for b, h, s in zip(bars, ids, scores):
        text = "N/A" if results[h].get("best_score") is None else f"{s:.3f}\nK={results[h]['best_k']}"
        ax.text(b.get_x()+b.get_width()/2, max(s, .01)+.012, text, ha="center", va="bottom")
    ax.set(title="H1–H7行为子类的可分性筛选", ylabel="最佳轮廓系数", ylim=(0, max(.65, max(scores)+.10)))
    handles=[Patch(facecolor="#009E73",label="A级清晰子类"),Patch(facecolor="#E69F00",label="H3合并为一类"),Patch(facecolor="#B8B8B8",label="不保留")]
    handles += ax.get_legend_handles_labels()[0]
    ax.grid(axis="y", alpha=.18); ax.legend(handles=handles,frameon=False,ncol=2)
    fig.tight_layout(); fig.savefig(FIGURES / "Fig37_clear_pattern_screening.png", dpi=240); plt.close(fig)

    # Fig38: retained non-battery signals
    retained = [h for h in ("H1", "H2", "H3") if results[h]["accepted"]]
    if retained:
        fig, axes = plt.subplots(len(retained), 1, figsize=(11.5, 3.5*len(retained)), squeeze=False)
        for ax, hid in zip(axes[:, 0], retained):
            item = data[hid]
            labels = item["labels"]
            groups=[(None,H3_NAME)] if hid=="H3" else list(item["names"].items())
            for raw, name in groups:
                m = np.ones(len(labels),dtype=bool) if raw is None else labels == raw
                if hid == "H3":
                    load = item["load"][m].mean(axis=0); pv = item["pv"][m].mean(axis=0)
                    ax.plot(hours, load, lw=2.2, color="#444444", label=f"{name}：负荷")
                    ax.plot(hours, pv, lw=2.2, ls="--", color="#E69F00", label=f"{name}：PV")
                else:
                    curve = item["curves"][m].mean(axis=0)
                    if hid == "H1": curve = curve * 100
                    ax.plot(hours, curve, lw=2.8, color=colors[raw], label=f"{name}（n={m.sum()}）")
            ylabel = "日用电占比（%）" if hid == "H1" else ("EV充电功率（kW/桩）" if hid == "H2" else "功率（kW/户）")
            ax.set(title=f"{hid} 清晰保留的信号原型", ylabel=ylabel, xticks=[0,4,8,12,16,20,23]); ax.axhline(0,color="black",lw=.7); ax.grid(alpha=.18); ax.legend(frameon=False,ncol=2,fontsize=8)
        axes[-1,0].set_xlabel("小时")
        fig.tight_layout(); fig.savefig(FIGURES / "Fig38_clear_load_ev_pv_patterns.png", dpi=240); plt.close(fig)

    # Fig39: battery charge/discharge with explicit sign convention
    retained_battery = [h for h in ("H5", "H6") if results[h]["accepted"]]
    panels = sum(results[h]["best_k"] for h in retained_battery)
    if panels:
        fig, axes = plt.subplots(len(retained_battery), max(results[h]["best_k"] for h in retained_battery), figsize=(15, 4.2*len(retained_battery)), squeeze=False, sharex=True)
        for row, hid in enumerate(retained_battery):
            item = data[hid]; labels=item["labels"]
            for col, (raw, name) in enumerate(item["names"].items()):
                ax=axes[row,col]; m=labels==raw
                load=item["cubes"][0][m].mean(axis=0); pv=item["cubes"][1][m].mean(axis=0)
                charge=item["cubes"][2][m].mean(axis=0); discharge=item["cubes"][3][m].mean(axis=0)
                ax.plot(hours, load, color="#444", lw=2.3, label="住宅负荷")
                if pv.max() > .01: ax.plot(hours, pv, color="#E69F00", lw=2.3, label="PV")
                ax.fill_between(hours, 0, charge, color="#0072B2", alpha=.55, label="电池充电（+）")
                ax.fill_between(hours, 0, -discharge, color="#009E73", alpha=.55, label="电池放电（−）")
                peak_c=int(np.argmax(charge)); peak_d=int(np.argmax(discharge))
                ax.axvline(peak_c,color="#0072B2",ls=":",lw=1); ax.axvline(peak_d,color="#009E73",ls=":",lw=1)
                ax.set_title(f"{hid} {name}\n充电峰{peak_c}:00｜放电峰{peak_d}:00｜n={m.sum()}家庭日")
                ax.axhline(0,color="black",lw=.8); ax.grid(alpha=.18)
                if col==0: ax.set_ylabel("kWh/h（充电正、放电负）")
                if row==len(retained_battery)-1: ax.set_xlabel("小时")
            for col in range(len(item["names"]), axes.shape[1]): axes[row,col].axis("off")
        axes[0,min(axes.shape[1]-1, len(data[retained_battery[0]]["names"])-1)].legend(frameon=False,fontsize=8)
        fig.suptitle("清晰可分的住宅电池充放电信号", weight="bold")
        fig.tight_layout(); fig.savefig(FIGURES / "Fig39_clear_battery_charge_discharge_patterns.png", dpi=240); plt.close(fig)

    # Fig40: H3 is one physical class; distinguish grid import from PV export.
    item=data["H3"]
    load=item["load"].mean(axis=0); pv=item["pv"].mean(axis=0); net=load-pv
    fig,ax=plt.subplots(1,1,figsize=(10.5,5.0))
    ax.plot(hours,load,color="#444",lw=2.5,label="家庭用电")
    ax.plot(hours,pv,color="#E69F00",lw=2.7,label="PV发电")
    ax.plot(hours,net,color="#7B2CBF",lw=2.2,label="净并网功率＝负荷−PV")
    ax.fill_between(hours,0,net,where=net>=0,color="#D55E00",alpha=.28,label="电网购电（+）")
    ax.fill_between(hours,0,net,where=net<0,color="#009E73",alpha=.32,label="PV剩余外送（−）")
    ax.axhline(0,color="black",lw=.8)
    ax.set_title(f"H3 {H3_NAME}\nn={len(item['labels'])}户｜PV峰{int(np.argmax(pv))}:00｜外送峰{int(np.argmin(net))}:00")
    ax.set(xlabel="小时",ylabel="平均功率（kW/户）",xticks=[0,4,8,12,16,20,23]); ax.grid(alpha=.18)
    ax.legend(frameon=False,fontsize=9,ncol=2)
    fig.suptitle("H3 普通住宅＋PV：一个统一的自用、购电与余电外送模式",weight="bold")
    fig.tight_layout(); fig.savefig(FIGURES/"Fig40_h3_pv_import_export_patterns.png",dpi=240); plt.close(fig)

    # Fig41: publication-style four-panel comparison of the seven retained profiles.
    # The value at 24:00 closes the daily cycle by repeating the 00:00 value.
    smooth_hours=np.linspace(0,24,193)
    def smooth_daily(curve):
        filtered=gaussian_filter1d(np.asarray(curve,float),sigma=.55,mode="wrap")
        closed=np.r_[filtered,float(filtered[0])]
        return PchipInterpolator(np.arange(25),closed)(smooth_hours)

    h1=data["H1"]; kw_cols=[f"h{h:02d}_kw" for h in range(24)]
    h1_kw=h1["features"][kw_cols].to_numpy(float)
    h1_curve=h1_kw.mean(axis=0)

    h2=data["H2"]; h2_profiles=[]
    h2_short={"凌晨集中／延迟充电型":"Delayed overnight","晚间至深夜充电型":"Late evening"}
    for raw,name in h2["names"].items():
        mask=h2["labels"]==raw
        h2_profiles.append((h2_short[name],h2["curves"][mask].mean(axis=0)))

    h3=data["H3"]; h3_load=h3["load"].mean(axis=0); h3_pv=h3["pv"].mean(axis=0); h3_net=h3_load-h3_pv
    h5=data["H5"]; h5_profiles=[]
    h5_short={"夜充—日放型":"Night cycle","低循环／备用型":"Low cycling"}
    for raw,name in h5["names"].items():
        mask=h5["labels"]==raw
        household_load=h5["cubes"][0][mask].mean(axis=0)
        net_battery=h5["cubes"][2][mask].mean(axis=0)-h5["cubes"][3][mask].mean(axis=0)
        net_grid=h5["cubes"][4][mask].mean(axis=0)-h5["cubes"][5][mask].mean(axis=0)
        h5_profiles.append((h5_short[name],household_load,net_battery,net_grid))

    plt.rcParams.update({
        "font.family":"Arial","font.size":9.5,"axes.titlesize":10,"axes.labelsize":9.5,
        "xtick.labelsize":9,"ytick.labelsize":9,"legend.fontsize":8.5,
        "axes.linewidth":.8,"lines.linewidth":1.4,
    })
    fig,axes=plt.subplots(2,2,figsize=(7.2,5.6),sharex=True,sharey=True)
    all_curves=[h1_curve]+[curve for _,curve in h2_profiles]+[h3_load,h3_pv,h3_net]
    for _,load,battery,grid in h5_profiles: all_curves.extend([load,battery,grid])
    shared_ylim=(np.floor((min(float(np.min(x)) for x in all_curves)-.1)*2)/2,
                 np.ceil((max(float(np.max(x)) for x in all_curves)+.1)*2)/2)
    load_color="#7A3E9D"; ev_color="#F28E00"; pv_color="#D62728"; grid_color="#0057B8"; battery_color="#008A3B"
    mode_styles=("-",(0,(4,2)))
    yticks=np.arange(np.ceil(shared_ylim[0]*2)/2,shared_ylim[1]+.01,.5)
    for ax in axes.ravel():
        ax.set(xlim=(0,24),ylim=shared_ylim,xticks=[0,6,12,18,24],yticks=yticks)
        ax.axhline(0,color="#5A5A5A",lw=.65,zorder=0)
        ax.grid(False)
        for spine in ax.spines.values(): spine.set_visible(True); spine.set_linewidth(.8)
        ax.tick_params(direction="out",length=3,width=.7,top=False,right=False)

    ax=axes[0,0]
    ax.plot(smooth_hours,smooth_daily(h1_curve),color=load_color,label="Load")
    ax.text(.025,.965,"(a) Conventional",transform=ax.transAxes,ha="left",va="top",fontsize=8.5)
    ax.legend(loc="upper right",frameon=False,handlelength=1.8,fontsize=8.5)

    ax=axes[0,1]
    for (label,curve),style in zip(h2_profiles,mode_styles):
        ax.plot(smooth_hours,smooth_daily(curve),color=ev_color,ls=style)
    ax.text(.025,.965,"(b) EV",transform=ax.transAxes,ha="left",va="top",fontsize=8.5)
    ev_signal_legend=ax.legend(
        handles=[Line2D([0],[0],color=ev_color,ls="-",label="EV charging")],
        loc="upper right",frameon=False,handlelength=1.8,fontsize=8.5,
    )
    ax.add_artist(ev_signal_legend)
    charge_handles=[
        Line2D([0],[0],color="#000000",ls=mode_styles[0],label="Delayed overnight"),
        Line2D([0],[0],color="#000000",ls=mode_styles[1],label="Late evening"),
    ]
    ax.legend(handles=charge_handles,loc="upper right",bbox_to_anchor=(.985,.895),frameon=False,handlelength=1.8,fontsize=8.5)

    ax=axes[1,0]
    ax.plot(smooth_hours,smooth_daily(h3_load),color=load_color,label="Load")
    ax.plot(smooth_hours,smooth_daily(h3_pv),color=pv_color,ls="-",label="PV")
    ax.plot(smooth_hours,smooth_daily(h3_net),color=grid_color,label="Grid")
    ax.text(.025,.965,"(c) Conventional + PV",transform=ax.transAxes,ha="left",va="top",fontsize=8.5)
    ax.legend(loc="upper right",frameon=False,handlelength=1.8,fontsize=8.5)

    ax=axes[1,1]
    for (label,load,battery,grid),style in zip(h5_profiles,mode_styles):
        ax.plot(smooth_hours,smooth_daily(load),color=load_color,ls=style)
        ax.plot(smooth_hours,smooth_daily(battery),color=battery_color,ls=style)
        ax.plot(smooth_hours,smooth_daily(grid),color=grid_color,ls=style)
    ax.text(.025,.965,"(d) Conventional + Battery",transform=ax.transAxes,ha="left",va="top",fontsize=8.5)
    signal_handles=[
        Line2D([0],[0],color=load_color,ls="-",label="Load"),
        Line2D([0],[0],color=battery_color,ls="-",label="Battery"),
        Line2D([0],[0],color=grid_color,ls="-",label="Grid"),
    ]
    signal_legend=ax.legend(handles=signal_handles,loc="upper right",bbox_to_anchor=(.985,.915),ncol=3,frameon=False,handlelength=1.5,columnspacing=.75,borderpad=.15,fontsize=8.5)
    ax.add_artist(signal_legend)
    pattern_handles=[
        Line2D([0],[0],color="#000000",ls=mode_styles[0],label="Night cycle"),
        Line2D([0],[0],color="#000000",ls=mode_styles[1],label="Low cycling"),
    ]
    ax.legend(handles=pattern_handles,loc="upper right",bbox_to_anchor=(.985,.805),ncol=2,frameon=False,handlelength=1.6,columnspacing=.9,borderpad=.15,fontsize=8.5)
    ax.text(.98,.04,"+ Charge   − Discharge",transform=ax.transAxes,ha="right",va="bottom",fontsize=8.5,color="#000000")

    fig.supxlabel("Time of day (h)",y=.025,fontsize=9.5)
    fig.supylabel("Mean power (kW)",x=.02,fontsize=9.5)
    fig.subplots_adjust(left=.105,right=.985,bottom=.12,top=.97,wspace=.11,hspace=.11)
    output=FIGURES/"Fig41_four_panel_energy_patterns_en"
    fig.savefig(output.with_suffix(".png"),dpi=400,facecolor="white")
    fig.savefig(output.with_suffix(".pdf"),bbox_inches="tight",facecolor="white")
    fig.savefig(output.with_suffix(".svg"),bbox_inches="tight",facecolor="white")
    plt.close(fig)


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    results: dict = {}

    f1,c1,s1,k1,l1,n1=h1_data(); data["H1"]={"features":f1,"curves":c1,"labels":l1,"names":n1}
    f2,c2,s2,k2,l2,n2=h2_data(); data["H2"]={"features":f2,"curves":c2,"labels":l2,"names":n2}
    f3,load3,pv3,s3,k3,l3,n3=h3_data(); data["H3"]={"features":f3,"load":load3,"pv":pv3,"labels":l3,"names":n3}

    hourly,_,_=load_storenet()
    for hid in ("H5","H6"):
        daily,_,cubes,_=storenet_daily(hourly,hid)
        extras=["load_kwh","pv_kwh","battery_throughput_kwh","grid_import_kwh","export_kwh","soc_swing","night_charge_share","evening_discharge_share"]
        cx=battery_cluster_x(daily,cubes,ROOT/f"artifacts/h1_h7_behavior/{hid.lower()}_battery_autoencoder.joblib",extras)
        scores,k,labels=screen(cx); names=battery_names(daily,labels,hid)
        data[hid]={"daily":daily,"cubes":cubes,"labels":labels,"names":names}; locals()[f"s{hid[1:]}"]=scores; locals()[f"k{hid[1:]}"]=k
        results[hid]={"scores":scores,"best_k":k,"best_score":scores[k]}

    _,_,d7,_,_,c7,_=load_dingle()
    extras7=["base_ev_kwh","pv_kwh","battery_throughput_kwh","grid_import_kwh","export_kwh","heatpump_kwh","ev_kwh"]
    cx7=battery_cluster_x(d7,c7,ROOT/"artifacts/h1_h7_behavior/h7_joint_autoencoder.joblib",extras7)
    s7,k7,l7=screen(cx7)

    preliminary={"H1":(s1,k1,n1),"H2":(s2,k2,n2),"H3":(s3,k3,n3)}
    for hid,(scores,k,names) in preliminary.items(): results[hid]={"scores":scores,"best_k":k,"best_score":scores[k],"names":list(names.values())}
    for hid in ("H5","H6"): results[hid]["names"]=list(data[hid]["names"].values())
    results["H4"]={"scores":{},"best_k":None,"best_score":None,"names":[],"accepted":False,"decision":"不保留：反事实派生，不是独立实测用户类"}
    results["H7"]={"scores":s7,"best_k":k7,"best_score":s7[k7],"names":[],"accepted":False,"decision":"不保留：仅4户，分离可能是住户身份或季节"}
    for hid in ("H1","H2","H3","H5","H6"):
        accepted=results[hid]["best_score"]>=CLEAR_THRESHOLD or hid=="H3"
        results[hid]["accepted"]=accepted
        results[hid]["decision"]=("合并为单一PV物理行为类：K=2分群不够清晰" if hid=="H3" else ("A级清晰保留" if accepted else "不保留：低于清晰门槛"))
        if hid=="H3": results[hid]["names"]=[H3_NAME]
        if not accepted: results[hid]["names"]=[]

    catalog=build_catalog(data,results)
    catalog.to_csv(ARTIFACTS/"clear_pattern_catalog.csv",index=False,encoding="utf-8-sig")
    h3_catalog=build_h3_catalog(data)
    h3_catalog.to_csv(ARTIFACTS/"h3_pv_behavior_catalog.csv",index=False,encoding="utf-8-sig")
    make_report(results,catalog); make_figures(data,results)
    serial={h:{k:v for k,v in r.items() if k!="scores"}|{"silhouette_by_k":{str(k):v for k,v in r.get("scores",{}).items()}} for h,r in results.items()}
    (ARTIFACTS/"clear_pattern_screening.json").write_text(json.dumps(serial,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(serial,ensure_ascii=True,indent=2))


if __name__=="__main__": main()
