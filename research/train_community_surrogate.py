from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core_microgrid.community import (  # noqa: E402
    FEATURES, TARGETS, CommunityScenario, generate_community_cases, load_archetypes,
    scenario_features, simulate_community,
)
from core_microgrid.community_ml import augment  # noqa: E402

SEED = 20261210
OUT = ROOT / "artifacts" / "community_v2"
FIG = ROOT / "reports" / "figures"
COLORS = ["#0B3954", "#087E8B", "#5BC0BE", "#F4D35E", "#EE964B", "#C44536"]


def config() -> None:
    plt.rcParams.update({"figure.dpi": 150, "savefig.dpi": 220, "font.family": "sans-serif",
                         "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": .18, "legend.frameon": False})


def train(cases: pd.DataFrame) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray, np.ndarray, MLPRegressor]:
    raw = cases[FEATURES].to_numpy(float); X = augment(raw); y = cases[TARGETS].to_numpy(float)
    train_idx, test_idx = train_test_split(np.arange(len(X)), test_size=.20, random_state=SEED)
    xs, ys = StandardScaler(), StandardScaler()
    Xt = xs.fit_transform(X[train_idx]); yt = ys.fit_transform(y[train_idx])
    model = MLPRegressor(hidden_layer_sizes=(128, 96, 64), activation="relu", alpha=4e-4,
                         learning_rate_init=.0015, max_iter=850, early_stopping=True,
                         validation_fraction=.15, n_iter_no_change=35, random_state=SEED)
    model.fit(Xt, yt)
    pred = ys.inverse_transform(model.predict(xs.transform(X[test_idx])))
    metrics = {}
    for i, target in enumerate(TARGETS):
        metrics[target] = {"mae": float(mean_absolute_error(y[test_idx, i], pred[:, i])),
                           "rmse": float(mean_squared_error(y[test_idx, i], pred[:, i])**.5),
                           "r2": float(r2_score(y[test_idx, i], pred[:, i]))}
    metadata = {"version": "2.0.0", "created_at": datetime.now(timezone.utc).isoformat(),
                "model": "sklearn MLPRegressor multi-output neural surrogate",
                "training_rows": int(len(train_idx)), "test_rows": int(len(test_idx)),
                "features": FEATURES, "derived_features": 16, "targets": TARGETS,
                "iterations": int(model.n_iter_), "random_seed": SEED, "metrics": metrics,
                "truth_source": "deterministic 15-minute Python physics simulation; synthetic scenarios",
                "result_source": "NEURAL_NETWORK_APPROXIMATION"}
    bundle = {"model": model, "x_scaler": xs, "y_scaler": ys, "metadata": metadata}
    joblib.dump(bundle, OUT / "community_surrogate.joblib")
    (OUT / "community_surrogate.metrics.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return bundle, y[test_idx], pred, train_idx, test_idx, model


def predict(bundle: dict, scenarios: list[CommunityScenario]) -> np.ndarray:
    raw = np.asarray([scenario_features(s) for s in scenarios], float)
    scaled = bundle["model"].predict(bundle["x_scaler"].transform(augment(raw)))
    return bundle["y_scaler"].inverse_transform(scaled)


def savefig(n: int, slug: str) -> str:
    p = FIG / f"Fig{n:02d}_{slug}.png"; plt.tight_layout(); plt.savefig(p, bbox_inches="tight", facecolor="white"); plt.close()
    return str(p.relative_to(ROOT))


def architecture_figure(manifest: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(13, 7)); ax.set_xlim(0, 13); ax.set_ylim(0, 7); ax.axis("off")
    def box(x, y, w, h, text, color):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=.12", fc=color, ec="#16324F", lw=1.5)
        ax.add_patch(p); ax.text(x+w/2, y+h/2, text, ha="center", va="center", fontsize=11, weight="bold")
    box(.4, 4.9, 2.1, 1.0, "Households\n4 learned archetypes", "#DFF3F2")
    box(.4, 3.2, 2.1, 1.0, "PV array\nweather-driven", "#FFF0B8")
    box(4.0, 5.3, 2.0, 1.0, "Battery pack\nSOC + limits", "#D7ECF6")
    box(4.0, 3.6, 2.0, 1.0, "Fuel cell\nH₂ + efficiency", "#DFF3F2")
    box(4.0, 1.9, 2.0, 1.0, "Diesel genset\nfuel + minimum load", "#F8D9CF")
    box(7.5, 3.6, 2.2, 1.1, "Community AC bus\n15-min balance", "#C7E7E5")
    box(10.7, 3.6, 1.8, 1.1, "Utility grid\nprice + outage", "#E5E7EB")
    for a, b in [((2.5,5.4),(7.5,4.15)),((2.5,3.7),(7.5,4.15)),((6,5.8),(7.5,4.3)),((6,4.1),(7.5,4.1)),((6,2.4),(7.5,3.9)),((9.7,4.15),(10.7,4.15))]:
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle="<->",mutation_scale=14,lw=1.6,color="#355C7D"))
    ax.text(6.5, 6.65, "CORE community microgrid: executed Python physics model / Simulink-equivalent specification", ha="center", fontsize=16, weight="bold")
    ax.text(6.5, .65, "Numerical truth is generated by deterministic energy balance. The neural network only approximates the mapped outputs.", ha="center", fontsize=10.5)
    manifest.append({"number": 13, "file": savefig(13, "community_microgrid_architecture"), "title_en": "Community microgrid architecture", "title_zh": "社区微电网系统架构"})


def results_figures(bundle: dict, cases: pd.DataFrame, y_true: np.ndarray, pred: np.ndarray,
                    model: MLPRegressor, archetypes: np.ndarray, speed: dict) -> list[dict]:
    manifest: list[dict] = []; architecture_figure(manifest)
    base = CommunityScenario(outage_start_hour=17, outage_duration_h=5, control_mode="resilience")
    result = simulate_community(base, archetypes); t = result["timeseries"]
    # 14 dispatch
    plt.figure(figsize=(12, 6));
    for col, label, color in [("load_kw","Load","#0B3954"),("pv_kw","PV","#F4D35E"),("grid_import_kw","Grid import","#6B7280"),("fuel_cell_kw","Fuel cell","#087E8B"),("diesel_kw","Diesel","#C44536")]:
        plt.plot(t.time_h, t[col], lw=2, label=label, color=color)
    plt.axvspan(17, 22, color="#C44536", alpha=.09, label="Grid outage")
    plt.title("Representative 24-hour dispatch under a five-hour outage"); plt.xlabel("Hour"); plt.ylabel("Power (kW)"); plt.legend(ncol=3)
    manifest.append({"number": 14, "file": savefig(14,"representative_dispatch"), "title_en": "Representative dispatch", "title_zh": "典型工况调度结果"})
    # 15 supply mix
    plt.figure(figsize=(12, 6)); supply = np.vstack([t.pv_kw.clip(upper=t.load_kw), t.battery_discharge_kw, t.fuel_cell_kw, t.diesel_kw, t.grid_import_kw])
    plt.stackplot(t.time_h, supply, labels=["PV used","Battery","Fuel cell","Diesel","Grid"], colors=["#F4D35E","#5BC0BE","#087E8B","#C44536","#A7A9AC"], alpha=.9)
    plt.plot(t.time_h, t.load_kw, color="#0B3954", lw=2.2, label="Load"); plt.title("Supply mix and community load"); plt.xlabel("Hour"); plt.ylabel("Power (kW)"); plt.legend(ncol=3)
    manifest.append({"number": 15, "file": savefig(15,"supply_mix"), "title_en": "Energy supply mix", "title_zh": "能源供应构成"})
    # 16 resilience
    fig, ax = plt.subplots(figsize=(12, 5.8)); ax.plot(t.time_h, t.soc*100, color="#087E8B", lw=2.8, label="Battery SOC")
    ax.set_ylabel("SOC (%)"); ax.set_xlabel("Hour"); ax.axvspan(17,22,color="#C44536",alpha=.09)
    ax2=ax.twinx(); ax2.fill_between(t.time_h,0,t.unserved_kw,color="#C44536",alpha=.55,label="Unserved load"); ax2.set_ylabel("Unserved load (kW)")
    ax.set_title("Battery state of charge and resilience during outage")
    lines=ax.get_lines()+ax2.collections; ax.legend(lines,["Battery SOC","Unserved load"],loc="best")
    manifest.append({"number": 16, "file": savefig(16,"outage_resilience"), "title_en": "Outage resilience", "title_zh": "停电韧性与电池状态"})
    # 17 scenario comparison
    scenarios=[replace(base,outage_duration_h=0,control_mode="economic"),base,replace(base,pv_capacity_kw=180,battery_capacity_kwh=360),replace(base,diesel_capacity_kw=0,fuel_cell_capacity_kw=60,control_mode="low_carbon")]
    labels=["Grid connected","5 h outage","More PV + battery","Low-carbon backup"]
    vals=[simulate_community(s,archetypes)["summary"] for s in scenarios]
    fig,axs=plt.subplots(1,3,figsize=(14,4.7)); keys=[("operating_cost_usd","Cost ($)"),("unserved_energy_kwh","Unserved (kWh)"),("co2_kg","CO₂ (kg)")]
    for ax,(key,title) in zip(axs,keys): ax.bar(labels,[v[key] for v in vals],color=COLORS[:4]); ax.set_title(title); ax.tick_params(axis="x",rotation=30)
    fig.suptitle("Operating-condition comparison",fontweight="bold",fontsize=15)
    manifest.append({"number": 17, "file": savefig(17,"scenario_comparison"), "title_en": "Operating-condition comparison", "title_zh": "不同运行工况对比"})
    # 18 training curve
    plt.figure(figsize=(9.5,5.4)); plt.semilogy(np.arange(1,len(model.loss_curve_)+1),model.loss_curve_,color="#087E8B",lw=2.5)
    plt.title("Neural surrogate training loss"); plt.xlabel("Iteration"); plt.ylabel("Scaled multi-output MSE")
    manifest.append({"number":18,"file":savefig(18,"surrogate_training_curve"),"title_en":"Surrogate training curve","title_zh":"代理模型训练曲线"})
    # 19 metrics
    r2s=[r2_score(y_true[:,i],pred[:,i]) for i in range(len(TARGETS))]
    plt.figure(figsize=(12,5.5)); bars=plt.bar(np.arange(len(TARGETS)),r2s,color=["#087E8B" if x>=.9 else "#EE964B" if x>=.7 else "#C44536" for x in r2s])
    plt.axhline(.9,color="#555",ls="--",lw=1); plt.ylim(min(-.1,min(r2s)-.05),1.03); plt.xticks(np.arange(len(TARGETS)),[x.replace("_","\n") for x in TARGETS],rotation=0,fontsize=8); plt.ylabel("Test R²"); plt.title("Held-out surrogate accuracy by output")
    for b,v in zip(bars,r2s): plt.text(b.get_x()+b.get_width()/2,v+.015,f"{v:.3f}",ha="center",fontsize=8,rotation=90 if v<.5 else 0)
    manifest.append({"number":19,"file":savefig(19,"surrogate_r2"),"title_en":"Held-out R² by output","title_zh":"各输出测试集 R²"})
    # 20 parity selected outputs
    selected=[0,1,2,3,4,11]; fig,axs=plt.subplots(2,3,figsize=(13,9))
    for ax,i in zip(axs.flat,selected):
        ax.scatter(y_true[:,i],pred[:,i],s=10,alpha=.35,color="#087E8B"); lo=min(y_true[:,i].min(),pred[:,i].min()); hi=max(y_true[:,i].max(),pred[:,i].max()); ax.plot([lo,hi],[lo,hi],"--",color="#C44536"); ax.set_title(TARGETS[i].replace("_"," ")); ax.set_xlabel("Physics truth"); ax.set_ylabel("NN prediction")
    fig.suptitle("Physics simulation versus neural surrogate on held-out cases",fontsize=15,fontweight="bold")
    manifest.append({"number":20,"file":savefig(20,"surrogate_parity"),"title_en":"Surrogate parity plots","title_zh":"物理真值与代理预测一致性"})
    # 21 residuals
    fig,axs=plt.subplots(2,3,figsize=(13,8.5))
    for ax,i in zip(axs.flat,selected): ax.hist(pred[:,i]-y_true[:,i],bins=45,color="#5BC0BE",edgecolor="white"); ax.axvline(0,color="#C44536",ls="--"); ax.set_title(TARGETS[i].replace("_"," ")); ax.set_xlabel("Prediction error")
    fig.suptitle("Held-out residual distributions",fontsize=15,fontweight="bold")
    manifest.append({"number":21,"file":savefig(21,"surrogate_residuals"),"title_en":"Prediction residuals","title_zh":"代理模型预测残差"})
    # 22 speed
    plt.figure(figsize=(8.5,5.3)); vals2=[speed["physics_cases_per_second"],speed["surrogate_cases_per_second"]]; bars=plt.bar(["Physics simulation","Neural surrogate"],vals2,color=["#0B3954","#5BC0BE"]); plt.yscale("log"); plt.ylabel("Cases per second (log scale)"); plt.title(f"Measured inference throughput: {speed['speedup']:.0f}× speedup")
    for b,v in zip(bars,vals2): plt.text(b.get_x()+b.get_width()/2,v*1.08,f"{v:,.0f}",ha="center",weight="bold")
    manifest.append({"number":22,"file":savefig(22,"surrogate_speedup"),"title_en":"Measured surrogate speedup","title_zh":"代理模型实测速率提升"})
    # 23 sizing sensitivity
    # Use a grid-connected, dispatchable-generator-free sizing case so the
    # surface exposes the PV/battery trade-off instead of being masked by the
    # representative case's always-available fuel cell.
    sizing_base = replace(
        base,
        houses=30,
        mean_house_daily_kwh=26.0,
        solar_factor=0.78,
        fuel_cell_capacity_kw=0.0,
        fuel_cell_dispatch_fraction=0.0,
        diesel_capacity_kw=0.0,
        grid_limit_kw=250.0,
        battery_power_kw=70.0,
        initial_soc=0.35,
        outage_duration_h=0.0,
        control_mode="economic",
    )
    pv_caps=np.linspace(0,220,12); bat_caps=np.linspace(0,420,12); z=np.zeros((len(bat_caps),len(pv_caps)))
    for i,b in enumerate(bat_caps):
        for j,p in enumerate(pv_caps):
            z[i,j]=simulate_community(replace(sizing_base,pv_capacity_kw=float(p),battery_capacity_kwh=float(b)),archetypes)["summary"]["grid_import_kwh"]
    plt.figure(figsize=(9,6.4)); im=plt.imshow(z,origin="lower",aspect="auto",extent=[pv_caps.min(),pv_caps.max(),bat_caps.min(),bat_caps.max()],cmap="viridis"); plt.colorbar(im,label="Daily grid import (kWh)"); plt.xlabel("PV capacity (kW)"); plt.ylabel("Battery capacity (kWh)"); plt.title("Grid-import sensitivity to PV and battery sizing")
    manifest.append({"number":23,"file":savefig(23,"sizing_sensitivity"),"title_en":"PV–battery sizing sensitivity","title_zh":"光伏与电池容量敏感性"})
    return manifest


def main() -> None:
    config(); OUT.mkdir(parents=True,exist_ok=True); FIG.mkdir(parents=True,exist_ok=True)
    archetypes=load_archetypes(ROOT/"research"/"public_data"/"processed"/"household_features.csv")
    cases=generate_community_cases(8000,SEED,archetypes); cases.to_csv(OUT/"community_simulation_cases_SYNTHETIC.csv",index=False)
    bundle,y_true,pred,train_idx,test_idx,model=train(cases)
    bench_scenarios=[CommunityScenario(houses=8+i%25,pv_capacity_kw=30+(i%20)*7,battery_capacity_kwh=80+(i%15)*20) for i in range(600)]
    start=time.perf_counter(); [simulate_community(s,archetypes)["summary"] for s in bench_scenarios]; physics_s=time.perf_counter()-start
    start=time.perf_counter(); predict(bundle,bench_scenarios); surrogate_s=time.perf_counter()-start
    speed={"benchmark_cases":len(bench_scenarios),"physics_seconds":physics_s,"surrogate_seconds":surrogate_s,
           "physics_cases_per_second":len(bench_scenarios)/physics_s,"surrogate_cases_per_second":len(bench_scenarios)/surrogate_s,"speedup":physics_s/surrogate_s}
    bundle["metadata"]["benchmark"]=speed; joblib.dump(bundle,OUT/"community_surrogate.joblib")
    (OUT/"community_surrogate.metrics.json").write_text(json.dumps(bundle["metadata"],indent=2),encoding="utf-8")
    manifest=results_figures(bundle,cases,y_true,pred,model,archetypes,speed)
    (ROOT/"reports"/"figure_manifest_microgrid.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"cases":len(cases),"metrics":bundle["metadata"]["metrics"],"benchmark":speed,"figures":len(manifest)},indent=2))


if __name__ == "__main__":
    main()
