from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"
OUT = REPORTS / "CORE_Proposal_Evidence_Pack_Bilingual.docx"
MD = REPORTS / "CORE_Proposal_Evidence_Pack_Bilingual.md"


def hyperlink(paragraph, text: str, url: str):
    part = paragraph.part
    rid = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    link = OxmlElement("w:hyperlink"); link.set(qn("r:id"), rid)
    run = OxmlElement("w:r"); props = OxmlElement("w:rPr")
    color = OxmlElement("w:color"); color.set(qn("w:val"), "0563C1"); props.append(color)
    underline = OxmlElement("w:u"); underline.set(qn("w:val"), "single"); props.append(underline)
    run.append(props); node = OxmlElement("w:t"); node.text = text; run.append(node); link.append(run)
    paragraph._p.append(link)


def page_number(section):
    p = section.footer.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.add_run("CORE Proposal Evidence Pack")
    tab = OxmlElement("w:ptab")
    for a, v in (("alignment", "right"), ("relativeTo", "margin"), ("leader", "none")): tab.set(qn("w:"+a), v)
    p.add_run()._r.append(tab)
    field = OxmlElement("w:fldSimple"); field.set(qn("w:instr"), "PAGE"); p._p.append(field)


def shade(cell, color: str):
    tcpr = cell._tc.get_or_add_tcPr(); shd = OxmlElement("w:shd"); shd.set(qn("w:fill"), color); tcpr.append(shd)


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths=None):
    table = doc.add_table(rows=1, cols=len(headers)); table.style = "Table Grid"
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]; cell.text = h; shade(cell, "0B3954")
        for run in cell.paragraphs[0].runs: run.font.color.rgb = RGBColor(255,255,255); run.bold = True
    for r, row in enumerate(rows):
        cells = table.add_row().cells
        for i, value in enumerate(row): cells[i].text = str(value); cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        if r % 2: [shade(c, "EAF5F4") for c in cells]
    return table


def load_data():
    arch = pd.read_csv(ROOT / "research/public_data/processed/load_archetypes_bilingual.csv")
    pattern = json.loads((ROOT / "research/public_data/processed/pattern_model_metrics.json").read_text(encoding="utf-8"))
    micro = json.loads((ROOT / "artifacts/community_v2/community_surrogate.metrics.json").read_text(encoding="utf-8"))
    figures = json.loads((REPORTS / "figure_manifest_patterns.json").read_text(encoding="utf-8")) + json.loads((REPORTS / "figure_manifest_microgrid.json").read_text(encoding="utf-8"))
    return arch, pattern, micro, figures


CAPTIONS = {
1:("Public measured-data scope / 公开实测数据范围", "512 London households were selected deterministically from the 4,443-column 2013 release, all 300 Ausgrid solar homes were analyzed, and the UCI household was retained as a long-duration case study. The bars report analyzed homes, not the full discoverable corpus.", "伦敦数据从 4,443 户中按固定间隔选择 512 户；Ausgrid 使用全部 300 户；UCI 单户作为长周期案例。柱形数量表示本次实际分析样本，不等同于公开数据全集。"),
2:("Cross-dataset mean daily profiles / 跨数据集平均日曲线", "Hourly energy shares reveal a common evening peak, with regional and metering differences in overnight and daytime use. Curves are normalized, so they compare timing rather than absolute consumption.", "小时电量占比显示各数据集普遍存在晚峰，但夜间和日间比例不同。曲线已归一化，比较的是用电时序而非绝对用电量。"),
3:("Neural load-shape embedding / 神经网络负荷形态嵌入", "A 24-18-6-18-24 MLP autoencoder compresses each 24-hour profile to six latent variables; PCA displays the first two latent directions. Held-out reconstruction MAE is 0.00349 and R² is 0.790.", "24-18-6-18-24 的 MLP 自编码器把 24 小时曲线压缩为 6 维潜变量，再用 PCA 显示前两维。测试集重构 MAE 为 0.00349，R² 为 0.790。"),
4:("Four proposal-ready load archetypes / 四类可用于提案的负荷原型", "After shape quality control, 774 community households form four interpretable candidate archetypes: overnight-heavy, sharp evening peak, high-load-factor steady, and balanced evening shoulder. K=4 is an explicit interpretability constraint; the unconstrained silhouette optimum is K=2.", "经曲线质量控制后，774 户形成四个候选原型：夜间高负荷、尖锐晚峰、高负荷率平稳、平衡晚峰。K=4 是为了提案可解释性设置的约束；仅按 silhouette 的最优值为 K=2。"),
5:("Household load-shape atlas / 家庭负荷形态图谱", "Each row is a QC-passed household and each column is an hour. Ordering by archetype makes within-group variability visible instead of hiding it behind a single average profile.", "每行代表一户通过质量控制的家庭，每列代表一个小时；按原型排序可显示组内差异，避免平均曲线掩盖个体变化。"),
6:("Relative behavioral signatures / 相对行为特征", "The radar chart compares min-max-scaled archetype means for load factor and four time-of-day shares. It is a relative comparison; radial values are not physical units.", "雷达图比较负荷率及早、日、晚、夜四时段占比的原型均值，并做了最小—最大归一化；径向数值不是物理单位。"),
7:("Peak-hour distribution / 峰值时段分布", "Most household peaks occur around 18:00–21:00, while smaller morning and overnight groups remain visible. This supports testing both evening peak shaving and night-charging controls.", "大多数家庭峰值位于 18:00–21:00，同时存在较小的早峰和夜间高负荷群体，因此仿真同时测试晚峰削减和夜间充电控制。"),
8:("Weekday versus weekend / 工作日与周末差异", "Median weekend-to-weekday energy ratios are slightly above one for both community datasets, but outliers are substantial. A single fixed weekend multiplier cannot represent every household.", "两套社区数据的周末／工作日用电比中位数略高于 1，但离群值明显；因此不能用一个固定周末系数代表所有用户。"),
9:("Daily energy and load factor / 日用电量与负荷率", "The scatter separates energy magnitude from shape utilization. Load factor varies widely at similar daily energy, motivating both scale and archetype inputs in the community simulator.", "散点图把用电规模与负荷形态利用率分开；相近日用电量下负荷率仍差异显著，因此社区模型同时输入规模和原型。"),
10:("Night-load screening signature / 夜间负荷筛查特征", "17.0% of Ausgrid and 13.9% of London homes exceed the pooled 85th-percentile night-share threshold. This is an EV-like or controlled-load screening indicator, not appliance identification.", "Ausgrid 有 17.0%、伦敦有 13.9% 的家庭超过合并样本夜间占比第 85 百分位。该指标只能筛查类 EV／受控负荷特征，不能识别具体设备。"),
11:("Temperature sensitivity case study / 温度敏感性案例", "The UCI household was joined to 34,168 concurrent Open-Meteo hourly temperatures. Piecewise OLS with hour and weekend controls estimates +0.041 kW/°C below 16°C and −0.110 kW/°C above 24°C. This single-home estimate is not a population coefficient.", "UCI 单户负荷与 34,168 条 Open-Meteo 同期逐小时温度匹配。控制小时和周末后，分段 OLS 得到低于 16°C 时 +0.041 kW/°C，高于 24°C 时 −0.110 kW/°C。该结果仅是单户案例，不能外推为群体系数。"),
12:("Robust anomaly days / 稳健异常日期", "The twelve highest daily robust scores use a 31-day rolling median and MAD baseline. They identify dates for review, not causes; occupancy, holidays, sensors, or unusual appliances may all explain them.", "用 31 天滚动中位数和 MAD 得到稳健异常分数，并显示最高的 12 天。图只指出需要复核的日期，不判断原因；入住变化、节假日、传感器或特殊电器都可能造成异常。"),
13:("Community microgrid architecture / 社区微电网架构", "This is the executed Python model architecture and a Simulink-equivalent specification: four learned household archetypes, PV, BESS, fuel cell, diesel, grid, outage and tariff signals. It is not an actual Simulink screenshot; local MATLAB licensing errors 5202/5201 prevented .slx execution during this delivery.", "该图是已执行 Python 模型的架构，也是 Simulink 等价规格：四类家庭负荷、PV、电池、燃料电池、柴油机、电网、停电和电价信号。它不是实际 Simulink 截图；本次交付因 MATLAB 许可证错误 5202/5201 未能执行 .slx。"),
14:("Representative physical dispatch / 典型物理调度", "The deterministic 15-minute solver runs a 12-home system through a 17:00–22:00 grid outage. The trace distinguishes load, PV, grid, fuel cell and diesel power; all values come from energy-balance simulation.", "确定性 15 分钟求解器对 12 户系统执行 17:00–22:00 停电工况；曲线区分负荷、PV、电网、燃料电池和柴油机功率，全部数值来自能量平衡仿真。"),
15:("Supply mix / 供应构成", "Stacked supply shows when PV and fuel cell cover the community load and when storage, diesel or grid support would be required. The dark line is demand; colored areas are simulated supply components.", "堆叠区域显示 PV、燃料电池以及储能、柴油机和电网对社区负荷的供给时段；深色曲线为需求，彩色区域为物理仿真供给。"),
16:("Battery SOC and outage resilience / 电池 SOC 与停电韧性", "State of charge is constrained by power, energy, efficiency and reserve limits. Unserved load remains zero in this representative case, showing feasibility for this parameter set only, not a universal resilience guarantee.", "SOC 受功率、容量、效率和备用下限约束。该代表工况未出现未供电，说明此组参数可行，但不代表所有工况都能保证韧性。"),
17:("Operating-condition comparison / 运行工况对比", "Four deterministic cases compare grid-connected, five-hour outage, expanded PV/BESS, and low-carbon backup modes on cost, unserved energy and CO2. These values are scenario-specific physical results.", "四个确定性工况比较并网、5 小时停电、扩容 PV／电池和低碳备用模式的成本、未供电和 CO2；数值均为特定参数下的物理结果。"),
18:("Surrogate training curve / 代理模型训练曲线", "The multi-output MLP reached early stopping after 86 iterations. The falling scaled validation-compatible loss supports convergence but does not by itself establish accuracy; held-out metrics are required.", "多输出 MLP 在 86 次迭代后触发早停。缩放损失下降说明训练趋于稳定，但不能单独证明准确性，必须结合独立测试集指标。"),
19:("Held-out R² by output / 各输出测试集 R²", "The 1,600-case test split yields R² from 0.800 to 0.956. Grid import, peak import, cost, renewable fraction, fuel-cell energy, hydrogen and CO2 exceed 0.90; discontinuous backup and battery-throughput outputs are harder.", "1,600 个测试工况的 R² 为 0.800–0.956。购电、峰值、成本、可再生占比、燃料电池能量、氢耗和 CO2 均超过 0.90；具有离散启停特征的备用电源和电池吞吐量更难近似。"),
20:("Physics truth versus neural prediction / 物理真值与神经网络预测", "Parity plots compare deterministic simulation truth on the x-axis with neural estimates on the y-axis. Dispersion grows near rare outage and curtailment regimes, so critical decisions must be re-run with physics.", "一致性图横轴为确定性物理真值，纵轴为神经网络估计。稀有停电和弃能区域离散更大，因此关键决策必须回到物理模型复核。"),
21:("Prediction residuals / 预测残差", "Residual histograms expose bias and heavy tails that a single R² value can hide. Errors center near zero for major outputs, while unserved energy retains a long-tail risk.", "残差直方图揭示 R² 可能掩盖的偏差和长尾。主要输出误差集中于零附近，但未供电量仍存在长尾风险。"),
22:("Measured speedup / 实测速率提升", "On this computer, 600 cases ran at 1,095 physics cases/s and 92,608 surrogate cases/s, an 84.5× measured speedup. This benchmark is for daily aggregate outputs, not electromagnetic transients.", "在本机上，600 个工况的物理仿真速度为 1,095 case/s，代理模型为 92,608 case/s，实测提升 84.5 倍。该基准针对日汇总输出，不代表电磁暂态仿真。"),
23:("PV–battery sizing sensitivity / PV—电池容量敏感性", "A deterministic sweep shows how daily grid import changes with PV and battery capacity for one fixed operating case. The plateau indicates diminishing grid-import benefit under the selected load, tariff and export assumptions.", "在固定运行参数下扫描 PV 和电池容量，显示日购电量的变化；平台区表示在当前负荷、电价和上网假设下继续扩容的购电收益递减。"),
}


def build_markdown(arch, pattern, micro):
    lines = ["# CORE Community Load Intelligence and Microgrid Surrogate / CORE 社区负荷智能与微电网代理模型", "", "## Executive result / 核心结论", "", "The demonstrator combines public measured household data, deterministic 15-minute community-microgrid simulation, and a multi-output neural surrogate. Numerical truth is never supplied by the language model. / 本演示把公开实测家庭数据、确定性 15 分钟社区微电网仿真和多输出神经网络代理结合起来；语言模型不提供数值真值。", "", "## Learned habits / 学习得到的用户习惯", ""]
    for r in arch.itertuples(): lines.append(f"- A{r.archetype}: {r.label_en} / {r.label_zh}; n={r.households}, peak={r.typical_peak_hour}:00, load factor={r.mean_load_factor:.3f}, weekend/weekday={r.mean_weekend_weekday_ratio:.3f}.")
    lines += ["", "## Surrogate result / 代理模型结果", "", f"8,000 synthetic physics cases; 6,400 training and 1,600 test. Measured speedup: {micro['benchmark']['speedup']:.1f}×. / 共 8,000 个合成物理工况，6,400 个训练、1,600 个测试；实测速率提升 {micro['benchmark']['speedup']:.1f} 倍。", ""]
    for n in range(1,24):
        title,en,zh=CAPTIONS[n]; file=next(FIGURES.glob(f"Fig{n:02d}_*.png"))
        lines += [f"## Figure {n}. {title}", "", f"![Figure {n}](figures/{file.name})", "", en, "", zh, ""]
    lines += ["## Simulink status / Simulink 状态", "", "The delivered MATLAB script can generate and run the model when a valid license is available. MATLAB/Simulink was not run in this delivery because local licensing returned 5202/5201. / 已交付可在许可证有效时生成并运行模型的 MATLAB 脚本；本次因本机许可证返回 5202/5201，未实际运行 Simulink。", ""]
    MD.write_text("\n".join(lines), encoding="utf-8")


def build_docx(arch, pattern, micro, figures):
    doc=Document(); sec=doc.sections[0]; sec.top_margin=sec.bottom_margin=Inches(.8); sec.left_margin=sec.right_margin=Inches(.85); page_number(sec)
    styles=doc.styles
    for name in ("Normal","Title","Subtitle","Heading 1","Heading 2","Caption"):
        st=styles[name]; st.font.name="Times New Roman"; st._element.rPr.rFonts.set(qn("w:eastAsia"),"Microsoft YaHei")
    styles["Normal"].font.size=Pt(10.5); styles["Normal"].paragraph_format.space_after=Pt(5); styles["Normal"].paragraph_format.line_spacing=1.08
    styles["Title"].font.size=Pt(19); styles["Heading 1"].font.size=Pt(15); styles["Heading 2"].font.size=Pt(12.5); styles["Caption"].font.size=Pt(9)
    title_style=styles["Title"]
    for border in title_style.element.xpath("./w:pPr/w:pBdr/w:bottom"): border.set(qn("w:val"),"nil")
    p=doc.add_paragraph(style="Title"); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run("CORE Community Load Intelligence and Microgrid Surrogate")
    p=doc.add_paragraph(style="Subtitle"); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run("CORE 社区负荷智能与微电网代理模型\nBilingual Proposal Evidence Pack / 双语提案证据包")
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run("Version 2.0, 10 December 2026\nMeasured public data + deterministic physics + neural approximation").italic=True
    doc.add_page_break()
    doc.add_heading("1. Decision summary / 决策摘要",level=1)
    doc.add_paragraph("This demonstrator is feasible as a proposal prototype: measured public load data supply the household archetypes; a deterministic 15-minute model supplies simulation truth; and a held-out neural surrogate delivers an 84.5× measured speedup for daily aggregate outputs. The language model only interprets requests and organizes tool results.")
    doc.add_paragraph("该演示可作为 proposal 原型：公开实测负荷数据提供用户原型，确定性 15 分钟模型提供仿真真值，独立测试的神经网络代理对日汇总输出实现了 84.5 倍实测速率提升；本地大模型只理解问题和组织工具结果。")
    bullets=[
        "Public measured data / 公开实测数据: 512 London homes, 300 Ausgrid solar homes, one long-duration UCI household, plus concurrent Open-Meteo weather.",
        f"Load representation / 负荷表征: autoencoder test MAE {pattern['metrics']['test_mae_normalized_shape']:.5f}, R² {pattern['metrics']['test_r2_normalized_shape']:.3f}; four interpretable proposal archetypes after explicit QC.",
        "Physics truth / 物理真值: 8,000 synthetic scenarios with houses, PV, battery, fuel cell, diesel, grid, tariff and outage conditions.",
        f"Surrogate / 代理模型: 6,400 training and 1,600 held-out cases; R² range {min(v['r2'] for v in micro['metrics'].values()):.3f}–{max(v['r2'] for v in micro['metrics'].values()):.3f}.",
        "Boundary / 边界: Simulink was not executed because of local license errors 5202/5201; Figure 13 is a Simulink-equivalent architecture specification, not a screenshot.",
    ]
    for item in bullets: doc.add_paragraph(item,style="List Bullet")
    doc.add_heading("2. Evidence sources and reproducibility / 数据来源与可复现性",level=1)
    rows=[
        ["Low Carbon London", "4,443 homes; 512 analyzed", "30 min, 2013", "CC BY 4.0", "Measured"],
        ["Ausgrid Solar Homes", "300 homes; all analyzed", "30 min, 2012–2013", "Public research data", "Measured load + gross PV"],
        ["UCI household", "1 household", "1 min, 2006–2010", "CC BY 4.0", "Measured case study"],
        ["Open-Meteo", "34,168 joined hours", "Hourly", "Open API", "Measured/reanalysis weather"],
        ["Community cases", "8,000 scenarios", "15 min", "CORE generated", "Synthetic physics truth"],
    ]
    add_table(doc,["Source / 来源","Scope / 范围","Resolution / 分辨率","Access / 许可","Role / 作用"],rows)
    p=doc.add_paragraph("Source links: "); hyperlink(p,"4TU Low Carbon London","https://doi.org/10.4121/fbbe775b-48d8-469f-a39b-b64488bfd6fd.v1"); p.add_run("; "); hyperlink(p,"UCI household power","https://doi.org/10.24432/C58K54"); p.add_run("; "); hyperlink(p,"Ausgrid documentation","https://unsw-ceem.github.io/DARTH-docs/ausgrid300/"); p.add_run("; "); hyperlink(p,"Open-Meteo historical API","https://open-meteo.com/en/docs/historical-weather-api")
    doc.add_paragraph("Raw public files and user uploads are excluded from Git and release ZIPs. Published artifacts contain aggregate anonymous statistics, models, figures, and source hashes only. / 公开原始文件和用户上传数据不进入 Git 或发行包；发布内容只包含匿名汇总统计、模型、图和来源哈希。")
    doc.add_heading("3. Learned user habits / 学习得到的用户习惯",level=1)
    rows=[]
    for r in arch.itertuples(): rows.append([f"A{r.archetype}",f"{r.label_en}\n{r.label_zh}",str(r.households),f"{r.share_percent:.1f}%",f"{r.typical_peak_hour}:00",f"{r.mean_load_factor:.3f}",f"{r.mean_weekend_weekday_ratio:.3f}"])
    add_table(doc,["ID","Habit / 习惯","Homes / 户","Share / 占比","Peak / 峰值","Load factor / 负荷率","Weekend ratio / 周末比"],rows)
    doc.add_paragraph("Interpretation / 解释",style="Heading 2")
    items=[
        "Overnight-heavy / charging-like: elevated 00:00–05:00 share can indicate controlled water heating, storage charging, EV-like charging, shift work, or other night loads; it is not proof of EV ownership. / 夜间高负荷可能来自受控热水、储能、类 EV 充电、夜班作息或其他负荷，不等于确认拥有 EV。",
        "Sharp evening peak: strongest response target for 17:00–21:00 peak shaving, storage dispatch and time-of-use incentives. / 尖锐晚峰最适合测试 17:00–21:00 削峰、储能调度和分时电价。",
        "High-load-factor steady: flatter demand may offer less peak-shaving value but more predictable base scheduling for fuel cells. / 高负荷率平稳型的削峰空间可能较小，但更适合燃料电池基荷调度。",
        "Balanced evening shoulder: moderate evening demand and wider peak duration favor coordinated PV, battery and tariff control. / 平衡晚峰型的峰值持续更宽，更适合 PV、电池和电价的协同控制。",
        "Weekend behavior: archetype mean weekend/weekday ratios are 1.05–1.08, but household outliers are wide; simulations therefore randomize weekend behavior. / 各原型周末／工作日均值为 1.05–1.08，但个体离散很大，所以仿真对周末行为进行随机化。",
    ]
    for x in items: doc.add_paragraph(x,style="List Bullet")
    doc.add_heading("4. Community microgrid and surrogate / 社区微电网与代理模型",level=1)
    doc.add_paragraph("The deterministic model enforces 15-minute active-energy balance among four household archetypes, PV, battery charge/discharge and SOC limits, fuel-cell hydrogen use, diesel minimum loading and fuel use, grid import/export limits, time-of-use prices, and explicit outages. It reports grid import, peak, cost, renewable fraction, unserved energy, curtailment, diesel/fuel-cell energy, fuel and hydrogen, battery throughput and CO2.")
    doc.add_paragraph("确定性模型以 15 分钟步长约束有功能量平衡，包含四类家庭负荷、PV、电池充放电与 SOC、燃料电池耗氢、柴油机最小负荷与油耗、并网上下限、分时电价和显式停电；输出购电量、峰值、成本、可再生占比、未供电、弃能、柴油和燃料电池能量、油耗、氢耗、电池吞吐量及 CO2。")
    rows=[]
    for target,m in micro["metrics"].items(): rows.append([target,f"{m['mae']:.4g}",f"{m['rmse']:.4g}",f"{m['r2']:.3f}","Physics check required" if m['r2']<.9 else "Fast screening suitable"])
    add_table(doc,["Output / 输出","MAE","RMSE","R²","Recommended use / 建议用途"],rows)
    doc.add_paragraph(f"Throughput benchmark / 速度基准: {micro['benchmark']['physics_cases_per_second']:,.0f} physics cases/s versus {micro['benchmark']['surrogate_cases_per_second']:,.0f} surrogate cases/s, measured speedup {micro['benchmark']['speedup']:.1f}× on 600 cases. This covers daily aggregate outputs, not electromagnetic transients.")
    doc.add_heading("5. Proposal figure catalog / Proposal 图册",level=1)
    doc.add_paragraph("The following figures are deliberately redundant: the proposal author can choose a compact story (Figures 1, 4, 13, 19, 22) or a method-heavy story (Figures 3, 5, 18, 20, 21). / 下列图有意保留多种表达方式，便于选择精简叙事或方法细节叙事。")
    for n in range(1,24):
        title,en,zh=CAPTIONS[n]; file=next(FIGURES.glob(f"Fig{n:02d}_*.png"))
        doc.add_page_break(); p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.keep_with_next=True
        p.add_run().add_picture(str(file),width=Inches(6.55))
        cap=doc.add_paragraph(style="Caption"); cap.alignment=WD_ALIGN_PARAGRAPH.LEFT; cap.paragraph_format.keep_together=True
        cap.add_run(f"Figure {n}. {title}. ").bold=True; cap.add_run(en)
        zhpar=doc.add_paragraph(zh); zhpar.paragraph_format.keep_together=True
    doc.add_page_break(); doc.add_heading("6. Simulink status and fidelity boundary / Simulink 状态与精度边界",level=1)
    doc.add_paragraph("MATLAB R2026a and R2024b are installed, but batch startup returned licensing errors 5202/5201. Therefore no .slx file or Simulink screenshot is claimed as executed. The delivered build_community_microgrid_v2.m script programmatically creates the block model, runs a reproducible 15-minute synthetic case, and exports an actual screenshot when a valid license is available. The current numerical evidence was executed with the equivalent Python discrete-time model.")
    doc.add_paragraph("本机安装了 MATLAB R2026a 和 R2024b，但批处理启动返回许可证错误 5202/5201。因此本报告不声称已经执行 .slx 或取得 Simulink 截图。交付的 build_community_microgrid_v2.m 会在许可证有效时自动生成模型、运行可复现的 15 分钟合成工况并导出真实截图；当前数值证据来自已实际执行的等价 Python 离散模型。")
    doc.add_heading("7. Demonstration prompts / 演示问题",level=1)
    prompts=[
        "请总结公开数据学习出的四类用户用电习惯，并给出每类户数、峰值时段、负荷率和周末差异。 / Summarize the four public-data load archetypes with sample size, peak hour, load factor and weekend contrast.",
        "哪些家庭有夜间充电或类 EV 特征？请明确这是筛查指标而不是设备识别。 / Which homes show an EV-like night-load signature, and why is this screening rather than appliance identification?",
        "解释温度敏感性图，并说明为什么不能把 UCI 单户结果外推到整个社区。 / Explain the temperature-sensitivity plot and why the single UCI household cannot represent a whole community.",
        "运行社区物理仿真：12 户、PV 90 kW、电池 180 kWh、燃料电池 25 kW、柴油机 45 kW、17 点开始停电 5 小时。 / Run the community physics simulation for 12 homes, 90 kW PV, 180 kWh battery, 25 kW fuel cell, 45 kW diesel, and a five-hour outage from 17:00.",
        "对同一社区工况运行 surrogate，并逐项比较物理真值和神经网络近似。 / Run the surrogate for the same community case and compare every neural estimate with physics truth.",
        "把 PV 从 90 kW 提高到 180 kW、电池从 180 kWh 提高到 360 kWh，比较成本、购电、弃光和未供电。 / Double PV and battery capacity and compare cost, import, curtailment and unserved energy.",
        "哪些代理输出的 R² 低于 0.90？这些结果应该怎样使用？ / Which surrogate outputs have R² below 0.90 and how should they be used?",
        "从图册中推荐 5 张最适合 proposal 的图，并分别给出中英文图注。 / Recommend five proposal figures and provide bilingual captions.",
    ]
    for x in prompts: doc.add_paragraph(x,style="List Number")
    doc.add_heading("8. Limitations and next validation / 局限与下一步验证",level=1)
    limits=[
        "Public datasets are older and geographically specific; newer EV, heat-pump and tariff behavior may differ. / 数据年代和地域有限，近期 EV、热泵和电价行为可能不同。",
        "The four archetypes are proposal-oriented, not a claim that four is the universal or silhouette-optimal number. / 四类是提案表达约束，不代表四类是普适或 silhouette 最优。",
        "Temperature sensitivity is demonstrated on one household because the two community datasets lack directly joined weather in this run. / 温度敏感性只在单户上演示，因为本轮未为两套社区数据完成天气匹配。",
        "The Python model is an energy-management model, not a voltage, frequency, protection or electromagnetic-transient model. / Python 模型是能量管理模型，不模拟电压、频率、保护和电磁暂态。",
        "Surrogate outputs with discontinuities, especially unserved energy, diesel dispatch and battery throughput, require physics verification. / 对未供电、柴油启停和电池吞吐量等不连续输出，必须用物理模型复核。",
        "Simulink execution and an actual screenshot remain pending a valid MATLAB/Simulink license. / Simulink 实际运行和真实截图仍需有效许可证。",
    ]
    for x in limits: doc.add_paragraph(x,style="List Bullet")
    doc.add_heading("9. References / 参考文献",level=1)
    refs=[
        ("Tindemans (2023), Low Carbon London smart meter data (refactored), 4TU.ResearchData, DOI 10.4121/fbbe775b-48d8-469f-a39b-b64488bfd6fd.v1.","https://doi.org/10.4121/fbbe775b-48d8-469f-a39b-b64488bfd6fd.v1"),
        ("UCI Machine Learning Repository, Individual Household Electric Power Consumption, DOI 10.24432/C58K54.","https://doi.org/10.24432/C58K54"),
        ("Murray et al. (2017), An electrical load measurements dataset of United Kingdom households, Scientific Data 4, 160122.","https://doi.org/10.1038/sdata.2016.122"),
        ("McLoughlin et al. (2015), A clustering approach to domestic electricity load profile characterisation using smart metering data, Applied Energy 141, 190–199.","https://doi.org/10.1016/j.apenergy.2014.12.039"),
        ("Ryu et al. (2018), Residential Load Profile Clustering via Deep Convolutional Autoencoder, IEEE SmartGridComm.","https://doi.org/10.1109/SmartGridComm.2018.8587454"),
        ("A Rigorous Standalone Literature Review of Residential Electricity Load Profiles, Energies 16, 4072.","https://doi.org/10.3390/en16104072"),
        ("MathWorks, Design, Operate, and Control Remote Microgrid (PV, diesel, BESS and controller reference architecture).","https://www.mathworks.com/help/simscape-electrical/ug/design-operate-control-remote-microgrid.html"),
        ("Real-Time Surrogate Modeling for Fast Transient Prediction in Inverter-Based Microgrids Using CNN and LightGBM, arXiv:2603.29255 (preprint; contextual only).","https://arxiv.org/abs/2603.29255"),
    ]
    for text,url in refs: p=doc.add_paragraph(style="List Number"); hyperlink(p,text,url)
    doc.add_paragraph("AI disclosure / AI 使用说明: AI-assisted research and coding tools were used for search, implementation, synthesis and document production. All numerical results in this report were generated by deterministic code or saved neural models and were checked against held-out data; citations and source URLs are provided for independent verification.")
    doc.save(OUT)


def main():
    arch,pattern,micro,figures=load_data(); build_markdown(arch,pattern,micro); build_docx(arch,pattern,micro,figures)
    print(json.dumps({"docx":str(OUT),"markdown":str(MD),"figures":23},ensure_ascii=False,indent=2))


if __name__ == "__main__": main()
