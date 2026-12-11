import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { FileBlob, Presentation, PresentationFile } from "file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1209-1414-0_26.1209.1414.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs";

const ROOT = "F:/Projects/agent_projects/core_microgrid_agent";
const SKILL_DIR = "C:/Users/rong5/.codex/plugins/cache/openai-primary-runtime/presentations/26.1209.12334/skills/presentations";
const RUNTIME_PYTHON = "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1209-1414-0_26.1209.1414.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe";
const RUNTIME_NODE_MODULES = "C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1209-1414-0_26.1209.1414.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules";
process.env.RUNTIME_NODE_MODULES = RUNTIME_NODE_MODULES;
process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES = RUNTIME_NODE_MODULES;
const BUILD_DIR = path.join(ROOT, ".presentation-draft", "figure1-r2");
const OUTPUT_DIR = path.join(ROOT, "deliverables", "Genesis_CORE_Final", "figures");
const FINAL_PPTX = path.join(OUTPUT_DIR, "Figure1_CORE_High_Level_Framework_PowerPoint_r2.pptx");

const C = {
  ink: "#17212B",
  muted: "#66737D",
  line: "#B7C1C8",
  blue: "#176B87",
  blue2: "#2D8BA6",
  blueBg: "#E8F4F8",
  purple: "#69517C",
  purple2: "#876A9C",
  purpleBg: "#F1EDF6",
  orange: "#E4812D",
  orange2: "#F2A65A",
  orangeBg: "#FFF1E3",
  green: "#267A68",
  greenBg: "#E7F4EF",
  yellow: "#F5C451",
  white: "#FFFFFF",
};

function addShape(slide, geometry, position, fill, line, name) {
  return slide.shapes.add({ geometry, position, fill, line, name });
}

function addText(slide, text, position, style = {}, name = "Text") {
  const shape = slide.shapes.add({
    geometry: "textbox",
    name,
    position,
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  shape.text = text;
  shape.text.style = {
    typeface: "Arial",
    fontSize: style.fontSize ?? "14pt",
    color: style.color ?? C.ink,
    bold: style.bold ?? false,
    alignment: style.alignment ?? "center",
    verticalAlignment: style.verticalAlignment ?? "middle",
    autoFit: "shrinkText",
    insets: style.insets ?? 0,
  };
  return shape;
}

function addLine(slide, x1, y1, x2, y2, color, width = 2, style = "solid", arrow = false, name = "Line") {
  const reverse = x2 < x1 || y2 < y1;
  return slide.shapes.add({
    geometry: "connector",
    name,
    kind: "straight",
    position: { left: Math.min(x1, x2), top: Math.min(y1, y2), width: Math.abs(x2 - x1), height: Math.abs(y2 - y1) },
    line: { style, fill: color, width },
    ...(arrow ? (reverse
      ? { head: { type: "triangle", width: "med", length: "med" } }
      : { tail: { type: "triangle", width: "med", length: "med" } }) : {}),
  });
}

function addArrowLabel(slide, text, x, y, w, h, color) {
  const bg = addShape(
    slide,
    "roundRect",
    { left: x, top: y, width: w, height: h },
    C.white,
    { style: "solid", fill: C.line, width: 1 },
    "Arrow label",
  );
  bg.borderRadius = "rounded-md";
  addText(slide, text, { left: x + 5, top: y + 3, width: w - 10, height: h - 6 }, {
    fontSize: "10pt",
    color,
    bold: true,
  }, "Arrow label text");
}

function addPanel(slide, x, y, w, h, fill, stroke, title) {
  const panel = addShape(slide, "roundRect", { left: x, top: y, width: w, height: h }, fill,
    { style: "solid", fill: stroke, width: 2.4 }, "Module panel");
  panel.borderRadius = "rounded-2xl";
  addText(slide, title, { left: x + 18, top: y + 14, width: w - 36, height: 36 }, {
    fontSize: "20pt", color: stroke, bold: true,
  }, "Panel heading");
  return panel;
}

function addHouse(slide, x, y, label) {
  addShape(slide, "triangle", { left: x, top: y, width: 66, height: 25 }, C.blue,
    { style: "solid", fill: C.blue, width: 1 }, `House roof ${label}`);
  addShape(slide, "rect", { left: x + 10, top: y + 21, width: 46, height: 35 }, C.white,
    { style: "solid", fill: C.blue, width: 1.7 }, `House body ${label}`);
  addShape(slide, "rect", { left: x + 29, top: y + 36, width: 10, height: 20 }, C.blueBg,
    { style: "solid", fill: C.blue, width: 1.2 }, `House door ${label}`);
  addShape(slide, "rect", { left: x + 15, top: y + 31, width: 9, height: 9 }, C.blueBg,
    { style: "solid", fill: C.blue, width: 1.1 }, `House window ${label}`);
  addText(slide, label, { left: x + 10, top: y + 58, width: 46, height: 18 }, {
    fontSize: "10pt", color: C.muted,
  }, `House label ${label}`);
}

function addBatteryIcon(slide, x, y, scale = 1) {
  addShape(slide, "roundRect", { left: x, top: y + 5 * scale, width: 48 * scale, height: 58 * scale }, C.white,
    { style: "solid", fill: C.blue, width: 2 }, "Battery body").borderRadius = "rounded-md";
  addShape(slide, "rect", { left: x + 16 * scale, top: y, width: 16 * scale, height: 7 * scale }, C.blue,
    { style: "solid", fill: C.blue, width: 1 }, "Battery terminal");
  addText(slide, "+\n−", { left: x + 14 * scale, top: y + 13 * scale, width: 20 * scale, height: 39 * scale },
    { fontSize: "15pt", color: C.orange, bold: true }, "Battery polarity");
}

function addGeneratorIcon(slide, x, y) {
  addShape(slide, "roundRect", { left: x, top: y, width: 64, height: 52 }, C.white,
    { style: "solid", fill: C.blue, width: 2 }, "Grid backup generator").borderRadius = "rounded-md";
  addShape(slide, "ellipse", { left: x + 9, top: y + 13, width: 25, height: 25 }, C.blueBg,
    { style: "solid", fill: C.blue, width: 1.6 }, "Generator rotor");
  addText(slide, "AC", { left: x + 38, top: y + 14, width: 20, height: 22 },
    { fontSize: "10pt", color: C.orange, bold: true }, "Generator AC label");
  addShape(slide, "rect", { left: x + 8, top: y + 52, width: 9, height: 5 }, C.blue,
    { style: "solid", fill: C.blue, width: 0.5 }, "Generator foot left");
  addShape(slide, "rect", { left: x + 47, top: y + 52, width: 9, height: 5 }, C.blue,
    { style: "solid", fill: C.blue, width: 0.5 }, "Generator foot right");
}

function addCyberIoTIcon(slide, x, y) {
  const center = addShape(slide, "ellipse", { left: x + 23, top: y + 18, width: 30, height: 30 }, C.white,
    { style: "solid", fill: C.blue, width: 2 }, "IoT hub");
  addShape(slide, "roundRect", { left: x + 29, top: y + 22, width: 18, height: 22 }, C.greenBg,
    { style: "solid", fill: C.green, width: 1.2 }, "Cyber security badge").borderRadius = "rounded-sm";
  addText(slide, "S", { left: x + 31, top: y + 25, width: 14, height: 16 },
    { fontSize: "8pt", color: C.green, bold: true }, "Cyber security mark");
  const nodes = [
    addShape(slide, "ellipse", { left: x, top: y, width: 14, height: 14 }, C.yellow, { style: "solid", fill: C.blue, width: 1.2 }, "IoT sensor 1"),
    addShape(slide, "ellipse", { left: x + 62, top: y + 2, width: 14, height: 14 }, C.yellow, { style: "solid", fill: C.blue, width: 1.2 }, "IoT sensor 2"),
    addShape(slide, "ellipse", { left: x + 4, top: y + 54, width: 14, height: 14 }, C.yellow, { style: "solid", fill: C.blue, width: 1.2 }, "IoT sensor 3"),
    addShape(slide, "ellipse", { left: x + 60, top: y + 55, width: 14, height: 14 }, C.yellow, { style: "solid", fill: C.blue, width: 1.2 }, "IoT sensor 4"),
  ];
  for (const node of nodes) {
    const connector = slide.shapes.connect(node, center, {
      kind: "straight", line: { style: "solid", fill: C.blue2, width: 1.2 },
    });
    connector.bringToFront();
  }
  center.bringToFront();
  for (const node of nodes) node.bringToFront();
}

function addChatIcon(slide, x, y) {
  addShape(slide, "roundRect", { left: x, top: y, width: 72, height: 50 }, C.purpleBg,
    { style: "solid", fill: C.purple, width: 2 }, "Language model symbol").borderRadius = "rounded-lg";
  addShape(slide, "triangle", { left: x + 11, top: y + 41, width: 18, height: 18, rotation: 180 }, C.purpleBg,
    { style: "solid", fill: C.purple, width: 1.4 }, "Chat bubble tail");
  for (let i = 0; i < 3; i++) {
    addShape(slide, "ellipse", { left: x + 18 + i * 17, top: y + 20, width: 8, height: 8 }, C.purple,
      { style: "solid", fill: C.purple, width: 0.5 }, `Language token ${i + 1}`);
  }
}

function addNetworkIcon(slide, x, y, color = C.purple) {
  const xs = [x, x + 31, x + 62];
  const layers = [[18, 46], [4, 32, 60], [18, 46]];
  const nodes = [];
  for (let c = 0; c < xs.length; c++) {
    nodes[c] = layers[c].map((dy, r) => addShape(slide, "ellipse",
      { left: xs[c], top: y + dy, width: 12, height: 12 }, C.white,
      { style: "solid", fill: color, width: 1.5 }, `Neural node ${c}-${r}`));
  }
  for (const a of nodes[0]) for (const b of nodes[1]) {
    const connector = slide.shapes.connect(a, b, {
      kind: "straight", line: { style: "solid", fill: `${color}/70`, width: 0.8 },
    });
    connector.bringToFront();
  }
  for (const a of nodes[1]) for (const b of nodes[2]) {
    const connector = slide.shapes.connect(a, b, {
      kind: "straight", line: { style: "solid", fill: `${color}/70`, width: 0.8 },
    });
    connector.bringToFront();
  }
  for (const layer of nodes) for (const node of layer) node.bringToFront();
}

function addWaveIcon(slide, x, y) {
  addLine(slide, x, y + 65, x + 78, y + 65, C.purple, 1.5);
  addLine(slide, x, y + 5, x, y + 65, C.purple, 1.5);
  addLine(slide, x + 5, y + 45, x + 20, y + 22, C.green, 2.5);
  addLine(slide, x + 20, y + 22, x + 36, y + 52, C.green, 2.5);
  addLine(slide, x + 36, y + 52, x + 52, y + 30, C.green, 2.5);
  addLine(slide, x + 52, y + 30, x + 72, y + 18, C.green, 2.5);
  addLine(slide, x + 46, y + 8, x + 78, y + 8, C.green, 2, "solid", true, "Fast prediction arrow");
}

function addDatabaseIcon(slide, x, y) {
  addShape(slide, "rect", { left: x, top: y + 7, width: 48, height: 43 }, C.orangeBg,
    { style: "solid", fill: C.orange, width: 2 }, "Simulation label database body");
  addShape(slide, "ellipse", { left: x, top: y, width: 48, height: 15 }, C.orangeBg,
    { style: "solid", fill: C.orange, width: 2 }, "Simulation label database top");
  addShape(slide, "ellipse", { left: x, top: y + 42, width: 48, height: 15 }, C.orangeBg,
    { style: "solid", fill: C.orange, width: 2 }, "Simulation label database bottom");
  addText(slide, "✓", { left: x + 25, top: y + 21, width: 27, height: 26 },
    { fontSize: "16pt", color: C.green, bold: true }, "Verified label check");
}

function addVerificationIcon(slide, x, y) {
  addShape(slide, "ellipse", { left: x, top: y, width: 56, height: 56 }, C.orangeBg,
    { style: "solid", fill: C.orange, width: 2 }, "Verification loop");
  addText(slide, "✓", { left: x + 12, top: y + 13, width: 32, height: 30 },
    { fontSize: "18pt", color: C.green, bold: true }, "Verification check");
}

function addSimulinkDiagram(slide, x, y) {
  const source = addShape(slide, "roundRect", { left: x, top: y + 18, width: 60, height: 42 }, C.white,
    { style: "solid", fill: C.orange, width: 1.8 }, "House profiles block");
  addText(slide, "House\nProfiles", { left: x + 4, top: y + 22, width: 52, height: 34 }, { fontSize: "9pt", bold: true }, "House profiles label");
  const bus = addShape(slide, "roundRect", { left: x + 92, top: y + 18, width: 58, height: 42 }, C.white,
    { style: "solid", fill: C.orange, width: 1.8 }, "Community bus block");
  addText(slide, "Microgrid\nBus", { left: x + 96, top: y + 22, width: 50, height: 34 }, { fontSize: "8.5pt", bold: true }, "Community bus label");
  const pv = addShape(slide, "rect", { left: x + 184, top: y, width: 58, height: 34 }, C.white,
    { style: "solid", fill: C.orange, width: 1.6 }, "PV block");
  addText(slide, "PV", { left: x + 190, top: y + 5, width: 46, height: 22 }, { fontSize: "9pt", bold: true }, "PV label");
  const storage = addShape(slide, "rect", { left: x + 184, top: y + 45, width: 58, height: 34 }, C.white,
    { style: "solid", fill: C.orange, width: 1.6 }, "Storage block");
  addText(slide, "Storage", { left: x + 188, top: y + 50, width: 50, height: 22 }, { fontSize: "8pt", bold: true }, "Storage label");
  const simLinks = [
    slide.shapes.connect(source, bus, { kind: "straight", fromSide: "right", toSide: "left", line: { style: "solid", fill: C.orange, width: 1.8 }, tail: { type: "triangle", width: "sm", length: "sm" } }),
    slide.shapes.connect(bus, pv, { kind: "elbow", fromSide: "right", toSide: "left", line: { style: "solid", fill: C.orange, width: 1.8 }, tail: { type: "triangle", width: "sm", length: "sm" } }),
    slide.shapes.connect(bus, storage, { kind: "elbow", fromSide: "right", toSide: "left", line: { style: "solid", fill: C.orange, width: 1.8 }, tail: { type: "triangle", width: "sm", length: "sm" } }),
  ];
  for (const connector of simLinks) connector.bringToFront();
}

async function writeBlob(filePath, blob) {
  await fs.writeFile(filePath, new Uint8Array(await blob.arrayBuffer()));
}

async function main() {
  await fs.mkdir(BUILD_DIR, { recursive: true });
  await fs.mkdir(OUTPUT_DIR, { recursive: true });

  const presentation = Presentation.create({ slideSize: { width: 1280, height: 720 } });
  const slide = presentation.slides.add();
  slide.background.fill = C.white;

  const left = { x: 26, y: 36, w: 342, h: 584 };
  const middle = { x: 469, y: 36, w: 342, h: 584 };
  const right = { x: 912, y: 36, w: 342, h: 584 };
  addPanel(slide, left.x, left.y, left.w, left.h, C.blueBg, C.blue, "PHYSICAL COMMUNITY");
  addPanel(slide, middle.x, middle.y, middle.w, middle.h, C.purpleBg, C.purple, "LOCAL SCIENTIFIC AI AGENT");
  addPanel(slide, right.x, right.y, right.w, right.h, C.orangeBg, C.orange, "SIMULINK DIGITAL TWIN");

  const houseXs = [62, 164, 266];
  for (let i = 0; i < 3; i++) addHouse(slide, houseXs[i], 112, `H${i + 1}`);
  for (let i = 0; i < 3; i++) addHouse(slide, houseXs[i], 208, `H${i + 4}`);
  addText(slide, "Six Representative Households", { left: 66, top: 286, width: 260, height: 25 }, {
    fontSize: "13pt", color: C.blue, bold: true,
  }, "Household group label");

  const assetY = 351;
  const cardW = 94;
  const assetCards = [45, 150, 255];
  for (const x of assetCards) {
    const card = addShape(slide, "roundRect", { left: x, top: assetY, width: cardW, height: 168 }, C.white,
      { style: "solid", fill: C.blue2, width: 1.5 }, "Community asset card");
    card.borderRadius = "rounded-xl";
  }
  addBatteryIcon(slide, 68, assetY + 21, 1.05);
  addText(slide, "Community\nEnergy Bank", { left: 49, top: assetY + 97, width: 86, height: 48 }, { fontSize: "10.5pt", bold: true }, "Battery label");
  addGeneratorIcon(slide, 165, assetY + 23);
  addText(slide, "Grid & Backup", { left: 155, top: assetY + 101, width: 84, height: 38 }, { fontSize: "11pt", bold: true }, "Grid backup label");
  addCyberIoTIcon(slide, 264, assetY + 17);
  addText(slide, "IoT Sensors\n& Cyber Network", { left: 261, top: assetY + 93, width: 82, height: 54 }, { fontSize: "11pt", bold: true }, "IoT cyber label");
  addText(slide, "Household Assets and Field Measurements", { left: 55, top: 544, width: 284, height: 29 }, {
    fontSize: "12pt", color: C.blue, bold: true,
  }, "Physical community footer");

  const aiCardYs = [120, 274, 428];
  for (const y of aiCardYs) {
    const card = addShape(slide, "roundRect", { left: 490, top: y, width: 300, height: 118 }, C.white,
      { style: "solid", fill: C.purple2, width: 1.7 }, "AI capability card");
    card.borderRadius = "rounded-xl";
  }
  addChatIcon(slide, 506, 151);
  addText(slide, "Local Language Model", { left: 594, top: 143, width: 176, height: 28 }, { fontSize: "15pt", bold: true, alignment: "left" }, "AI function title");
  addText(slide, "Intent Parsing and Explanation", { left: 594, top: 176, width: 176, height: 34 }, { fontSize: "11.5pt", color: C.muted, alignment: "left" }, "AI function description");
  addNetworkIcon(slide, 505, 292, C.purple);
  addText(slide, "Preference Learning", { left: 594, top: 297, width: 176, height: 28 }, { fontSize: "15pt", bold: true, alignment: "left" }, "AI function title");
  addText(slide, "Transformer-Based User Archetypes\nand Calibrated Uncertainty", { left: 594, top: 330, width: 176, height: 47 }, { fontSize: "11.5pt", color: C.muted, alignment: "left" }, "AI function description");
  addWaveIcon(slide, 505, 448);
  addText(slide, "Neural Surrogate", { left: 594, top: 452, width: 176, height: 28 }, { fontSize: "15pt", bold: true, alignment: "left" }, "AI function title");
  addText(slide, "Fast Real-Time Prediction", { left: 594, top: 486, width: 176, height: 34 }, { fontSize: "11.5pt", color: C.muted, alignment: "left" }, "AI function description");
  const authority = addShape(slide, "roundRect", { left: 507, top: 565, width: 266, height: 34 }, C.purple,
    { style: "solid", fill: C.purple, width: 1 }, "Numerical authority ribbon");
  authority.borderRadius = "rounded-full";
  addText(slide, "Deterministic Tools Retain Numerical Authority", { left: 516, top: 570, width: 248, height: 24 }, {
    fontSize: "10.5pt", color: C.white, bold: true,
  }, "Numerical authority label");

  const modelCard = addShape(slide, "roundRect", { left: 934, top: 112, width: 298, height: 207 }, C.white,
    { style: "solid", fill: C.orange2, width: 1.7 }, "Simulink community model card");
  modelCard.borderRadius = "rounded-xl";
  addText(slide, "Physics-Based Community Model", { left: 951, top: 126, width: 264, height: 30 }, { fontSize: "15pt", bold: true }, "Simulation function title");
  addSimulinkDiagram(slide, 960, 165);
  addText(slide, "Six Houses, PV, Community Storage, Grid,\nand Backup Generation", { left: 952, top: 254, width: 262, height: 48 }, { fontSize: "11pt", color: C.muted }, "Simulation function description");

  const labelsCard = addShape(slide, "roundRect", { left: 934, top: 342, width: 298, height: 101 }, C.white,
    { style: "solid", fill: C.orange2, width: 1.7 }, "Simulation labels card");
  labelsCard.borderRadius = "rounded-xl";
  addDatabaseIcon(slide, 955, 364);
  addText(slide, "Physics-Labeled Simulation Data", { left: 1021, top: 354, width: 190, height: 30 }, { fontSize: "14pt", bold: true, alignment: "left" }, "Simulation function title");
  addText(slide, "Training, Testing, and Traceable Validation", { left: 1021, top: 388, width: 190, height: 36 }, { fontSize: "10.5pt", color: C.muted, alignment: "left" }, "Simulation function description");

  const verifyCard = addShape(slide, "roundRect", { left: 934, top: 465, width: 298, height: 101 }, C.white,
    { style: "solid", fill: C.orange2, width: 1.7 }, "Verification card");
  verifyCard.borderRadius = "rounded-xl";
  addVerificationIcon(slide, 953, 487);
  addText(slide, "Verification and Model Update", { left: 1021, top: 477, width: 190, height: 30 }, { fontSize: "14pt", bold: true, alignment: "left" }, "Simulation function title");
  addText(slide, "Out-of-Domain Fallback and Continual Learning", { left: 1021, top: 511, width: 190, height: 36 }, { fontSize: "10.5pt", color: C.muted, alignment: "left" }, "Simulation function description");
  addText(slide, "Versioned Scenarios and Auditable Trajectories", { left: 947, top: 580, width: 292, height: 26 }, {
    fontSize: "11.5pt", color: C.orange, bold: true,
  }, "Digital twin footer");

  addLine(slide, 376, 185, 461, 185, C.purple, 2.4, "solid", true, "Physical data to agent");
  addArrowLabel(slide, "Meters, Weather,\nand Preferences", 371, 123, 94, 50, C.purple);
  addLine(slide, 461, 347, 376, 347, C.blue, 2.4, "solid", true, "Agent guidance to community");
  addArrowLabel(slide, "Personal Advice\nand Community Policy", 371, 286, 94, 50, C.blue);
  addLine(slide, 819, 185, 904, 185, C.orange, 2.4, "solid", true, "Agent configuration to simulation");
  addArrowLabel(slide, "Scenario Parameters\nand Configuration", 814, 123, 94, 50, C.orange);
  addLine(slide, 904, 347, 819, 347, C.purple, 2.4, "solid", true, "Simulation data to agent");
  addArrowLabel(slide, "Physics Labels\nfor Training", 814, 292, 94, 44, C.purple);

  addLine(slide, 332, 655, 948, 655, C.muted, 1.8, "dashed", true, "Operational calibration data");
  addArrowLabel(slide, "Operational Measurements for Calibration", 526, 630, 228, 38, C.muted);
  addText(slide, "ONLINE: Validated Surrogate Supports Real-Time Prediction and Guidance", { left: 45, top: 682, width: 555, height: 23 }, {
    fontSize: "10.5pt", color: C.ink, bold: true, alignment: "right",
  }, "Online mode note");
  addText(slide, "OFFLINE: Simulink Validates New Cases and Refreshes the Surrogate", { left: 680, top: 682, width: 555, height: 23 }, {
    fontSize: "10.5pt", color: C.ink, bold: true, alignment: "left",
  }, "Offline mode note");
  addText(slide, "|", { left: 626, top: 680, width: 28, height: 25 }, { fontSize: "13pt", color: C.line, bold: true }, "Mode separator");

  const draftPptx = path.join(BUILD_DIR, "candidate.pptx");
  await (await PresentationFile.exportPptx(presentation)).save(draftPptx);
  await writeBlob(path.join(BUILD_DIR, "preview.png"), await presentation.export({ slide, format: "png", scale: 2 }));

  const { finalizePresentation } = await import(pathToFileURL(
    path.join(SKILL_DIR, "container_tools", "artifact_tool_utils.mjs"),
  ).href);
  const requirements = {
    requestedSlideCount: 1,
    layoutArgs: ["--cover-role", "none"],
    coverOmissionRequestQuote: "第一个图要用那个PPT来画。",
    requiredNativeTableOwnerSlides: [],
    requiredNativeChartOwnerSlides: [],
  };
  const finalResult = await finalizePresentation({
    ...requirements,
    workspaceDir: ROOT,
    candidatePath: draftPptx,
    finalPath: FINAL_PPTX,
    pythonExecutable: RUNTIME_PYTHON,
    integrityValidatorPath: path.join(SKILL_DIR, "container_tools", "inspect_presentation_package_integrity.py"),
    layoutValidatorPath: path.join(SKILL_DIR, "container_tools", "inspect_presentation_layout_geometry.py"),
    layoutArgs: ["--expected-slide-size-emu", "12192000,6858000", "--cover-role", "none"],
    requiredNativeTableOwnerSlides: [],
    fontPolicy: { basis: "design", families: ["Arial"] },
    verifyArtifactToolImport: true,
    receiptPath: path.join(BUILD_DIR, "Figure1.validation.json"),
  });

  const verified = await PresentationFile.importPptx(await FileBlob.load(FINAL_PPTX));
  const finalSlide = verified.slides.getItem(0);
  await writeBlob(path.join(OUTPUT_DIR, "Figure1_CORE_High_Level_Framework.png"), await verified.export({ slide: finalSlide, format: "png", scale: 2 }));
  await writeBlob(path.join(BUILD_DIR, "final-preview.png"), await verified.export({ slide: finalSlide, format: "png", scale: 2 }));
  console.log(JSON.stringify({ finalPptx: FINAL_PPTX, result: finalResult }, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
