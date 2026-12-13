"use strict";

const el = (id) => document.getElementById(id);
const fixed = (n, digits = 3) => Number(n).toFixed(digits);
const metrics = [
  ["import_kwh", "Daily import (kWh)"], ["peak_kw", "Peak import (kW)"],
  ["cost_usd", "Import cost (USD)"], ["export_kwh", "Daily export (kWh)"]
];

function card(title, output, score, inspect) {
  const article = document.createElement("article");
  for (const [name, text] of [["h3", title], ["p", output], ["p", score]]) {
    const child = document.createElement(name);
    child.textContent = text;
    article.append(child);
  }
  if (inspect) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "route-button";
    button.textContent = "Inspect scenario";
    button.addEventListener("click", inspect);
    article.append(button);
  }
  return article;
}

function row(values, mobileLabels = []) {
  const tr = document.createElement("tr");
  for (const [index, value] of values.entries()) {
    const td = document.createElement("td");
    td.textContent = value;
    if (mobileLabels[index]) td.dataset.mobileLabel = mobileLabels[index];
    tr.append(td);
  }
  return tr;
}

function drawTrace(times, trace) {
  const canvas = el("line");
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;
  const maximum = Math.max(1, Math.ceil(Math.max(...trace)));
  const px = (t) => 58 + t * (w - 78) / 24;
  const py = (p) => h - 52 - p * (h - 98) / maximum;
  ctx.clearRect(0, 0, w, h);
  ctx.font = "20px Segoe UI";
  ctx.fillStyle = "#142e2e";
  ctx.fillText("Simulink grid import (kW)", 25, 30);
  ctx.strokeStyle = "#455e5a";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(px(0), py(maximum));
  ctx.lineTo(px(0), py(0));
  ctx.lineTo(px(24), py(0));
  ctx.stroke();
  for (const t of [0, 6, 12, 18, 24]) ctx.fillText(String(t), px(t) - 8, h - 28);
  for (const p of [0, maximum / 2, maximum]) ctx.fillText(String(p), 20, py(p) + 5);
  ctx.fillText("Hour", w / 2 - 18, h - 6);
  ctx.strokeStyle = "#196558";
  ctx.lineWidth = 3;
  ctx.beginPath();
  for (const [i, t] of times.entries()) {
    if (i === 0) ctx.moveTo(px(t), py(trace[i]));
    else ctx.lineTo(px(t), py(trace[i]));
  }
  ctx.stroke();
}

function show({language, numerical}) {
  const total = language.held_out.length;
  const names = ["4B prompted baseline", "4B trained teacher", "1B prompted baseline", "1B distilled student"];
  const keys = ["teacher", "teacher_trained", "raw", "student"];
  const label = (i) => language.patterns[i] ?? "No valid selection";
  const updateProfile = () => {
    const reference = numerical.references[Number(el("profile").value)];
    el("evidence").textContent = reference.source + ". Reference scales are held out.";
    el("results").replaceChildren(...metrics.map(([key, name]) => {
      const v = numerical.metrics[key];
      return row([name, fixed(reference.simulink[key]), fixed(reference.surrogate[key]),
        fixed(v.mae), fixed(v.rmse), fixed(v.r2)]);
    }));
    drawTrace(numerical.time_h, reference.import_trace_kw);
  };
  const updateCase = () => {
    const index = Number(el("case").value);
    const sample = language.held_out[index];
    el("request").textContent = sample.request;
    el("expected").textContent = "Benchmark label · " + label(sample.expected);
    el("compare").replaceChildren(...keys.map((key, i) => {
      const inspect = sample[key] < 0 ? null : () => {
        el("profile").value = String(sample[key]);
        updateProfile();
        el("profile").focus();
      };
      return card(names[i], label(sample[key]), language.scores[key] + "/" + total + " exact matches · " +
        fixed(language.median_seconds[key], 2) + " s median on CPU", inspect);
    }));
    el("community").textContent = "Simulated community student routes for this request · " +
      language.communities.map(c => c.name + ": " + label(c.held_out[index])).join(" · ");
    el("profile").value = String(sample.expected);
    updateProfile();
  };
  language.held_out.forEach(({expected}, i) => el("case").add(new Option((i + 1) + " · " + label(expected), i)));
  numerical.references.forEach(({profile}, i) => el("profile").add(new Option(profile, i)));
  el("case").addEventListener("change", updateCase);
  el("profile").addEventListener("change", updateProfile);
  el("training").textContent = "The shared teacher head trained on " + language.teacher_head_labels +
    " labeled requests. The student learned from " + language.verified_labels + " checked teacher labels, including " +
    language.verified_augmentation_labels + " predictions from the trained teacher head.";
  el("runs").textContent = numerical.provenance.runs + " actual Simulink runs · " + numerical.train +
    " train / " + numerical.test + " test. The MLP and Simulink use the same profile and input scales. Test cases vary within the seven scenario families.";
  const f = language.feedback;
  el("down").textContent = "The output head on frozen Gemma 1B embeddings learns the checked routing labels from the 4B teacher.";
  el("gates").textContent = "The gate rejected a raw household field, an undersized cohort and an opted-out client.";
  const modes = f.scoped ? [["Exact public tag", f.scoped], ["Global context (first trial)", f]]
    : [["Global context (first trial)", f]];
  const showFeedback = () => {
    const trial = modes[Number(el("feedback-mode").value)][1];
    const countBefore = trial.cases.filter(c => c.before === c.expected).length;
    const countAfter = trial.cases.filter(c => c.after === c.expected).length;
    const summary = countBefore + "/" + trial.cases.length + " correct before, " + countAfter + "/" +
      trial.cases.length + " after. ";
    el("up").textContent = trial.approved_tags
      ? trial.approved_tags.length + " public tags approved by " + f.clients + " simulated clients."
      : f.approved.length + "/" + f.probes + " public prompts reached agreement among " + f.clients + " simulated clients.";
    el("followup").replaceChildren(...trial.cases.map(c => row([
      c.kind === "public_alias" ? "Public alias" : "Descriptive", c.request,
      label(c.expected), label(c.before), label(c.after)
    ], ["", "", "Expected", "Before", "With feedback"])));
    el("feedback_note").textContent = summary + "Public aliases are invented demo tags. Teacher weights stay frozen.";
  };
  modes.forEach(([name], i) => el("feedback-mode").add(new Option(name, i)));
  el("feedback-mode").addEventListener("change", showFeedback);
  showFeedback();
  updateCase();
  el("notice").hidden = true;
  el("report").hidden = false;
}

fetch("report.json").then((response) => {
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}).then(show).catch(() => {
  el("notice").textContent = "Experiment data is temporarily unavailable. Return to the home page and log in if using the local service.";
});
