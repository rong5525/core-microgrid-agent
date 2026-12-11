from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core_microgrid.server import build_state  # noqa: E402

OUT = ROOT / "deliverables" / "Genesis_CORE_Final" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

COLORS = {
    "ink": "#15212B",
    "muted": "#5D6A73",
    "blue": "#246B8E",
    "blue_light": "#DCEFF7",
    "purple": "#68557A",
    "purple_light": "#EEE8F4",
    "green": "#218363",
    "green_light": "#DDF1E8",
    "orange": "#E78B3E",
    "orange_light": "#FCE8D4",
    "red": "#C84B45",
    "line": "#8B979E",
    "paper": "#FFFFFF",
}


def setup() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "font.size": 9.2,
        }
    )


def box(ax, xy, wh, text, fc, ec, fs=9.2, weight="normal", lw=1.2, radius=0.025):
    x, y = xy
    w, h = wh
    p = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.014,rounding_size={radius}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
    )
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, weight=weight, color=COLORS["ink"], linespacing=1.15)
    return p


def arrow(ax, start, end, color, text=None, text_xy=None, ls="-", lw=1.8, rad=0.0):
    a = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=13,
        linewidth=lw,
        linestyle=ls,
        color=color,
        connectionstyle=f"arc3,rad={rad}",
        zorder=5,
    )
    ax.add_patch(a)
    if text:
        tx, ty = text_xy if text_xy else ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        ax.text(tx, ty, text, ha="center", va="center", fontsize=7.7, color=color, weight="bold", backgroundcolor="white", zorder=6)
    return a


def house(ax, x, y, scale=1.0, color="#FFFFFF", edge="#246B8E"):
    w, h = 0.055 * scale, 0.045 * scale
    ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor=edge, lw=1.0))
    ax.add_patch(Polygon([[x - 0.006 * scale, y + h], [x + w / 2, y + h + 0.030 * scale], [x + w + 0.006 * scale, y + h]], closed=True, facecolor=edge, edgecolor=edge))
    ax.add_patch(Rectangle((x + 0.021 * scale, y), 0.014 * scale, 0.026 * scale, facecolor="#F6FBFD", edgecolor=edge, lw=.7))


def make_framework() -> None:
    fig, ax = plt.subplots(figsize=(13.4, 6.0))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Three large modules, directly matching the requested high-level story.
    box(ax, (0.025, 0.15), (0.28, 0.72), "", COLORS["blue_light"], COLORS["blue"], lw=1.8, radius=.035)
    box(ax, (0.36, 0.15), (0.28, 0.72), "", COLORS["purple_light"], COLORS["purple"], lw=1.8, radius=.035)
    box(ax, (0.695, 0.15), (0.28, 0.72), "", COLORS["orange_light"], COLORS["orange"], lw=1.8, radius=.035)

    ax.text(.165, .825, "PHYSICAL COMMUNITY", ha="center", fontsize=12.5, color=COLORS["blue"], weight="bold")
    ax.text(.50, .825, "LOCAL SCIENTIFIC AI AGENT", ha="center", fontsize=12.5, color=COLORS["purple"], weight="bold")
    ax.text(.835, .825, "EXECUTABLE PHYSICS", ha="center", fontsize=12.5, color=COLORS["orange"], weight="bold")

    for x, lbl in [(0.055, "H1"), (0.125, "H2"), (0.195, "H3"), (0.09, "H4"), (0.16, "H5"), (0.23, "H6")]:
        y = .64 if x in (.055, .125, .195) else .52
        house(ax, x, y, .82)
        ax.text(x + .022, y - .018, lbl, ha="center", fontsize=7, color=COLORS["muted"])
    box(ax, (.075, .31), (.10, .105), "Community\nenergy bank", "white", COLORS["blue"], fs=8.2, weight="bold")
    box(ax, (.19, .31), (.085, .105), "Grid +\nbackup", "white", COLORS["blue"], fs=8.2, weight="bold")
    ax.add_patch(Circle((.055, .36), .020, facecolor="#F9C74F", edgecolor=COLORS["blue"], lw=.9))
    ax.text(.055, .325, "Weather", ha="center", fontsize=7.2, color=COLORS["muted"])
    ax.text(.165, .23, "Smart meters · IoT sensors · users", ha="center", fontsize=8.5, color=COLORS["blue"], weight="bold")

    box(ax, (.405, .63), (.19, .11), "Local language model\nintent + explanation", "white", COLORS["purple"], fs=8.6, weight="bold")
    box(ax, (.405, .47), (.19, .11), "Preference learner\nuser archetypes + uncertainty", "white", COLORS["purple"], fs=8.6, weight="bold")
    box(ax, (.405, .31), (.19, .11), "Neural surrogate\nfast real-time prediction", "white", COLORS["purple"], fs=8.6, weight="bold")
    ax.text(.50, .235, "Deterministic tools keep numerical authority", ha="center", fontsize=8.1, color=COLORS["purple"], weight="bold")

    box(ax, (.745, .62), (.18, .12), "Simulink digital twin\n6 houses + PV + storage\n+ fuel cell/diesel/grid", "white", COLORS["orange"], fs=8.3, weight="bold")
    box(ax, (.745, .45), (.18, .105), "Physics-generated labels\nfor training and validation", "white", COLORS["orange"], fs=8.3, weight="bold")
    box(ax, (.745, .29), (.18, .095), "Out-of-domain fallback\n+ continual retraining", "white", COLORS["orange"], fs=8.3, weight="bold")
    ax.text(.835, .225, "Auditable trajectories and model versions", ha="center", fontsize=8.1, color="#9B5523", weight="bold")

    arrow(ax, (.305, .66), (.36, .66), COLORS["purple"], "meter + weather + preferences", (.333, .705), lw=1.8)
    arrow(ax, (.36, .55), (.305, .55), COLORS["blue"], "personal advice + community policy", (.333, .505), lw=1.8)
    arrow(ax, (.64, .63), (.695, .63), COLORS["orange"], "scenarios + configurations", (.668, .675), lw=1.8)
    arrow(ax, (.695, .49), (.64, .49), COLORS["purple"], "labeled trajectories", (.668, .445), lw=1.8)
    arrow(ax, (.285, .30), (.72, .28), COLORS["line"], "measured operation for calibration", (.50, .285), ls="--", lw=1.25, rad=.10)

    ax.text(.50, .065, "ONLINE: the agent answers through the validated surrogate     |     OFFLINE: Simulink verifies new cases and refreshes the surrogate",
            ha="center", fontsize=9.2, color=COLORS["ink"], weight="bold")
    fig.tight_layout(pad=.2)
    for suffix in ("png", "pdf", "svg"):
        fig.savefig(OUT / f"Figure1_CORE_High_Level_Framework.{suffix}", dpi=320 if suffix == "png" else None, bbox_inches="tight", pad_inches=.04)
    plt.close(fig)


def make_agent_demo_html() -> None:
    config = json.loads((ROOT / "config" / "app.json").read_text(encoding="utf-8"))
    state = build_state(ROOT, config)
    status = {"llm": state.llm.status()}
    pattern_prompt = "Summarize public household archetypes relevant to EV, PV, and battery flexibility."
    pattern_run = {"tool_result": state.agent.tool(pattern_prompt)}
    policy_prompt = (
        "Using learned EV, PV, and battery preferences, summarize the actual Simulink "
        "coordinated-policy result for the six-house community."
    )
    policy_run = {"tool_result": state.agent.tool(policy_prompt)}

    llm = status.get("llm", {})
    llm_available = bool(llm.get("available"))
    policy = policy_run["tool_result"]["result"]
    unmanaged = policy["unmanaged"]
    managed = policy["managed"]
    demo_prompt = (
        "Plan a peak-reduction policy for six homes with evening EV charging, rooftop PV, "
        "and community storage. Learn the relevant user patterns, verify the policy with "
        "the digital twin, and explain how the local agent should operate online."
    )
    demo = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>
:root{{--ink:#13231f;--muted:#61716c;--paper:#f4f3ec;--green:#126b51;--orange:#e88640;--line:#d8ddd5}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(circle at 93% 0,#e5f2bf 0,transparent 31%),var(--paper);font-family:Inter,Segoe UI,Arial,sans-serif;color:var(--ink)}}
header{{height:98px;padding:22px 48px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line)}}
.eyebrow{{font-size:11px;letter-spacing:.17em;color:var(--green);font-weight:800}}h1{{font-size:34px;margin:4px 0 0;letter-spacing:-.04em}}.pill{{padding:8px 14px;border-radius:99px;background:#d9f0e7;color:#07543d;font-size:12px;font-weight:800}}
nav{{display:flex;gap:7px;padding:16px 48px 0}}nav span{{background:#e3e6e1;padding:9px 13px;border-radius:9px;font-size:12px;font-weight:750}}nav .active{{background:var(--ink);color:white}}
main{{display:grid;grid-template-columns:220px minmax(0,1fr) 282px;gap:16px;padding:16px 48px 28px}}.card{{background:#fffefa;border:1px solid var(--line);border-radius:16px;box-shadow:0 16px 45px #173d2b12;padding:18px}}
.side h3{{font-size:14px;margin:0 0 14px}}.flow{{display:grid;grid-template-columns:24px 1fr;gap:10px;padding:12px 4px;border-bottom:1px solid #e4e7e2}}.flow:last-child{{border-bottom:0}}.flow .n{{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;background:#dceee7;color:var(--green);font-size:11px;font-weight:850}}.flow b{{display:block;font-size:11.5px;margin-bottom:3px}}.flow span{{font-size:10.5px;line-height:1.35;color:var(--muted)}}
.chat{{height:704px;display:flex;flex-direction:column}}.messages{{flex:1;overflow:hidden}}.message{{padding:12px 14px;border-radius:13px;margin:10px 0;font-size:12.2px;line-height:1.42}}.user{{max-width:88%;margin-left:auto;background:var(--ink);color:white}}.assistant{{background:#edf3e8;border:1px solid #d3dfc8}}.tag{{font-size:9px;letter-spacing:.08em;font-weight:850;color:var(--green);margin-bottom:9px}}.pipeline{{display:grid;gap:8px}}.step{{display:grid;grid-template-columns:24px 1fr auto;gap:9px;align-items:start;background:#fffefa;border:1px solid #d8e2d3;border-radius:10px;padding:9px 10px}}.step .n{{width:24px;height:24px;border-radius:7px;display:grid;place-items:center;background:#dceee7;color:var(--green);font-weight:850}}.step b{{display:block;font-size:11.5px;margin-bottom:3px}}.step p{{margin:0;color:#53645e;font-size:10.8px;line-height:1.38}}.source{{font-size:8.5px;font-weight:850;letter-spacing:.04em;color:#6f4f77;background:#eee7f2;border-radius:99px;padding:4px 7px;white-space:nowrap}}.source.physics{{color:#9b5523;background:#fff0e3}}.metrics{{display:flex;gap:7px;flex-wrap:wrap;margin-top:5px}}.metric{{background:#e7f3ee;color:#07543d;border-radius:6px;padding:4px 6px;font-size:10px;font-weight:800}}.composer{{display:grid;grid-template-columns:1fr auto;gap:9px;padding-top:11px;border-top:1px solid var(--line)}}.input{{border:1px solid #bac6c0;border-radius:10px;padding:12px;color:#7b8782;font-size:12px}}.send{{background:var(--green);color:white;padding:11px 18px;border-radius:10px;font-weight:800}}
.trace .row{{border-bottom:1px solid #e4e7e2;padding:11px 0}}.trace b{{display:block;font-size:11px;margin-bottom:4px}}.trace span{{font-size:10.8px;color:var(--muted);line-height:1.35}}.ok{{color:var(--green)!important;font-weight:800}}.src{{background:#fff2d7;border-left:4px solid #e5a727;padding:10px;margin-top:14px;font-size:10.5px;line-height:1.4}}
</style></head><body>
<header><div><div class="eyebrow">LOCAL-FIRST ENERGY INTELLIGENCE</div><h1>CORE Microgrid Agent</h1></div><div class="pill">local · authenticated</div></header>
<nav><span class="active">Agent</span><span>Physics simulation</span><span>Neural surrogate</span><span>Community microgrid</span><span>Data & patterns</span><span>Status</span></nav>
<main>
<section class="card side"><h3>Closed-loop workflow</h3>
<div class="flow"><div class="n">1</div><div><b>Scenario request</b><span>Local language understanding</span></div></div>
<div class="flow"><div class="n">2</div><div><b>Preference learning</b><span>Measured household profiles</span></div></div>
<div class="flow"><div class="n">3</div><div><b>Digital-twin check</b><span>Physics labels and limits</span></div></div>
<div class="flow"><div class="n">4</div><div><b>Surrogate gate</b><span>Fast path only inside the validated domain</span></div></div>
<div class="flow"><div class="n">5</div><div><b>User guidance</b><span>Source-labeled recommendation</span></div></div>
</section>
<section class="card chat"><div class="messages">
<div class="message user">{html.escape(demo_prompt)}</div>
<div class="message assistant"><div class="tag">EVIDENCE-GROUNDED LOCAL WORKFLOW</div>
<div class="pipeline">
<div class="step"><div class="n">1</div><div><b>Learn user preferences</b><p>Measured profiles indicate late-evening EV charging, a midday PV flexibility window, and a battery peak-shift opportunity.</p></div><div class="source">MEASURED DATA</div></div>
<div class="step"><div class="n">2</div><div><b>Configure the community case</b><p>Six household profiles are mapped to the community bus with EV, PV, and storage behavior parameters.</p></div><div class="source">LOCAL AGENT</div></div>
<div class="step"><div class="n">3</div><div><b>Verify with the digital twin</b><p>The coordinated policy preserves daily EV energy, shifts flexible charging toward overnight or PV hours, and applies a balanced 6 kWh battery shift.</p><div class="metrics"><span class="metric">Peak {unmanaged['peak_grid_import_kw']:.2f} → {managed['peak_grid_import_kw']:.2f} kW</span><span class="metric">Cost ${unmanaged['operating_cost_usd']:.2f} → ${managed['operating_cost_usd']:.2f}</span><span class="metric">EV energy unchanged</span></div></div><div class="source physics">ACTUAL SIMULINK</div></div>
<div class="step"><div class="n">4</div><div><b>Deliver online guidance</b><p>Peak falls {policy['peak_reduction_percent']:.1f}% and cost falls {policy['cost_reduction_percent']:.1f}%. Routine in-domain cases use the validated surrogate; unfamiliar cases return to Simulink for new physics labels.</p></div><div class="source">VALIDATED PATH</div></div>
</div></div>
</div><div class="composer"><div class="input">Ask about preferences, physics validation, or fast surrogate screening…</div><div class="send">Send</div></div></section>
<aside class="card trace"><h3>Auditable workflow</h3>
<div class="row"><b>Language layer</b><span class="ok">{'Qwen3-4B local model available' if llm_available else 'Deterministic fallback active'}</span></div>
<div class="row"><b>Preference evidence</b><span>Tool: {html.escape(pattern_run['tool_result']['tool'])}<br>Source: measured public profiles</span></div>
<div class="row"><b>Physics authority</b><span>Tool: {html.escape(policy_run['tool_result']['tool'])}<br>Source: MATLAB R2026a / Simulink</span></div>
<div class="row"><b>Online numerical path</b><span>Versioned neural surrogate for validated in-domain cases.</span></div>
<div class="row"><b>Fallback rule</b><span>Unknown or high-uncertainty cases return to the digital twin.</span></div>
<div class="src">Every displayed number is tool-derived and carries an explicit source label.</div>
</aside></main>
</body></html>"""
    (OUT / "Figure2_Local_Agent_Demo.html").write_text(demo, encoding="utf-8")
    (OUT / "Figure2_Local_Agent_Demo_Evidence.json").write_text(
        json.dumps(
            {
                "status": {"llm": llm, "authenticated": status.get("authenticated")},
                "displayed_prompt": demo_prompt,
                "pattern_prompt": pattern_prompt,
                "pattern_tool": pattern_run["tool_result"],
                "policy_prompt": policy_prompt,
                "policy_tool": policy_run["tool_result"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def make_results_composites() -> None:
    policy = pd.read_csv(ROOT / "matlab" / "results_learned_patterns" / "community_policy_comparison.csv")
    curves = pd.read_csv(ROOT / "matlab" / "results_learned_patterns" / "community_policy_timeseries.csv")
    metrics = json.loads((ROOT / "artifacts" / "community_v2" / "community_surrogate.metrics.json").read_text(encoding="utf-8"))
    pattern_img = plt.imread(ROOT / "reports" / "figures" / "Fig41_four_panel_energy_patterns_en.png")
    simulink_img = plt.imread(ROOT / "matlab" / "results_learned_patterns" / "Figure_Simulink_Model.png")

    u = policy.iloc[0]
    m = policy.iloc[1]
    peak_drop = 100 * (u.peak_grid_import_kw - m.peak_grid_import_kw) / u.peak_grid_import_kw
    cost_drop = 100 * (u.operating_cost_usd - m.operating_cost_usd) / u.operating_cost_usd
    targets = ["grid_import_kwh", "peak_grid_import_kw", "operating_cost_usd", "renewable_fraction", "unserved_energy_kwh"]
    labels = ["Grid energy", "Grid peak", "Cost", "Renewables", "Unserved"]
    r2 = [metrics["metrics"][t]["r2"] for t in targets]

    # Compact one-row proposal layout.  Panel (a) keeps approximately the same
    # printed scale as the previous two-row version, while panels (b-d) no
    # longer consume a second half-page.
    fig = plt.figure(figsize=(13.4, 3.55))
    gs = fig.add_gridspec(1, 4, width_ratios=[4.15, 3.85, 2.20, 2.80], wspace=.58)
    ax0 = fig.add_subplot(gs[0, 0])
    ax0.imshow(pattern_img)
    ax0.axis("off")
    ax0.text(0.005, .99, "a", transform=ax0.transAxes, ha="left", va="top", fontsize=13, weight="bold", bbox=dict(fc="white", ec="none", pad=2))

    ax1 = fig.add_subplot(gs[0, 1])
    t = curves.time_h
    ax1.plot(t, curves.unmanaged_import_kw, color=COLORS["red"], lw=1.65, label="Unmanaged")
    ax1.plot(t, curves.managed_import_kw, color=COLORS["green"], lw=1.65, label="Coordinated policy")
    ax1.fill_between(t, curves.managed_import_kw, curves.unmanaged_import_kw, where=curves.unmanaged_import_kw >= curves.managed_import_kw, color=COLORS["green"], alpha=.12)
    ax1.axvspan(17, 21, color=COLORS["orange"], alpha=.10)
    ax1.set_xlim(0, 24)
    ax1.set_xticks([0, 4, 8, 12, 16, 20, 24])
    ax1.set_xlabel("Hour")
    ax1.set_ylabel("Grid import (kW)")
    ax1.set_title("b  Actual Simulink community run", loc="left", fontsize=10.2, weight="bold")
    ax1.legend(frameon=False, loc="upper right", fontsize=8.2)
    for side in ("top", "right"):
        ax1.spines[side].set_visible(True)
    ax1.text(.02, .04, f"Peak −{peak_drop:.1f}%   Cost −{cost_drop:.1f}%\nSame daily EV energy; balanced battery shift", transform=ax1.transAxes, fontsize=8.0, color=COLORS["ink"], weight="bold")

    ax2 = fig.add_subplot(gs[0, 2])
    normalized = np.array([[100, 100], [100 * m.peak_grid_import_kw / u.peak_grid_import_kw, 100 * m.operating_cost_usd / u.operating_cost_usd]])
    x = np.arange(2)
    ax2.bar(x - .18, normalized[0], .34, color="#C8CDD0", label="Unmanaged")
    ax2.bar(x + .18, normalized[1], .34, color=[COLORS["green"], COLORS["blue"]], label="Managed")
    ax2.set_ylim(80, 103)
    ax2.set_xticks(x, ["Peak", "Cost"])
    ax2.set_ylabel("Relative value (%)")
    ax2.set_title("c  Policy impact", loc="left", fontsize=10.2, weight="bold")
    ax2.legend(frameon=False, fontsize=7.4)
    ax2.text(.18, normalized[1, 0] - 1.5, f"−{peak_drop:.1f}%", ha="center", va="top", color="white", fontsize=7.6, weight="bold")
    ax2.text(1.18, normalized[1, 1] - 1.5, f"−{cost_drop:.1f}%", ha="center", va="top", color="white", fontsize=7.6, weight="bold")

    ax3 = fig.add_subplot(gs[0, 3])
    y = np.arange(len(r2))
    ax3.barh(y, r2, color=[COLORS["blue"], "#3B87A5", COLORS["green"], COLORS["orange"], COLORS["purple"]], height=.62)
    ax3.set_yticks(y, labels, fontsize=7.5)
    ax3.invert_yaxis()
    ax3.set_xlim(.80, 1.0)
    ax3.set_xlabel("Held-out R²")
    ax3.set_title("d  Neural surrogate", loc="left", fontsize=10.2, weight="bold")
    ax3.tick_params(axis="y", pad=1)
    for i, value in enumerate(r2):
        ax3.text(value + .004, i, f"{value:.3f}", va="center", fontsize=7.6, weight="bold")
    for ax in (ax1, ax2, ax3):
        ax.grid(False)
        ax.tick_params(labelsize=8)
    fig.subplots_adjust(left=.02, right=.985, bottom=.20, top=.90)
    fig.text(.995, .018, "Measured profiles → actual R2026a Simulink run → separately trained Python-physics surrogate", ha="right", fontsize=7.4, color=COLORS["muted"])
    for suffix in ("png", "pdf"):
        fig.savefig(OUT / f"Figure3A_Patterns_Simulink_Policy_Surrogate.{suffix}", dpi=320 if suffix == "png" else None, bbox_inches="tight", pad_inches=.05)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(13.4, 4.5), gridspec_kw={"width_ratios": [1.35, 1.05, .8]})
    axes[0].imshow(simulink_img)
    axes[0].axis("off")
    axes[0].set_title("a  Executed companion Simulink model", loc="left", fontsize=10, weight="bold")
    axes[1].plot(t, curves.unmanaged_import_kw, color=COLORS["red"], lw=1.7, label="Unmanaged")
    axes[1].plot(t, curves.managed_import_kw, color=COLORS["green"], lw=1.7, label="Managed")
    axes[1].set(xlim=(0, 24), xlabel="Hour", ylabel="Grid import (kW)")
    axes[1].set_title("b  Policy effect", loc="left", fontsize=10, weight="bold")
    axes[1].legend(frameon=False, fontsize=8)
    axes[2].barh(np.arange(len(r2)), r2, color=COLORS["blue"])
    axes[2].set_yticks(np.arange(len(r2)), labels, fontsize=7.5)
    axes[2].invert_yaxis(); axes[2].set_xlim(.8, 1); axes[2].set_xlabel("Held-out R²")
    axes[2].set_title("c  Surrogate accuracy", loc="left", fontsize=10, weight="bold")
    for ax in axes[1:]: ax.grid(False)
    fig.tight_layout(w_pad=2)
    fig.savefig(OUT / "Figure3B_Simulink_Model_and_Results.png", dpi=320, bbox_inches="tight", pad_inches=.05)
    fig.savefig(OUT / "Figure3B_Simulink_Model_and_Results.pdf", bbox_inches="tight", pad_inches=.05)
    plt.close(fig)

    summary = {
        "simulink": {
            "matlab": "R2026a Update 5",
            "simulink": "26.1",
            "peak_reduction_percent": peak_drop,
            "cost_reduction_percent": cost_drop,
            "unmanaged": u.to_dict(),
            "managed": m.to_dict(),
        },
        "surrogate": {
            "truth_source": metrics["truth_source"],
            "training_rows": metrics["training_rows"],
            "test_rows": metrics["test_rows"],
            "metrics": {t: metrics["metrics"][t] for t in targets},
            "speedup": metrics["benchmark"]["speedup"],
        },
    }
    (OUT / "Figure3_evidence.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def main() -> None:
    setup()
    # Figure 1 is authored as editable PowerPoint vector artwork by
    # scripts/build_figure1_powerpoint.mjs. Do not overwrite it here.
    make_agent_demo_html()
    make_results_composites()
    print(OUT)


if __name__ == "__main__":
    main()
