#!/usr/bin/env python3
"""Run a short GPU CEM search with the deliberately small pinch-lift proxy."""
import argparse
import csv
from dataclasses import asdict
import html
import json
import math
from pathlib import Path
import time

import torch

from chopstick.geometry import Geometry
from chopstick.proxy import (
    CLASS_NAMES, ProxyConfig, decode_normalized, encode_normalized,
    evaluate, make_conditions,
)


BASELINE_ROWS = {
    "baseline_a_180mm": (0.180, 0.006, 0.0045, 0.5),
    "original_reference_240mm": (0.240, 0.006, 0.004, 0.5),
    "siggraph_reference_260mm": (0.260, 0.008, 0.008, 0.5),
}


def parameter_dict(row):
    values = [float(v) for v in row]
    return {
        "length_m": values[0],
        "handle_diameter_m": values[1],
        "tip_diameter_m": values[2],
        "alpha": values[3],
        "length_mm": values[0] * 1000.0,
        "handle_diameter_mm": values[1] * 1000.0,
        "tip_diameter_mm": values[2] * 1000.0,
    }


def metric_dict(metrics, index):
    return {key: float(value[index].detach().cpu())
            for key, value in metrics.items()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def geometry(row):
    # float32 can put an exact bound one ulp outside Geometry's Python-float
    # validation (for example 8 mm as 0.00800000038).  Clamp only the review
    # representation; the searched/evaluated values remain unchanged.
    length, handle, tip, alpha = (float(v) for v in row)
    length = min(0.280, max(0.180, length))
    handle = min(0.010, max(0.004, handle))
    tip = min(0.008, max(0.002, tip), handle)
    alpha = min(1.0, max(0.0, alpha))
    return Geometry(length, handle, tip, alpha)


def polygon(g):
    # Same scale on both axes; handle at left and tip at right.
    scale = 1800.0
    points = [(35.0 + g.length * u * scale, 38.0 - g.radius(u) * scale)
              for u in (j / 64.0 for j in range(65))]
    points += [(35.0 + g.length * u * scale, 38.0 + g.radius(u) * scale)
               for u in (j / 64.0 for j in reversed(range(65)))]
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def write_review(directory, selected_row, selected_metrics, baseline_rows,
                 baseline_metrics, result):
    directory.mkdir(parents=True, exist_ok=True)
    entries = [("SELECTED PROVISIONAL CANDIDATE", selected_row, selected_metrics)]
    entries += [(name, row, metric_dict(baseline_metrics, i))
                for i, (name, row) in enumerate(baseline_rows.items())]
    rows = []
    for i, (name, row, metrics) in enumerate(entries):
        g = geometry(row)
        stem = f"shape_{i}"
        g.write_obj(directory / f"{stem}.obj")
        p = parameter_dict(row)
        rows.append(
            f"<h2>{html.escape(name)}</h2>"
            f"<p>L={p['length_mm']:.3f} mm / Dh={p['handle_diameter_mm']:.3f} mm / "
            f"Dt={p['tip_diameter_mm']:.3f} mm / alpha={p['alpha']:.4f}</p>"
            f"<svg viewBox='0 0 600 76' width='600' height='76'>"
            f"<line x1='35' y1='38' x2='565' y2='38' stroke='#ddd'/>"
            f"<polygon points='{polygon(g)}' fill='#a66c36'/>"
            f"<text x='35' y='70'>handle → tip; equal axis scale</text></svg>"
            f"<p>test score={metrics['score']:.5f}; hard success={metrics['success']:.3%}; "
            f"drop={metrics['drop_rate']:.3%}; peak pressure={metrics['peak_pressure_mpa']:.3f} MPa; "
            f"effort={metrics['effort_j']:.5f} J</p>")
    document = (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<title>Provisional GPU proxy chopstick search</title>"
        "<style>body{font:15px sans-serif;max-width:850px;margin:30px auto;}"
        "svg{max-width:100%;height:auto;border-bottom:1px solid #eee}"
        "h2{margin-top:32px;margin-bottom:4px}.warning{background:#fff4ce;padding:12px}</style>"
        "<h1>Provisional GPU proxy result</h1>"
        "<p class='warning'><b>Not a validated physical grasp or ergonomic optimum.</b> "
        "Two cantilever rods, effective rigid food surrogates, prescribed closure/lift, "
        "Coulomb friction and a phenomenological contact patch. MyoHand, contact-based "
        "holding, food meshes and PPO are not included. Human visual review is still required.</p>"
        f"<p>Device: {html.escape(str(result['device']))}; iterations: {result['search']['iterations']}; "
        f"elapsed: {result['search']['elapsed_seconds']:.1f} s; seed: {result['search']['seed']}.</p>"
        + "".join(rows) + "</html>")
    (directory / "index.html").write_text(document)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=20.0)
    parser.add_argument("--population", type=int, default=1024)
    parser.add_argument("--train-per-class", type=int, default=16)
    parser.add_argument("--validation-per-class", type=int, default=32)
    parser.add_argument("--test-per-class", type=int, default=64)
    parser.add_argument("--chunk-size", type=int, default=64)
    parser.add_argument("--seed", type=int, default=20261003)
    parser.add_argument("--max-iterations", type=int, default=100000)
    parser.add_argument("--allow-cpu", action="store_true")
    args = parser.parse_args()
    if not torch.cuda.is_available() and not args.allow_cpu:
        raise RuntimeError("CUDA is unavailable; refusing to call a CPU run a GPU result")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        torch.cuda.set_device(0)
        device_name = torch.cuda.get_device_name(0)
    else:
        device_name = "CPU (explicit --allow-cpu smoke test)"
    print(f"device={device_name}; torch={torch.__version__}", flush=True)

    args.output.mkdir(parents=True, exist_ok=True)
    config = ProxyConfig()
    train = make_conditions(args.train_per_class, args.seed + 1, device)
    validation = make_conditions(args.validation_per_class, args.seed + 2, device)
    test = make_conditions(args.test_per_class, args.seed + 3, device)
    baseline_names = list(BASELINE_ROWS)
    baseline_params = torch.tensor(
        [BASELINE_ROWS[name] for name in baseline_names],
        dtype=torch.float32, device=device)
    # A fixed random reference is retained without using it to tune the search.
    random_generator = torch.Generator(device="cpu").manual_seed(args.seed + 99)
    random_normalized = torch.rand((1, 4), generator=random_generator).to(device)
    random_params = decode_normalized(random_normalized)
    baseline_params = torch.cat((baseline_params, random_params), dim=0)
    baseline_names.append("fixed_random_reference")
    baseline_normalized = encode_normalized(baseline_params)

    mean = torch.full((4,), 0.5, device=device)
    std = torch.full((4,), 0.25, device=device)
    archive = []  # (training score, CPU parameter row)
    history = []
    start = time.monotonic()
    # Reserve time for validation, final test evaluation, and writing artifacts.
    budget_seconds = max(5.0, args.minutes * 60.0 - 120.0)
    iteration = 0
    best_training_score = float("-inf")
    while (time.monotonic() - start < budget_seconds
           and iteration < args.max_iterations):
        if iteration == 0:
            population = torch.rand((args.population, 4), device=device)
        else:
            population = mean + std * torch.randn((args.population, 4), device=device)
        population = population.clamp(0.0, 1.0)
        population[:baseline_params.shape[0]] = baseline_normalized
        parameters = decode_normalized(population)
        metrics = evaluate(parameters, train, config, args.chunk_size)
        scores = metrics["score"]
        elite_count = max(4, int(args.population * 0.05))
        top = torch.topk(scores, elite_count)
        for index in top.indices.tolist():
            archive.append((float(scores[index].detach().cpu()),
                            parameters[index].detach().cpu()))
        archive.sort(key=lambda item: item[0], reverse=True)
        del archive[384:]
        elite = population[top.indices]
        mean = 0.65 * mean + 0.35 * elite.mean(dim=0)
        std = (0.65 * std + 0.35 * elite.std(dim=0)).clamp(0.012, 0.35)
        best_index = int(torch.argmax(scores).detach().cpu())
        best_training_score = max(best_training_score, float(scores[best_index].detach().cpu()))
        history.append({
            "iteration": iteration,
            "elapsed_seconds": time.monotonic() - start,
            "best_training_score": best_training_score,
            "mean_normalized": [float(v) for v in mean.detach().cpu()],
            "std_normalized": [float(v) for v in std.detach().cpu()],
        })
        iteration += 1
        if iteration % 5 == 0 or iteration == 1:
            print(f"iteration={iteration} elapsed={time.monotonic()-start:.1f}s "
                  f"best_train={best_training_score:.5f} "
                  f"mean={mean.detach().cpu().tolist()}", flush=True)
        if iteration % 10 == 0:
            write_json(args.output / "checkpoint.json", {
                "iteration": iteration, "history": history,
                "archive_size": len(archive),
            })

    # Select on conditions not used by CEM, then report once on fresh test data.
    archive.extend((float("-inf"), row.detach().cpu()) for row in baseline_params)
    archive_params = torch.stack([row for _, row in archive], dim=0).to(device)
    print(f"validating {archive_params.shape[0]} archived candidates", flush=True)
    validation_metrics = evaluate(archive_params, validation, config, args.chunk_size)
    selected_index = int(torch.argmax(validation_metrics["score"]).detach().cpu())
    selected = archive_params[selected_index:selected_index + 1]
    final_params = torch.cat((selected, baseline_params), dim=0)
    final_metrics = evaluate(final_params, test, config, args.chunk_size)
    elapsed = time.monotonic() - start
    selected_validation = metric_dict(validation_metrics, selected_index)
    selected_test = metric_dict(final_metrics, 0)
    baseline_test = {name: metric_dict(final_metrics, i + 1)
                     for i, name in enumerate(baseline_names)}
    result = {
        "status": "provisional_proxy_result_not_physical_validation",
        "disclaimer": ("Simplified two-rod pinch-lift proxy only. No MyoHand, "
                       "contact-based hand holding, food mesh, PPO, or real-world validation."),
        "device": device_name,
        "config": asdict(config),
        "search": {
            "optimizer": "cross-entropy method (CEM), normalized four-parameter box",
            "seed": args.seed,
            "iterations": iteration,
            "elapsed_seconds": elapsed,
            "population": args.population,
            "train_per_class": args.train_per_class,
            "validation_per_class": args.validation_per_class,
            "test_per_class": args.test_per_class,
            "archive_size": len(archive),
            "class_names": list(CLASS_NAMES),
        },
        "selected": {
            "name": "best_archived_candidate_on_validation",
            "parameters": parameter_dict(selected[0].detach().cpu()),
            "validation_metrics": selected_validation,
            "test_metrics": selected_test,
        },
        "baselines": {
            name: {"parameters": parameter_dict(BASELINE_ROWS[name]) if name in BASELINE_ROWS
                   else parameter_dict(random_params[0].detach().cpu()),
                   "test_metrics": baseline_test[name]}
            for name in baseline_names
        },
    }
    write_json(args.output / "result.json", result)
    write_json(args.output / "history.json", history)
    with (args.output / "validation_candidates.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["rank", "length_m", "handle_diameter_m", "tip_diameter_m",
                         "alpha", "validation_score", "training_score"])
        training_by_row = {tuple(float(v) for v in row): score for score, row in archive}
        order = torch.argsort(validation_metrics["score"], descending=True)[:30]
        for rank, index in enumerate(order.tolist()):
            row = archive_params[index].detach().cpu()
            key = tuple(float(v) for v in row)
            writer.writerow([rank + 1, *[float(v) for v in row],
                             float(validation_metrics["score"][index].detach().cpu()),
                             training_by_row.get(key, "")])
    baseline_only_metrics = {key: value[1:] for key, value in final_metrics.items()}
    write_review(args.output, selected[0].detach().cpu(), selected_test,
                 {name: (BASELINE_ROWS[name] if name in BASELINE_ROWS
                         else tuple(float(v) for v in random_params[0].detach().cpu()))
                  for name in baseline_names},
                 baseline_only_metrics, result)
    print(f"selected={parameter_dict(selected[0].detach().cpu())}", flush=True)
    print(f"selected_test={selected_test}", flush=True)
    print(f"baselines_test={baseline_test}", flush=True)
    print(f"wrote {args.output}", flush=True)


if __name__ == "__main__":
    main()
