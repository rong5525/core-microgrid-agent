from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables" / "Genesis_CORE_Final"
FIG = OUT / "figures"
DOCS = OUT / "documents"
EVIDENCE = OUT / "evidence"
MODELS = OUT / "models_simulink"
PACKAGED_APP = OUT / "windows_release"

BLUE = "0B4F6C"
GREEN = "238B68"
ORANGE = "E98A38"
PURPLE = "6C5B7B"
LIGHT_BLUE = "E7F2F7"
LIGHT_GREEN = "E8F3EE"
LIGHT_ORANGE = "FCEBD9"
LIGHT_GRAY = "EEF1F2"


def shade(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def margins(cell, top=25, start=42, bottom=25, end=42) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_text(cell, text: str, size=7.6, bold=False, color=None) -> None:
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)


def configure(doc: Document, zh: bool) -> None:
    sec = doc.sections[0]
    sec.top_margin = Inches(0.44)
    sec.bottom_margin = Inches(0.40)
    sec.left_margin = Inches(0.55)
    sec.right_margin = Inches(0.55)
    sec.header_distance = Inches(0.18)
    sec.footer_distance = Inches(0.18)
    font = "Microsoft YaHei" if zh else "Calibri"
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(9.50)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    normal.paragraph_format.space_after = Pt(1.5)
    normal.paragraph_format.line_spacing = 1.02
    for name, size, before, after, color in (
        ("Title", 14.5, 0, 2, BLUE),
        ("Heading 1", 10.7, 3.0, 1.0, BLUE),
        ("Heading 2", 9.4, 2.0, 0.5, PURPLE),
        ("Caption", 7.4, 0, 1.0, "333333"),
    ):
        st = styles[name]
        st.font.name = font
        st._element.rPr.rFonts.set(qn("w:eastAsia"), font)
        st.font.size = Pt(size)
        st.font.bold = name != "Caption"
        st.font.italic = False
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True
    header = sec.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rr = header.add_run("CORE | Genesis Mission Platform internal pre-proposal")
    rr.font.name = "Calibri"
    rr.font.size = Pt(6.8)
    rr.font.color.rgb = RGBColor.from_string("6B747C")
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    footer._p.append(fld)


def paragraph(doc, text: str, size=9.15, after=1.5, bold_prefix=None, keep=False, color=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.keep_together = keep
    if bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        r.bold = True
        r.font.size = Pt(size)
        r = p.add_run(text[len(bold_prefix):])
        r.font.size = Pt(size)
    else:
        r = p.add_run(text)
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    return p


def bullet(doc, text: str, size=8.9, after=0.5):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Inches(0.19)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_after = Pt(after)
    p.add_run(text).font.size = Pt(size)
    return p


def add_figure(doc, path: Path, width: float, caption: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Inches(width))
    c = doc.add_paragraph(style="Caption")
    c.paragraph_format.keep_together = True
    c.add_run(caption)


def two_col_table(doc, rows, widths=(1.4, 5.75), font=7.4, left_fill=LIGHT_GRAY):
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for a, b in rows:
        cells = t.add_row().cells
        cells[0].width = Inches(widths[0])
        cells[1].width = Inches(widths[1])
        shade(cells[0], left_fill)
        for cell in cells:
            margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_text(cells[0], a, font, True)
        set_cell_text(cells[1], b, font)
    return t


def grid_table(doc, headers, rows, widths, font=7.0):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.width = Inches(widths[i])
        shade(cell, LIGHT_BLUE)
        margins(cell)
        set_cell_text(cell, h, font, True, BLUE)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].width = Inches(widths[i])
            margins(cells[i])
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            set_cell_text(cells[i], val, font)
    return t


def page_break(doc):
    # Append the break to existing content. A separate break paragraph can be
    # pushed to the next page when the preceding page is full, yielding an
    # unintended blank page in Word (especially with Chinese line wrapping).
    p = doc.paragraphs[-1] if doc.paragraphs else doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)


def title_block(doc: Document, zh: bool) -> None:
    title = (
        "CORE: A Local Scientific AI Agent for Auditable Community-Microgrid Digital Twins"
        if not zh else
        "CORE：面向可审计社区微电网数字孪生的本地科学智能体"
    )
    p = doc.add_paragraph(style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(title)
    rows = [
        (("Program / Topic" if not zh else "项目 / 专题"), "Genesis Mission Platform R&D Partnerships | Primary: Topic Area 1 (open-weight SI models)"),
        (("PI" if not zh else "项目负责人"), "Jian Hu, PhD | Professor, Industrial and Manufacturing Systems Engineering | jianhu@umich.edu | (313) 583-6745"),
        (("Co-PI" if not zh else "共同负责人"), "Rongheng Li | Research Investigator, Electrical and Computer Engineering | rongheng@umich.edu | (313) 980-5917"),
        (("Institution" if not zh else "单位"), "University of Michigan–Dearborn, College of Engineering and Computer Science"),
        (("Planning envelope" if not zh else "预算规划"), "$750,000 total planning value within the requested $600k–$800k range; sponsor/cost-share and partner split to be finalized" if not zh else "总规划额 75 万美元（符合 60–80 万美元范围）；资助/配套及合作方分配在正式申报前确定"),
    ]
    two_col_table(doc, rows, widths=(1.27, 5.88), font=7.15)


def build_proposal(lang: str, output: Path) -> None:
    zh = lang == "zh"
    doc = Document()
    configure(doc, zh)
    title_block(doc, zh)

    if not zh:
        doc.add_heading("1. Need, central idea, and program fit", level=1)
        paragraph(doc, "Community microgrids must plan around people as well as equipment. Two homes with the same annual energy use can create very different evening peaks because of work schedules, electric-vehicle charging, rooftop solar, or battery behavior. Today those patterns are usually studied separately from detailed power-system models, while high-fidelity simulation is too slow for thousands of interactive questions. CORE closes that gap with a local, open-weight scientific AI agent: it learns interpretable user patterns, configures an executable community model, and answers routine questions through a validated neural surrogate. The language model organizes the request; deterministic tools and versioned numerical models remain the authority for every number.", 9.0, 1.1)
        add_figure(doc, FIG / "Figure1_CORE_High_Level_Framework.png", 4.30,
                   "Figure 1. CORE high-level framework. Smart-meter, weather and preference data feed a local agent. The Simulink digital twin supplies physics labels and verifies unfamiliar cases; the validated surrogate handles fast online predictions. Operational measurements close the calibration loop.")
        paragraph(doc, "Figure 1 makes the division of labor explicit. The physical community supplies time-series evidence; the local agent learns transferable behavior representations and converts questions into constrained inputs; the Simulink digital twin remains the numerical authority for unfamiliar conditions. The difficult scientific problem is maintaining agreement among these layers as devices, seasons and user routines change. CORE will therefore report both prediction quality and how reliably the agent recognizes that it should defer to physics.", 8.65, 1.0)
        doc.add_heading("Hypothesis and objectives", level=2)
        paragraph(doc, "Our hypothesis is that a locally deployable, evidence-grounded agent can preserve user privacy and physical accountability while reducing the time from a community question to a defensible operating recommendation. We will:", 8.8, 0.5)
        bullet(doc, "learn a compact atlas of ordinary, EV, PV, and behind-the-meter battery behaviors, including uncertainty and household-level adaptation;")
        bullet(doc, "expand the six-house digital twin across equipment, weather, tariff, outage, and behavior combinations, then publish traceable training labels;")
        bullet(doc, "train and validate an open neural surrogate with out-of-domain detection, and integrate it with a local open-weight language agent and deterministic fallback.")
        doc.add_heading("Why this is new and timely", level=2)
        paragraph(doc, "Most energy assistants either summarize data without a power-system model or optimize a single model without learning how different households actually behave. CORE joins measured behavior, executable physics, and local language interaction while keeping each source auditable. Falling costs of open-weight models and edge computers now make this workflow practical without sending household histories to a cloud service. The research challenge is to make the three layers agree, recognize when the fast model should not be trusted, and turn each verified exception into better training data.", 8.65, 1.0)
        doc.add_heading("Core research questions", level=2)
        bullet(doc, "How much of household flexibility can be represented by a small, stable set of behavior patterns without erasing rare but important events?", 8.55)
        bullet(doc, "Which physics-aware training and uncertainty signals best predict when a fast surrogate is reliable for a new community configuration?", 8.55)
        bullet(doc, "Can a local language agent make recommendations understandable to users while preserving the assumptions, units and numerical provenance required by researchers?", 8.55, 0.5)
        paragraph(doc, "Program fit. The research output is not a chat wrapper: it is a domain-adapted, open-weight scientific intelligence capability with model cards, training/evaluation recipes, physics-grounded benchmarks, and reproducible interfaces. Topic Area 1 is the primary fit; the executable-model workflow also demonstrates transfer to other engineering digital twins.", 8.65, 0)
    else:
        doc.add_heading("1. 需求、核心思想与项目契合度", level=1)
        paragraph(doc, "社区微电网既要考虑设备，也要考虑人的行为。即使两户家庭全年用电量相同，工作作息、电动车充电、屋顶光伏和户用电池也可能造成完全不同的晚高峰。现有研究往往把用户行为与详细电力系统模型分开处理，而高保真仿真又难以在交互式场景中反复运行数千次。CORE 用本地、开放权重的科学智能体连接这两部分：先学习可解释的用户模式，再配置可执行的社区模型，并由经过验证的神经网络代理快速回答常规问题。语言模型只负责理解和组织任务；所有数值均由确定性工具和版本化数值模型给出。", 9.0, 1.1)
        add_figure(doc, FIG / "Figure1_CORE_High_Level_Framework.png", 4.30,
                   "图 1. CORE 高层框架。电表、天气和用户偏好进入本地智能体；Simulink 数字孪生产生物理标签并验证陌生工况；经验证的代理模型负责快速在线预测；实际运行数据持续用于校准。")
        paragraph(doc, "图 1 明确了三层的职责边界：物理社区提供分时证据，本地智能体学习可迁移的行为表示并把问题转换成受约束的输入，Simulink 数字孪生则对陌生工况保留最终数值权。真正的科学难点，是当设备、季节和用户作息改变时仍让三层保持一致。因此，CORE 不仅报告预测精度，还将量化智能体能否可靠识别何时必须回到物理模型。", 8.65, 1.0)
        doc.add_heading("科学假设与研究目标", level=2)
        paragraph(doc, "我们的假设是：一个可本地部署、以证据为基础的智能体，能够在保护用户隐私并保持物理可信度的同时，大幅缩短从社区问题到可执行建议的时间。具体目标是：", 8.8, 0.5)
        bullet(doc, "建立普通负荷、电动车、光伏和表后电池的紧凑行为图谱，并给出不确定性和住户级适配；")
        bullet(doc, "围绕六住宅数字孪生扩展设备、天气、电价、停电和行为组合，发布可追溯的训练标签；")
        bullet(doc, "训练带有域外检测的开放神经网络代理，并与本地开放权重语言模型和确定性回退机制集成。")
        doc.add_heading("为什么现在开展、创新在哪里", level=2)
        paragraph(doc, "现有能源助手通常只总结数据而没有电力系统模型，或者只优化一个模型而没有学习不同住户的真实行为。CORE 把实测行为、可执行物理模型和本地语言交互连接起来，同时保留每一项数据的溯源。开放权重模型和边缘计算设备的成本下降，使家庭用电历史不必上传云端也能完成这套流程。真正的研究难点是让三层模型相互一致，知道快速代理何时不可信，并把每个经物理验证的例外转化为更好的训练数据。", 8.65, 1.0)
        doc.add_heading("核心科学问题", level=2)
        bullet(doc, "如何用少量、稳定的行为模式表示家庭灵活性，同时不忽略低频但重要的异常事件？", 8.55)
        bullet(doc, "哪些物理约束和不确定性信号最能判断快速代理在新社区配置下是否可靠？", 8.55)
        bullet(doc, "本地语言智能体能否在给用户清楚建议的同时，保留研究人员需要的假设、单位和数值溯源？", 8.55, 0.5)
        paragraph(doc, "项目契合度。本项目不是简单的聊天界面，而是包含领域适配开放权重、模型卡、训练与评估方案、物理基准和可复现接口的科学智能能力。主要对应 Topic Area 1；同时以可执行模型证明该方法可迁移到其他工程数字孪生。", 8.65, 0)

    page_break(doc)
    if not zh:
        doc.add_heading("2. Research plan and closed-loop workflow", level=1)
        paragraph(doc, "The user can upload interval data or describe a new scenario in ordinary language. The agent converts the request into a constrained configuration, selects a deterministic simulator or the versioned surrogate, checks units and operating limits, and returns the result with its source. Unknown or high-uncertainty cases are sent to Simulink; only verified trajectories become new training data.", 9.0, 1.0)
        add_figure(doc, FIG / "Figure2_Local_Agent_Demo.png", 4.85,
                   "Figure 2. Working local-agent demonstration captured from a real authenticated run. The first query retrieves measured-data behavior classes; the second executes a deterministic community simulation. The trace identifies the tool and numerical source, including deterministic fallback when the language server is unavailable.")
        paragraph(doc, "Each request produces two outputs: an answer for the user and an evidence record for the researcher. The record preserves normalized inputs, selected tool, data and model version, range checks, and the reason for any fallback. During development, disagreements between the surrogate and Simulink become targeted retraining cases. This turns the demonstration into a closed experimental pipeline rather than a one-way conversational interface.", 8.55, 1.0)
        doc.add_heading("Work packages and validation", level=2)
        grid_table(doc, ["Task", "Research method", "Decision-grade milestone"], [
            ("T1 — Behavior learning\nM1–M6", "Quality-control public interval data; train sequence autoencoders/Transformers; cluster only stable, interpretable patterns; quantify calendar, temperature, EV, PV and battery signatures.", "Household/season holdout; calibrated 24-h prediction; pattern stability and anomaly tests; bilingual pattern atlas."),
            ("T2 — Physics teacher\nM1–M8", "Extend the executable six-house model with PV, community storage, grid, backup generation, tariffs and outage cases. Sample behavior/equipment combinations and retain complete provenance.", "Reproducible Simulink model and batch scripts; conservation and limit checks; labeled scenario corpus and data card."),
            ("T3 — Surrogate\nM4–M10", "Train a multi-output temporal model for grid energy, peak, cost, renewable use and unserved energy. Calibrate uncertainty and detect cases outside the training envelope.", "Core-target R² ≥0.95 where feasible; ≥50× screening speed; <1% physical-rule violations; ≥95% out-of-domain recall."),
            ("T4 — Agent/demo\nM7–M12", "Bind open-weight language understanding to explicit tools, local data versioning, user authentication, evidence traces and physics fallback.", "End-to-end reproducible demo; open release, model cards, APIs and benchmark prompts; external scenario review."),
        ], [1.12, 3.73, 2.30], 6.65)
        doc.add_heading("Evaluation and data stewardship", level=2)
        paragraph(doc, "Measured and synthetic sources remain visibly separated. Household data are de-identified and processed locally; uploads are versioned but excluded from release artifacts. Evaluation uses household, time and scenario holdouts—not random rows alone. Every answer records input assumptions, model version, tool source, uncertainty, and fallback status. Public releases contain code, schemas, derived non-identifying statistics and permitted data links, never live databases or credentials.", 8.45, 0)
        doc.add_heading("Representative demonstration questions", level=2)
        bullet(doc, "“Which behavior patterns are present in these homes, and what evidence supports each classification?”", 8.55)
        bullet(doc, "“If six houses add delayed EV charging, 90 kW of PV and 180 kWh of storage, what changes in grid energy, peak, cost and unserved energy?”", 8.55)
        bullet(doc, "“Can the surrogate answer this case safely, or should Simulink verify it first—and why?”", 8.55, 0)
        doc.add_heading("Controls applied to every run", level=2)
        paragraph(doc, "The orchestration layer checks schema validity, engineering units, nonnegative capacities, energy balance, state-of-charge limits, grid limits and missing inputs before a result is shown. It then attaches one of three source labels—PHYSICS SIMULATION, NEURAL SURROGATE, or MEASURED-DATA ANALYSIS—and records the model/data version. This makes a failed or out-of-domain case visible instead of allowing a fluent answer to hide it.", 8.45, 0)
    else:
        doc.add_heading("2. 研究方案与闭环流程", level=1)
        paragraph(doc, "用户可以上传分时数据，也可以用日常语言描述新工况。智能体把请求转换为有约束的配置，选择确定性仿真器或版本化代理模型，检查单位和运行边界，并在回答中标明数值来源。未知或不确定度高的工况会转交 Simulink；只有经过物理验证的轨迹才能进入新的训练集。", 9.0, 1.0)
        add_figure(doc, FIG / "Figure2_Local_Agent_Demo.png", 4.85,
                   "图 2. 从真实登录运行中截取的本地智能体演示。第一次查询调用实测数据的行为分类，第二次运行确定性社区仿真；右侧轨迹明确列出工具和数值来源，并在语言服务器不可用时标明确定性降级。")
        paragraph(doc, "每次请求都会形成两类输出：面向用户的答案，以及面向研究人员的证据记录。证据记录保留规范化输入、所选工具、数据和模型版本、范围检查以及回退原因。开发过程中，代理模型与 Simulink 的分歧会被保存为定向再训练工况。这样，演示系统就成为可闭环验证的实验流程，而不是单向聊天界面。", 8.55, 1.0)
        doc.add_heading("研究任务与验证方法", level=2)
        grid_table(doc, ["任务", "研究方法", "可判定里程碑"], [
            ("T1—行为学习\nM1–M6", "质控公开分时数据；训练序列自编码器/Transformer；只保留稳定且可解释的聚类；量化日历、温度、电动车、光伏和电池特征。", "按家庭/季节留出；校准的 24 小时预测；模式稳定性与异常测试；双语行为图谱。"),
            ("T2—物理教师\nM1–M8", "扩展可执行六住宅模型，包含光伏、社区储能、电网、备用电源、电价和停电；系统采样行为/设备组合并保留完整溯源。", "可复现 Simulink 模型和批处理脚本；守恒与限值检查；带数据卡的标注工况集。"),
            ("T3—代理模型\nM4–M10", "训练多输出时序模型，预测购电量、峰值、成本、可再生能源利用和未供电量；校准不确定性并识别训练范围之外的工况。", "核心指标 R² 尽可能达到 0.95；筛选加速≥50 倍；物理规则违例<1%；域外召回≥95%。"),
            ("T4—智能体/演示\nM7–M12", "把开放权重语言理解与明确工具、本地数据版本管理、用户认证、证据轨迹和物理回退机制连接。", "端到端可复现演示；开放发布模型卡、API 和基准提示词；完成外部工况评审。"),
        ], [1.12, 3.73, 2.30], 6.65)
        doc.add_heading("评估与数据管理", level=2)
        paragraph(doc, "实测数据与合成数据始终分开标注。家庭数据去标识化并在本地处理；上传文件进行版本管理，但不进入公开发行包。评估按家庭、时间和工况留出，而不是只随机拆分数据行。每次回答都记录输入假设、模型版本、工具来源、不确定性和回退状态。公开发布仅包含代码、模式、无身份的统计结果和允许公开的数据链接，不包含运行数据库或凭据。", 8.45, 0)
        doc.add_heading("代表性演示问题", level=2)
        bullet(doc, "“这些住宅存在哪些用电行为模式？每一种分类有哪些数据证据？”", 8.55)
        bullet(doc, "“如果六户住宅加入延迟电动车充电、90 kW 光伏和 180 kWh 储能，购电量、峰值、成本和未供电量如何变化？”", 8.55)
        bullet(doc, "“这个工况能否由代理模型安全回答，还是应先交给 Simulink 验证？为什么？”", 8.55, 0)
        doc.add_heading("每次运行都执行的控制", level=2)
        paragraph(doc, "协调层会在显示结果前检查数据模式、工程单位、非负容量、能量平衡、荷电状态边界、电网限值和缺失输入。随后给结果附上三类来源标签之一：物理仿真、神经网络代理或实测数据分析，并记录模型/数据版本。这样，失败或域外工况会明确显示，而不会被语言流畅的回答掩盖。", 8.45, 0)

    page_break(doc)
    if not zh:
        doc.add_heading("3. Preliminary evidence, impact, and execution plan", level=1)
        add_figure(doc, FIG / "Figure3A_Patterns_Simulink_Policy_Surrogate.png", 7.10,
                   "Figure 3. Preliminary evidence. (a) Six operational patterns distilled from measured public datasets. (b–c) An actual MATLAB R2026a/Simulink six-house companion run: coordinated EV timing and a balanced community-battery shift reduced peak import 13.3% and operating cost 5.9% without changing daily EV energy. (d) A separately trained Python-physics surrogate achieved held-out R² of 0.953/0.949/0.928/0.904/0.857 for grid energy/peak/cost/renewables/unserved energy. It is not presented as Simulink-trained accuracy.")
        paragraph(doc, "Evidence boundary. Panel (a) comes from measured public household data; panels (b-c) come from an actual Simulink run with synthetic tariff and policy assumptions; panel (d) reports a separate surrogate trained on deterministic Python-physics cases. The sources are shown together but are not pooled into one accuracy claim. They establish feasibility and define the next validation gap: a larger Simulink-labeled corpus with household, season and scenario holdouts.", 8.5, 0.8)
        paragraph(doc, "Why the policy is justified. The learned atlas shows that late-evening EV charging and poorly timed battery charging can coincide with the community peak, while PV creates a midday window. The tested policy therefore preserves each vehicle’s daily energy but shifts flexible charging toward overnight/PV hours and moves 6 kWh of community-battery charge/discharge across the day. In the actual Simulink run, grid energy remained 91.71 kWh while peak fell from 5.47 to 4.74 kW and cost from $19.49 to $18.35. This is a transparent preliminary rule, not a claim of optimal control; the proposed research will learn and validate policies across seasons and uncertainty.", 8.55, 1.0)
        doc.add_heading("Year-one decision standard", level=2)
        paragraph(doc, "The team will advance the integrated approach only if behavior classes remain stable under household and seasonal holdouts, the surrogate meets its declared error targets inside the training domain, the uncertainty gate catches at least 95% of out-of-domain cases, and physical balance or limit violations remain below 1%. A result that misses these gates will still yield a useful benchmark and failure map, but it will not be presented as a real-time decision tool.", 8.35, 0.8)
        doc.add_heading("Team, deliverables, and decision points", level=2)
        grid_table(doc, ["Item", "Plan"], [
            ("Leadership", "PI Jian Hu: manufacturing/energy-system modeling, digital-twin validation and project leadership. Co-PI Rongheng Li: public-data learning, local agent, surrogate modeling, deployment and reproducibility."),
            ("Deliverables", "Open/adapted model weights, behavior atlas, executable Simulink teacher, labeled benchmark, validated surrogate, local web agent, reproducible Windows package, documentation and external demo."),
            ("12-month gates", "M3 data/model audit; M6 behavior and physics corpus; M9 surrogate/OOD gate; M12 integrated open demonstration and evidence report."),
            ("Submission actions", "Confirm a domestic collaborating institution and partner-owned milestone; finalize the $600k–$800k budget/cost-share plan, IP/data terms, facilities and letters before the full application."),
        ], [1.24, 5.91], 7.0)
        doc.add_heading("Expected outcome", level=2)
        paragraph(doc, "CORE will give researchers and community planners a practical way to ask, “What changes if this neighborhood has more EVs, rooftop solar, storage, or an outage?” and receive a fast answer that can be traced back to measured behavior and executable physics. The key advance is the evidence loop: fast local intelligence for routine cases, physics verification for unfamiliar cases, and continuous improvement without surrendering numerical authority to the language model.", 8.5, 0)
        doc.add_heading("Key risks and controls", level=2)
        grid_table(doc, ["Risk", "Control"], [
            ("Sparse/private household histories", "Population pretraining, local adaptation, de-identification and calibrated uncertainty."),
            ("Surrogate outside its training range", "Explicit domain gate, conservative refusal and automatic Simulink verification."),
            ("Model speed mistaken for scientific validity", "Report physical-rule checks, held-out error, provenance and fallback rate with every benchmark."),
        ], [2.05, 5.10], 6.85)
        doc.add_heading("Broader value and next decision", level=2)
        paragraph(doc, "A successful prototype will support planning, resilience studies, demand-response design and user-facing explanations on a 16 GB local computer, with larger training jobs performed separately. The same evidence pattern—open local reasoning, fast surrogate, executable fallback and versioned labels—can transfer to manufacturing, buildings and other cyber-physical systems. The internal-selection decision is therefore whether to advance a focused one-year validation effort while the team confirms the required domestic partner and formal cost-share structure.", 8.4, 0)
    else:
        doc.add_heading("3. 初步证据、预期影响与执行计划", level=1)
        add_figure(doc, FIG / "Figure3A_Patterns_Simulink_Policy_Surrogate.png", 7.10,
                   "图 3. 初步证据。(a) 从公开实测数据提炼的六类运行模式。(b–c) 在 MATLAB R2026a/Simulink 中实际运行的六住宅伴随模型：协调电动车充电时间并进行平衡的社区电池移峰后，峰值购电降低 13.3%，运行成本降低 5.9%，而每日电动车用能不变。(d) 单独用 Python 物理仿真训练的代理模型，对购电/峰值/成本/可再生占比/未供电量得到 0.953/0.949/0.928/0.904/0.857 的测试集 R²；该结果并非 Simulink 训练精度。")
        paragraph(doc, "证据边界。(a) 来自公开的家庭实测数据；(b-c) 来自实际 Simulink 运行，其中电价和控制策略属于合成演示假设；(d) 来自用确定性 Python 物理工况单独训练的代理模型。三类来源被并列展示，但不会合并成一个精度结论。它们用于证明可行性，并明确下一步缺口：建立更大的 Simulink 标注工况库，按家庭、季节和工况进行留出验证。", 8.5, 0.8)
        paragraph(doc, "策略依据。行为图谱显示，晚间电动车充电和不合时宜的电池充电容易与社区高峰重合，而光伏提供了中午的灵活用能窗口。因此，初步策略保持每辆电动车的每日能量不变，只把可调充电移到夜间或光伏时段，并让社区电池在一天内平衡地充、放各 6 kWh。在实际 Simulink 运行中，电网购电量保持约 91.71 kWh，峰值从 5.47 降到 4.74 kW，成本从 19.49 美元降到 18.35 美元。这是透明的初步规则，不是最优控制结论；拟开展的研究将跨季节和不确定性学习并验证策略。", 8.55, 1.0)
        doc.add_heading("第一年继续推进的判据", level=2)
        paragraph(doc, "只有在行为类别通过家庭和季节留出后仍保持稳定、代理模型在声明域内达到误差目标、域外闸门至少识别 95% 的陌生工况，而且能量平衡或限值违例低于 1% 时，团队才会把集成方案推进为实时工具。若未达到门槛，项目仍将交付基准与失败工况图谱，但不会把结果包装成可直接决策的系统。", 8.35, 0.8)
        doc.add_heading("团队、交付物与决策节点", level=2)
        grid_table(doc, ["项目", "计划"], [
            ("负责人", "PI 胡健：制造/能源系统建模、数字孪生验证和项目统筹。Co-PI Rongheng Li：公开数据学习、本地智能体、代理模型、部署与可复现性。"),
            ("交付物", "开放/适配权重、用户行为图谱、可执行 Simulink 教师模型、标注基准、经验证的代理、本地 Web 智能体、可复现 Windows 安装包、文档和在线演示。"),
            ("12 个月节点", "M3 数据与模型审计；M6 行为图谱和物理工况库；M9 代理与域外闸门；M12 集成开放演示和证据报告。"),
            ("正式申报前", "确定一家美国境内合作机构及其独立里程碑；完成 60–80 万美元预算/配套方案、知识产权与数据条款、设施和合作文件。"),
        ], [1.24, 5.91], 7.0)
        doc.add_heading("预期成果", level=2)
        paragraph(doc, "CORE 将让研究人员和社区规划者能够直接提出“如果这个社区增加电动车、屋顶光伏、储能或发生停电，会怎样？”并快速得到可追溯到实测行为和可执行物理模型的答案。核心创新是证据闭环：常规工况由本地智能快速处理，陌生工况回到物理模型验证，并在不把数值权交给语言模型的前提下持续改进。", 8.5, 0)
        doc.add_heading("主要风险与控制", level=2)
        grid_table(doc, ["风险", "控制措施"], [
            ("家庭历史稀疏或涉及隐私", "总体预训练、本地适配、去标识化和校准不确定性。"),
            ("代理超出训练范围", "显式域外闸门、保守拒答和自动 Simulink 验证。"),
            ("把运行速度误当科学有效性", "每项基准同时报告物理规则检查、留出误差、数据溯源和回退率。"),
        ], [2.05, 5.10], 6.85)
        doc.add_heading("延展价值与下一步决策", level=2)
        paragraph(doc, "成功的原型将在 16 GB 本地计算机上支持规划、韧性分析、需求响应设计和面向用户的解释，较大的训练任务则单独运行。同一套证据路径——开放的本地推理、快速代理、可执行模型回退和版本化标签——还可迁移到制造、建筑及其他信息物理系统。内部遴选需要决定的是：是否推进为期一年的聚焦验证，同时由团队确认美国境内合作方及正式配套经费结构。", 8.4, 0)

    core = doc.core_properties
    core.title = "CORE Genesis Mission Platform Internal Pre-Proposal"
    core.subject = "Three-page internal screening narrative; references provided separately"
    core.author = "Jian Hu and Rongheng Li"
    core.comments = "Preliminary results distinguish measured data, actual Simulink execution, and neural approximation."
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output)


REFERENCES = [
    ("Program", "Genesis Mission Consortium. Platform R&D Partnerships Program.", "https://genesismissionconsortium.org/funding-opportunities/platform-rd-partnerships"),
    ("Team", "University of Michigan–Dearborn. Jian Hu faculty profile.", "https://umdearborn.edu/people-um-dearborn/jian-hu"),
    ("Data—ordinary load", "UK Power Networks. Low Carbon London household electricity use dataset.", "https://doi.org/10.4121/fbbe775b-48d8-469f-a39b-b64488bfd6fd.v1"),
    ("Data—ordinary load", "UCI Machine Learning Repository. Individual Household Electric Power Consumption.", "https://doi.org/10.24432/C58K54"),
    ("Data—PV", "Ausgrid. Solar home electricity data.", "https://www.ausgrid.com.au/Industry/Our-Research/Data-to-share/Solar-home-electricity-data"),
    ("Data—EV", "National Grid. Electric Nation data and trial downloads.", "https://commercial.nationalgrid.co.uk/electric-nation-data"),
    ("Data—EV direct download", "National Grid. Electric Nation trial data download.", "https://commercial.nationalgrid.co.uk/downloads-view/83599"),
    ("Data—battery", "StoreNet: household energy use and behind-the-meter battery behavior.", "https://doi.org/10.1038/s41597-024-03454-2"),
    ("Data—battery files", "StoreNet Figshare collection.", "https://doi.org/10.6084/m9.figshare.c.6829134"),
    ("Data—PV/battery", "Dingle et al. Residential PV and battery dataset.", "https://doi.org/10.1038/s41597-026-07186-3"),
    ("Data—PV/battery files", "Residential PV and battery Figshare dataset.", "https://doi.org/10.6084/m9.figshare.30294478"),
    ("Method", "Ryu et al. Deep autoencoder-based household load profile identification.", "https://doi.org/10.1109/SmartGridComm.2018.8587454"),
    ("Method", "Applied Energy study of residential load-profile clustering using London data.", "https://doi.org/10.1016/j.apenergy.2024.122943"),
    ("Method", "LSTM autoencoder framework for electricity load-pattern extraction.", "https://doi.org/10.1016/j.scs.2022.104007"),
    ("Physics model", "MathWorks. Design, operate, and control a remote microgrid.", "https://www.mathworks.com/help/simscape-electrical/ug/design-operate-control-remote-microgrid.html"),
]


def add_hyperlink(paragraph_obj, text: str, url: str):
    part = paragraph_obj.part
    rid = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(underline)
    run.append(rpr)
    txt = OxmlElement("w:t")
    txt.text = text
    run.append(txt)
    hyperlink.append(run)
    paragraph_obj._p.append(hyperlink)


def build_references() -> None:
    doc = Document()
    configure(doc, False)
    sec = doc.sections[0]
    sec.top_margin = Inches(0.7)
    sec.bottom_margin = Inches(0.7)
    p = doc.add_paragraph(style="Title")
    p.add_run("CORE — References and Public Data Evidence (separate from the 3-page narrative)")
    paragraph(doc, "All public-data plots in the proposal are derived analyses, not copied figures. Measured sources, synthetic tariff/control assumptions, actual Simulink execution, and neural approximations are labeled separately in the evidence files.", 9.2, 4)
    for i, (kind, citation, url) in enumerate(REFERENCES, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.20)
        p.paragraph_format.first_line_indent = Inches(-0.20)
        p.paragraph_format.space_after = Pt(2.5)
        r = p.add_run(f"[{i}] {kind}. {citation} ")
        r.font.size = Pt(9.0)
        add_hyperlink(p, url, url)
    doc.add_heading("Evidence boundaries", level=1)
    bullet(doc, "H1 ordinary-load and H3 PV shapes are measured public profiles; H2 EV data are charger traces and are combined with ordinary load only as an explicitly labeled component-composition scenario.", 8.8)
    bullet(doc, "H5 battery profiles are measured same-home load/battery behavior. Tariff and the coordinated community policy are synthetic demonstration assumptions.", 8.8)
    bullet(doc, "The six-pattern and managed/unmanaged comparison is an actual MATLAB R2026a/Simulink run of the delivered companion model.", 8.8)
    bullet(doc, "The neural-surrogate metrics come from a separate deterministic Python-physics corpus of 8,000 scenarios; they are not represented as Simulink-trained accuracy.", 8.8)
    doc.save(DOCS / "CORE_References_and_Public_Data_Evidence.docx")

    lines = ["# CORE — References and Public Data Evidence", "", "This list is separate from the three-page proposal narrative.", ""]
    for i, (kind, citation, url) in enumerate(REFERENCES, 1):
        lines.append(f"{i}. **{kind}.** {citation} {url}")
    lines += ["", "## Evidence boundaries", "", "- Public measured, synthetic, Simulink-executed, and neural-approximation results are labeled separately.", "- See `evidence/` for execution provenance and machine-readable metrics."]
    (DOCS / "CORE_References_and_Public_Data_Evidence.md").write_text("\n".join(lines), encoding="utf-8")


def copy_evidence() -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    PACKAGED_APP.mkdir(parents=True, exist_ok=True)
    items = [
        (ROOT / "matlab" / "results_learned_patterns" / "SIMULINK_EXECUTION_PROVENANCE.txt", EVIDENCE / "SIMULINK_EXECUTION_PROVENANCE.txt"),
        (ROOT / "matlab" / "results_learned_patterns" / "six_pattern_simulink_results.csv", EVIDENCE / "six_pattern_simulink_results.csv"),
        (ROOT / "matlab" / "results_learned_patterns" / "community_policy_comparison.csv", EVIDENCE / "community_policy_comparison.csv"),
        (ROOT / "matlab" / "results_learned_patterns" / "community_policy_timeseries.csv", EVIDENCE / "community_policy_timeseries.csv"),
        (ROOT / "artifacts" / "community_v2" / "community_surrogate.metrics.json", EVIDENCE / "community_surrogate.metrics.json"),
        (FIG / "Figure2_Local_Agent_Demo_Evidence.json", EVIDENCE / "Figure2_Local_Agent_Demo_Evidence.json"),
        (FIG / "Figure3_evidence.json", EVIDENCE / "Figure3_evidence.json"),
        (ROOT / "artifacts" / "validation_logs" / "public_e2e_latest.json", EVIDENCE / "public_e2e_latest.json"),
        (ROOT / "matlab" / "CORE_LearnedPattern_Microgrid.slx", MODELS / "CORE_LearnedPattern_Microgrid.slx"),
        (ROOT / "matlab" / "build_and_run_learned_patterns.m", MODELS / "build_and_run_learned_patterns.m"),
        (ROOT / "matlab" / "inputs" / "learned_patterns_15min.csv", MODELS / "learned_patterns_15min.csv"),
        (ROOT / "matlab" / "inputs" / "learned_patterns_provenance.json", MODELS / "learned_patterns_provenance.json"),
    ]
    for src, dst in items:
        if src.exists():
            shutil.copy2(src, dst)
    for name in ("COREMicrogridAgent-2.0.0-windows-x64.zip", "release_manifest.json"):
        src = ROOT / "release" / name
        if src.exists():
            shutil.copy2(src, PACKAGED_APP / name)
    for suffix in ("png", "pdf", "svg"):
        src = ROOT / "reports" / "figures" / f"Fig41_four_panel_energy_patterns_en.{suffix}"
        if src.exists():
            shutil.copy2(src, FIG / f"Figure0_User_Energy_Patterns.{suffix}")


def review_log() -> None:
    rounds = [
        ("Program fit", "Reframed the work from a generic app into an open-weight scientific intelligence capability with model-level deliverables."),
        ("Plain-language test", "Removed unnecessary equations and abbreviations; retained only terms needed to show technical depth."),
        ("Architecture", "Reduced the framework to three high-level modules and made online/offline responsibilities explicit."),
        ("Numerical authority", "Made the language model responsible only for intent and explanation; tools and models remain the numerical authority."),
        ("Data provenance", "Separated ordinary-load, EV, PV, battery, component-composition and synthetic assumptions."),
        ("Simulink credibility", "Executed a delivered R2026a companion model and retained CSV, MAT, model image and provenance evidence."),
        ("Surrogate honesty", "Explicitly stated that current surrogate labels are Python-physics cases, not Simulink trajectories."),
        ("Policy logic", "Tied coordinated charging to the learned evening/overnight/PV patterns and preserved daily EV energy."),
        ("Quantitative evidence", "Added exact baseline/managed peak, cost and energy plus held-out surrogate R² values."),
        ("Reviewer risk", "Added uncertainty/OOD fallback and avoided claiming preliminary rules are optimal control."),
        ("Execution plan", "Mapped four tasks to twelve months with measurable outputs and release artifacts."),
        ("Team accuracy", "Inserted verified Jian Hu and Rongheng Li titles/contact details; did not invent an external partner."),
        ("Budget/compliance", "Used a $750k planning envelope and flagged cost share and partner split as formal-submission decisions."),
        ("Page-limit", "Forced three semantic pages with references in a separate document, then required PDF page-count verification."),
        ("Bilingual equivalence", "Aligned titles, claims, caveats, milestones and figure captions across English and Chinese versions."),
    ]
    lines = ["# Reviewer revision log", "", "The proposal was reviewed in fifteen distinct passes.", ""]
    for i, (focus, change) in enumerate(rounds, 1):
        lines += [f"## Round {i:02d} — {focus}", "", f"- Revision retained: {change}", ""]
    lines += ["## Fields intentionally left for formal submission", "", "- A committed domestic collaborating institution and partner-owned milestone.", "- Final federal/cost-share split, budget justification, facilities, letters and data/IP agreement.", "", "No missing commitment was invented."]
    (OUT / "15_round_reviewer_revision_log.md").write_text("\n".join(lines), encoding="utf-8")


def write_readme() -> None:
    text = """# CORE Genesis Mission Platform Final Package

## Proposal documents

- `documents/CORE_Genesis_PreProposal_EN.docx` — English narrative, exactly three pages after PDF rendering.
- `documents/CORE_Genesis_PreProposal_ZH.docx` — Chinese narrative, exactly three pages after PDF rendering.
- Matching PDFs are generated beside the Word files.
- `documents/CORE_References_and_Public_Data_Evidence.*` — references and data links, explicitly outside the three-page limit.

## Figures

- Figure 1: high-level physical community ↔ local AI agent ↔ executable physics framework.
- Figure 2: real authenticated local-agent tool execution captured for the proposal.
- Figure 3A: measured behavior patterns + actual R2026a Simulink policy run + separately trained surrogate accuracy.
- Figure 3B: alternative model-centric preliminary-results layout.

## Evidence boundaries

Measured public profiles, synthetic scenario assumptions, actual Simulink results, and neural approximations are never merged into one claim. The current surrogate was trained on 8,000 deterministic Python-physics cases. The delivered Simulink companion run is separate actual execution evidence and is the starting point for the proposed Simulink-labeled corpus.

## Open submission items

Before a formal consortium submission, confirm a domestic collaborating institution, partner-owned milestone, budget/cost-share split, facilities, letters, and data/IP terms. These items are not fabricated in this internal draft.
"""
    (OUT / "README.md").write_text(text, encoding="utf-8")


def manifest() -> None:
    files = []
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path.name != "package_manifest.json":
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            files.append({"path": str(path.relative_to(OUT)).replace("\\", "/"), "bytes": path.stat().st_size, "sha256": h})
    payload = {
        "built_utc": datetime.now(timezone.utc).isoformat(),
        "project": "CORE: Local Scientific AI Agent for Auditable Community-Microgrid Digital Twins",
        "page_limit": "three pages per proposal; references separate",
        "files": files,
    }
    (OUT / "package_manifest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    build_proposal("en", DOCS / "CORE_Genesis_PreProposal_EN.docx")
    build_proposal("zh", DOCS / "CORE_Genesis_PreProposal_ZH.docx")
    build_references()
    copy_evidence()
    review_log()
    write_readme()
    manifest()
    print(OUT)


if __name__ == "__main__":
    main()
