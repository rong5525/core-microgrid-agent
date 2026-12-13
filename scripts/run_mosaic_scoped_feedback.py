"""Evaluate a second feedback policy using only exact, approved public tag matches."""
from __future__ import annotations

import argparse
import json
import re

import joblib
import numpy as np

from mosaic_pilot_prompts import benchmark
from run_mosaic_pilot import ROOT, WORK, allowed_feedback, chat, llama, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama", required=True)
    parser.add_argument("--teacher", default=WORK / "gemma-3-4b-it-Q4_K_M.gguf")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    output = ROOT / "docs/mosaic/report.json"
    report = json.loads(output.read_text(encoding="utf-8"))
    train, _, _, _ = benchmark()
    with np.load(WORK / "student_features.npz") as evidence:
        features = evidence["vectors"]
    clients = []
    for index in range(3):
        head = joblib.load(WORK / f"mosaic_community_{index + 1}.joblib")
        clients.append({"client_id": index, "opt_in": True, "labels": head.predict(features).tolist()})
    approved = allowed_feedback(clients, train)
    mappings = {}
    used_labels = set()
    for text, label in approved:
        if label not in used_labels:
            used_labels.add(label)
            tag = f"MX-{174 + 131 * len(mappings)}"
            mappings[tag] = (text, label)
    if len(mappings) < 2:
        raise RuntimeError("Fewer than two distinct labels received approval.")

    tests = [
        (f"Please select the energy profile for the public operating tag {tag}.", label, "public_alias")
        for tag, (_, label) in mappings.items()
    ]
    tests.extend((
        ("The household has no car charger and no generation or storage. Use its ordinary demand.", 0, "descriptive"),
        ("The car has a timer set for 04:30 and waits until early morning to start charging.", 1, "descriptive"),
        ("The only equipment alongside home appliances is the photovoltaic roof.", 3, "descriptive"),
        ("The home keeps its stationary pack charged for outages and uses it rarely.", 5, "descriptive"),
    ))
    rows = []
    with llama(args.llama, args.teacher, "teacher_scoped_feedback", args.threads) as port:
        for request, expected, kind in tests:
            prior = chat(port, request)["label"]
            matches = [(f"Public tag {tag}: {text}", label) for tag, (text, label) in mappings.items()
                       if re.search(rf"\b{re.escape(tag)}\b", request)]
            context = matches if len(matches) == 1 else []
            after = chat(port, request, context, scoped=bool(context))["label"]
            rows.append({"kind": kind, "request": request, "expected": expected,
                         "before": prior, "after": after, "context_loaded": bool(context)})
    assert all(not c["context_loaded"] and c["before"] == c["after"]
               for c in rows if c["kind"] == "descriptive")
    scoped = {"approved_public_prompts": len(approved), "public_prompts": len(train),
              "approved_tags": [{"tag": tag, "description": text, "label": label}
                                for tag, (text, label) in mappings.items()], "cases": rows}
    report["language"]["feedback"]["scoped"] = scoped
    write_json(WORK / "feedback_scoped.json", scoped)
    write_json(output, report)
    print("SCOPED_FEEDBACK_OK", flush=True)


if __name__ == "__main__":
    main()
