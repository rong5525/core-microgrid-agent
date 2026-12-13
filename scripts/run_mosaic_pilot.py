"""Run the open-weight teacher/student experiment and publish synthetic-safe evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from statistics import median

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from mosaic_pilot_prompts import PROFILES, benchmark, instruction

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "runtime" / "mosaic_pilot"
METRICS = ("import_kwh", "peak_kw", "cost_usd", "export_kwh")
FEATURES = ("load_scale", "ev_scale", "pv_scale", "battery_scale", "tariff_scale")
WEIGHTS = {
    "teacher": "ggml-org/gemma-3-4b-it-GGUF@d0976223747697cb51e056d85c532013931fe52e",
    "student": "ggml-org/gemma-3-1b-it-GGUF@f9c28bcd85737ffc5aef028638d3341d49869c27",
    "teacher_ollama": "Ollama official registry gemma3:4b · Q4_K_M",
}
TEACHER_SOURCES = {
    "882e8d2db44dc554fb0ea5077cb7e4bc49e7342a1f0da57901c0802ea21a0863": WEIGHTS["teacher"],
    "f06e91e18fc74295d0c781bf91622508c75655e2c18ed869d52447ffe1e667e1": WEIGHTS["teacher_ollama"],
}
STUDENT_SHA256 = "8ccc5cd1f1b3602548715ae25a66ed73fd5dc68a210412eea643eb20eb75a135"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_suffix(path.suffix + ".tmp")
    staged.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    staged.replace(path)


def http(port, route, data=None, timeout=120):
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET" if data is None else "POST", route,
                           None if data is None else json.dumps(data),
                           {"Content-Type": "application/json"})
        reply = connection.getresponse()
        payload = reply.read()
        if reply.status != 200:
            raise RuntimeError(f"{route} returned {reply.status}: {payload[:350]!r}")
        return json.loads(payload)
    finally:
        connection.close()


@contextmanager
def llama(executable, model, tag, threads, embedding=False):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    command = [str(executable), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
               "-ngl", "0", "-c", "1024", "-np", "1", "-t", str(threads), "-tb", str(threads)]
    if embedding:
        command.extend(["--embedding", "--pooling", "mean"])
    log_path = WORK / f"{tag}.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 140
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"{tag} exited with {process.returncode}; see {log_path}")
                try:
                    http(port, "/health", timeout=2)
                    break
                except (OSError, RuntimeError):
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"{tag} did not start; see {log_path}") from None
                    time.sleep(0.35)
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def chat(port, prompt, examples=(), scoped=False):
    full = f"<start_of_turn>user\n{instruction(prompt, examples, scoped)}<end_of_turn>\n<start_of_turn>model\n"
    started = time.perf_counter()
    result = http(port, "/completion", {
        "prompt": full, "temperature": 0, "seed": 419, "grammar": 'root ::= " "? [A-G]',
        "n_predict": 3, "cache_prompt": True,
    })
    reply = result["content"].strip()
    return {"label": "ABCDEFG".find(reply) if len(reply) == 1 else -1,
            "seconds": round(time.perf_counter() - started, 4)}


def embed(port, prompt):
    result = http(port, "/v1/embeddings", {"input": prompt, "encoding_format": "float"})
    return np.asarray(result["data"][0]["embedding"], dtype=np.float32)


def classify(port, items, description, examples=()):
    rows = []
    for count, (request, _) in enumerate(items, 1):
        rows.append(chat(port, request, examples))
        if count % 10 == 0 or count == len(items):
            print(f"{description} {count}/{len(items)}", flush=True)
    return rows


def train_surrogate():
    meta_path = WORK / "simulink_run.json"
    if not meta_path.exists():
        raise FileNotFoundError("Run matlab/run_mosaic_pilot.m first.")
    provenance = json.loads(meta_path.read_text(encoding="utf-8"))
    data = pd.read_csv(WORK / "simulink_labels.csv")
    assert len(data) == provenance["runs"] == 224
    assert not data.duplicated(["profile", "sample"]).any()
    profiles = data["profile"].to_numpy(dtype=int)
    one_hot = np.eye(len(PROFILES))[profiles - 1]
    x = np.column_stack((one_hot, data[list(FEATURES)].to_numpy()))
    y = data[list(METRICS)].to_numpy()
    train = data["sample"].to_numpy() % 4 != 1
    sx, sy = StandardScaler().fit(x[train]), StandardScaler().fit(y[train])
    mlp = MLPRegressor(hidden_layer_sizes=(48, 24), solver="lbfgs", alpha=0.0001,
                       max_iter=4000, max_fun=80000, tol=1e-8, random_state=419)
    mlp.fit(sx.transform(x[train]), sy.transform(y[train]))
    predict_x = sx.transform(x[~train])
    started = time.perf_counter()
    pred = np.maximum(0, sy.inverse_transform(mlp.predict(predict_x)))
    milliseconds = 1000 * (time.perf_counter() - started) / len(predict_x)
    actual = y[~train]
    scores = {}
    for i, key in enumerate(METRICS):
        scores[key] = {
            "mae": float(mean_absolute_error(actual[:, i], pred[:, i])),
            "rmse": float(np.sqrt(np.mean((pred[:, i] - actual[:, i]) ** 2))),
            "r2": float(r2_score(actual[:, i], pred[:, i])),
        }
    refs = []
    split = data[~train].reset_index(drop=True)
    curve = np.loadtxt(WORK / "simulink_reference_traces.csv", delimiter=",")
    for i in split.index[split["sample"] == 1]:
        index = int(split.loc[i, "profile"]) - 1
        refs.append({"profile": PROFILES[index],
                     "source": "Hypothetical profile composition" if index in (1, 2, 6)
                     else "Representative profiles derived from public measurements",
                     "simulink": dict(zip(METRICS, actual[i].round(5).tolist())),
                     "surrogate": dict(zip(METRICS, pred[i].round(5).tolist())),
                     "import_trace_kw": curve[:, index + 1].round(5).tolist()})
    joblib.dump({"model": mlp, "x_scaler": sx, "y_scaler": sy, "profiles": PROFILES,
                 "features": FEATURES, "outputs": METRICS}, WORK / "mosaic_surrogate.joblib")
    return {"provenance": provenance, "train": int(train.sum()), "test": int((~train).sum()),
            "metrics": scores, "references": refs, "batch_ms_per_case": milliseconds,
            "time_h": curve[:, 0].tolist()}


def allowed_feedback(clients, probe_truth):
    """Accept only opt-in labels for known public probes from distinct demo clients."""
    allowlist = {"client_id", "opt_in", "labels"}
    if len(clients) < 3:
        raise ValueError("At least three consenting clients are required.")
    for client in clients:
        if set(client) != allowlist or client["opt_in"] is not True:
            raise ValueError("Only opted-in public-probe labels are eligible.")
        labels = client["labels"]
        if len(labels) != len(probe_truth) or any(
            type(label) is not int or not 0 <= label < len(PROFILES) for label in labels
        ):
            raise ValueError("Unexpected probe labels.")
    if len({c["client_id"] for c in clients}) != len(clients):
        raise ValueError("Client IDs must be distinct.")
    approved = []
    for idx, (prompt, expected) in enumerate(probe_truth):
        if all(c["labels"][idx] == expected for c in clients):
            approved.append((prompt, expected))
    return approved


def weight_identity(path):
    with path.open("rb") as model:
        if model.read(4) != b"GGUF":
            raise ValueError(f"Missing GGUF header: {path}")
        model.seek(0)
        digest = hashlib.file_digest(model, "sha256").hexdigest()
    return {"sha256": digest, "bytes": path.stat().st_size}


def student_features(args, train, test, probes):
    with llama(args.llama, args.student, "student_raw", args.threads) as port:
        raw = classify(port, test, "Raw 1B held-out labels")
    with llama(args.llama, args.student, "student_embeddings", args.threads, embedding=True) as port:
        vectors = np.stack([embed(port, text) for text, _ in train])
        print(f"Gemma 1B training embeddings {len(vectors)}", flush=True)
        durations = []
        test_vectors = []
        for text, _ in test:
            started = time.perf_counter()
            test_vectors.append(embed(port, text))
            durations.append(time.perf_counter() - started)
        public_vectors = np.stack([embed(port, text) for text, _ in probes])
    return raw, vectors, np.asarray(test_vectors), public_vectors, durations


def run_baseline(args):
    train, test, probes, _ = benchmark()
    student_id = weight_identity(args.student)
    if student_id["sha256"] != STUDENT_SHA256:
        raise ValueError("Student checksum differs from the published GGUF.")
    raw, vectors, test_vectors, public_vectors, durations = student_features(args, train, test, probes)
    np.savez(WORK / "student_features.npz", vectors=vectors, test=test_vectors, public=public_vectors,
             durations=durations)
    write_json(WORK / "student_raw.json", {
        "identity": student_id, "raw": raw,
        "benchmark": hashlib.sha256(repr((train, test, probes)).encode()).hexdigest(),
    })


def run_language(args):
    train, test, probes, followup = benchmark()
    teacher_id = weight_identity(args.teacher)
    student_id = weight_identity(args.student)
    if teacher_id["sha256"] not in TEACHER_SOURCES or student_id["sha256"] != STUDENT_SHA256:
        raise ValueError("Model checksum differs from the published GGUF.")
    with llama(args.llama, args.teacher, "teacher", args.threads) as port:
        teacher_train = classify(port, train, "Teacher training labels")
        teacher_test = classify(port, test, "Teacher held-out labels")
        prior = classify(port, followup, "Teacher feedback baseline")
    expected = np.asarray([label for _, label in train])
    with llama(args.llama, args.teacher, "teacher_embeddings", args.threads, embedding=True) as port:
        teacher_inputs = np.stack([embed(port, text) for text, _ in train])
        teacher_holdout = []
        teacher_embedding_times = []
        for text, _ in test:
            started = time.perf_counter()
            teacher_holdout.append(embed(port, text))
            teacher_embedding_times.append(time.perf_counter() - started)
    # The general head learns one template; its predictions supply labels for another.
    originals = np.arange(0, len(train), 2)
    augmentations = np.arange(1, len(train), 2)
    teacher_head = LogisticRegression(max_iter=1500, C=10).fit(teacher_inputs[originals], expected[originals])
    joblib.dump(teacher_head, WORK / "mosaic_gemma_teacher_head.joblib")
    teacher_learned = teacher_head.predict(np.asarray(teacher_holdout)).tolist()
    print(f"Gemma 4B shared head trained on {len(originals)} labels", flush=True)
    labels = np.asarray([row["label"] for row in teacher_train])
    labels[augmentations] = teacher_head.predict(teacher_inputs[augmentations])
    cache = WORK / "student_raw.json"
    benchmark_id = hashlib.sha256(repr((train, test, probes)).encode()).hexdigest()
    cached = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    if cached.get("identity") == student_id and cached.get("benchmark") == benchmark_id:
        raw = cached["raw"]
        with np.load(WORK / "student_features.npz") as saved:
            vectors, test_vectors = saved["vectors"], saved["test"]
            public_vectors, durations = saved["public"], saved["durations"].tolist()
    else:
        raw, vectors, test_vectors, public_vectors, durations = student_features(args, train, test, probes)
    verified = np.flatnonzero(labels == expected)
    if set(labels[verified]) != set(range(len(PROFILES))):
        raise RuntimeError(f"Teacher provided no verified label for one or more classes: "
                           f"{np.bincount(labels[verified], minlength=len(PROFILES)).tolist()}")
    head = LogisticRegression(max_iter=1500, C=10).fit(vectors[verified], labels[verified])
    started = time.perf_counter()
    tuned = head.predict(np.asarray(test_vectors)).tolist()
    readout_time = (time.perf_counter() - started) / len(test)
    joblib.dump(head, WORK / "mosaic_gemma_readout.joblib")

    clients = []
    communities = []
    groups = [verified[np.arange(len(verified)) % 3 != fold] for fold in range(3)]
    emphases = (("EV-heavy", (1, 2)), ("Solar-heavy", (3, 6)), ("Storage-heavy", (4, 5)))
    for fold, (group, (name, preferred)) in enumerate(zip(groups, emphases)):
        # Overlapping simulated cohorts with different priorities and checked labels.
        weights = np.where(np.isin(labels[group], preferred), 2.5, 1.0)
        local_head = LogisticRegression(max_iter=1500, C=10).fit(
            vectors[group], labels[group], sample_weight=weights)
        clients.append({"client_id": fold, "opt_in": True, "labels": local_head.predict(public_vectors).tolist()})
        communities.append({"name": name, "train_labels": len(group),
                            "held_out": local_head.predict(np.asarray(test_vectors)).tolist()})
        joblib.dump(local_head, WORK / f"mosaic_community_{fold + 1}.joblib")
    approved = allowed_feedback(clients, probes)
    negative_tests = {
        "raw_household_field_rejected": [{**clients[0], "private_timeseries": []}, *clients[1:]],
        "small_cohort_rejected": clients[:2],
        "client_without_consent_rejected": [{**clients[0], "opt_in": False}, *clients[1:]],
    }
    gate_checks = {}
    for name, payload in negative_tests.items():
        try:
            allowed_feedback(payload, probes)
        except ValueError:
            gate_checks[name] = True
        else:
            raise AssertionError(f"Feedback gate unexpectedly accepted {name}")
    if not approved:
        raise RuntimeError("No public-probe feedback reached the configured agreement threshold.")
    with llama(args.llama, args.teacher, "teacher_feedback", args.threads) as port:
        after = classify(port, followup, "Teacher with approved public context", approved)
    demonstrations = []
    for (text, correct), teacher, trained_teacher, baseline, student in zip(
        test, teacher_test, teacher_learned, raw, tuned
    ):
        demonstrations.append({"request": text, "expected": correct,
                               "teacher": teacher["label"], "teacher_trained": trained_teacher,
                               "raw": baseline["label"], "student": student})
    return {
        "weight_sources": {"teacher": TEACHER_SOURCES[teacher_id["sha256"]],
                           "student": WEIGHTS["student"], "teacher_file": teacher_id,
                           "student_file": student_id},
        "train_prompts": len(train), "teacher_head_labels": len(originals),
        "verified_labels": int(len(verified)),
        "verified_augmentation_labels": int(np.isin(verified, augmentations).sum()),
        "patterns": list(PROFILES), "held_out": demonstrations,
        "communities": communities,
        "scores": {key: sum(d[key] == d["expected"] for d in demonstrations)
                   for key in ("teacher", "teacher_trained", "raw", "student")},
        "median_seconds": {"teacher": median(r["seconds"] for r in teacher_test),
                           "teacher_trained": median(teacher_embedding_times),
                           "raw": median(r["seconds"] for r in raw),
                           "student": median(durations) + readout_time},
        "feedback": {"clients": len(clients), "probes": len(probes), "approved": [
            {"request": request, "label": label} for request, label in approved],
            "gate_checks": gate_checks, "cases": [
                {"request": request, "expected": expected, "before": old["label"], "after": new["label"],
                 "kind": "public_alias" if index >= 4 else "descriptive"}
                for index, ((request, expected), old, new) in enumerate(zip(followup, prior, after))]},
    }


def compare_request(args):
    """Evaluate a fresh request on the trained local teacher and the student."""
    if weight_identity(args.teacher)["sha256"] not in TEACHER_SOURCES:
        raise ValueError("Teacher checksum differs from the published GGUF.")
    if weight_identity(args.student)["sha256"] != STUDENT_SHA256:
        raise ValueError("Student checksum differs from the published GGUF.")
    report = json.loads((WORK / "numerical.json").read_text(encoding="utf-8"))
    with llama(args.llama, args.teacher, "compare_teacher", args.threads, embedding=True) as port:
        teacher_vector = embed(port, args.request)
    with llama(args.llama, args.student, "compare_student", args.threads, embedding=True) as port:
        student_vector = embed(port, args.request)
    models = (
        ("teacher", "mosaic_gemma_teacher_head.joblib", teacher_vector),
        ("student", "mosaic_gemma_readout.joblib", student_vector),
    )
    result = {}
    for name, file, vector in models:
        head = joblib.load(WORK / file)
        label = int(head.predict(vector.reshape(1, -1))[0])
        reference = report["references"][label]
        result[name] = {
            "profile": PROFILES[label],
            "recorded_simulink_reference": reference["simulink"],
            "surrogate_reference_estimate": reference["surrogate"],
        }
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama", type=Path)
    parser.add_argument("--teacher", type=Path, default=WORK / "gemma-3-4b-it-Q4_K_M.gguf")
    parser.add_argument("--student", type=Path, default=WORK / "gemma-3-1b-it-Q4_K_M.gguf")
    parser.add_argument("--request", help="Fresh local profile-routing request for the compare phase")
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--phase", choices=("all", "baseline", "language", "numerical", "publish", "compare"),
                        default="all")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if args.phase in {"all", "baseline", "language", "compare"}:
        if not args.llama:
            parser.error("--llama is required for language inference")
    if args.phase == "compare":
        if not args.request or len(args.request) > 600:
            parser.error("--request must contain 1–600 characters")
        compare_request(args)
    if args.phase == "baseline":
        run_baseline(args)
    if args.phase in {"all", "language"}:
        write_json(WORK / "language.json", run_language(args))
    if args.phase in {"all", "numerical"}:
        write_json(WORK / "numerical.json", train_surrogate())
        print("MOSAIC_SURROGATE_OK", flush=True)
    if args.phase in {"all", "publish"}:
        data = {name: json.loads((WORK / f"{name}.json").read_text(encoding="utf-8"))
                for name in ("language", "numerical")}
        output = ROOT / "docs/mosaic"
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORK / "simulink_labels.csv", output / "simulink_labels.csv")
        write_json(output / "report.json", {"experiment": "MOSAIC-PILOT-01", **data})
        print("MOSAIC_EVIDENCE_READY", flush=True)


if __name__ == "__main__":
    main()
