#!/usr/bin/env python3
"""GPU CEM search over the eight-gene wide chopstick genome."""
import argparse
import csv
from dataclasses import asdict
import html
import json
import math
from pathlib import Path
import time

import torch

from chopstick.proxy import CLASS_NAMES, ProxyConfig, make_conditions
from chopstick.wide_proxy import (
    WIDE_GENES, centerline_at, decode_normalized, encode_normalized, evaluate,
    radius_at, write_obj,
)


# These are comparison points, not validated designs.  The first three preserve
# the previous experiment; the last three deliberately exercise the new space.
BASELINE_ROWS = {
    "baseline_a_180mm": (0.180, 0.006, 0.0045, 0.5, 0.0, 0.70, 0.0, 1.0),
    "original_reference_240mm": (0.240, 0.006, 0.004, 0.5, 0.0, 0.70, 0.0, 1.0),
    "siggraph_reference_260mm": (0.260, 0.008, 0.008, 0.5, 0.0, 0.70, 0.0, 1.0),
    "short_fat_reference": (0.120, 0.016, 0.012, 0.5, 0.0, 0.70, 0.0, 1.0),
    "curved_reference": (0.180, 0.008, 0.006, 0.5, 0.0, 0.70, 0.65, 1.0),
    "club_reference": (0.140, 0.010, 0.020, 0.5, 0.8, 0.90, 0.0, 1.0),
}


def parameter_dict(row):
    values = [float(v) for v in row]
    result = dict(zip(WIDE_GENES, values))
    result.update({
        "length_mm": values[0] * 1000.0,
        "handle_diameter_mm": values[1] * 1000.0,
        "tip_diameter_mm": values[2] * 1000.0,
        "tip_offset_mm": 0.45 * values[6] * values[0] * 1000.0,
    })
    return result


def metric_dict(metrics, index):
    return {key: float(value[index].detach().cpu())
            for key, value in metrics.items()}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def review_row(row):
    """Clamp only float32 review values to the declared wide bounds."""
    values = [float(v) for v in row]
    return (
        min(0.320, max(0.080, values[0])),
        min(0.024, max(0.004, values[1])),
        min(0.024, max(0.002, values[2])),
        min(1.0, max(0.0, values[3])),
        min(1.0, max(0.0, values[4])),
        min(0.98, max(0.45, values[5])),
        min(1.0, max(-1.0, values[6])),
        min(4.0, max(0.25, values[7])),
    )


def side_polygon(row):
    # Equal scale for every review shape; curved centerline and in-plane radius.
    scale, ox, oy = 1400.0, 40.0, 250.0
    bend = 0.45 * row[6]
    sides = [[], []]
    for i in range(65):
        u = i / 64.0
        cx, cy = centerline_at(row, u)
        dx, dy = 1.0, 2.0 * bend * u
        norm = math.hypot(dx, dy)
        nx, ny = -dy / norm, dx / norm
        radius = radius_at(row, u)
        for side, sign in enumerate((1.0, -1.0)):
            x = ox + (cx + sign * nx * radius) * scale
            y = oy - (cy + sign * ny * radius) * scale
            sides[side].append((x, y))
    points = sides[0] + list(reversed(sides[1]))
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def write_review(directory, selected_row, selected_metrics, baseline_rows,
                 baseline_metrics, result):
    directory.mkdir(parents=True, exist_ok=True)
    entries = [("SELECTED WIDE PROVISIONAL CANDIDATE", selected_row, selected_metrics)]
    entries += [(name, row, metric_dict(baseline_metrics, i))
                for i, (name, row) in enumerate(baseline_rows.items())]
    rows = []
    for i, (name, row, metrics) in enumerate(entries):
        row = review_row(row)
        write_obj(row, directory / f"shape_{i}.obj")
        p = parameter_dict(row)
        rows.append(
            f"<h2>{html.escape(name)}</h2>"
            f"<p>L={p['length_mm']:.2f} mm / Dh={p['handle_diameter_mm']:.2f} mm / "
            f"Dt={p['tip_diameter_mm']:.2f} mm / alpha={p['alpha']:.3f} / "
            f"bulge={p['bulge']:.3f} at u={p['bulge_u']:.3f} / "
            f"curvature={p['curvature']:.3f} (tip offset {p['tip_offset_mm']:.1f} mm) / "
            f"aspect={p['aspect']:.3f}</p>"
            f"<svg viewBox='0 0 700 500' width='700' height='500'>"
            f"<line x1='40' y1='250' x2='650' y2='250' stroke='#eee'/>"
            f"<polygon points='{side_polygon(row)}' fill='#a66c36'/>"
            f"<text x='40' y='480'>handle → tip; equal scale; OBJ includes elliptical section</text></svg>"
            f"<p>test score={metrics['score']:.5f}; hard success={metrics['success']:.3%}; "
            f"drop={metrics['drop_rate']:.3%}; pressure={metrics['peak_pressure_mpa']:.3f} MPa; "
            f"effort={metrics['effort_j']:.5f} J; shape penalty={metrics['shape_penalty']:.4f}</p>")
    document = (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<title>Wide provisional GPU chopstick search</title>"
        "<style>body{font:14px sans-serif;max-width:900px;margin:30px auto}"
        "svg{max-width:100%;height:auto;border-bottom:1px solid #eee}"
        "h2{margin-top:32px;margin-bottom:4px}.warning{background:#fff4ce;padding:12px}</style>"
        "<h1>Wide provisional GPU proxy result</h1>"
        "<p class='warning'><b>Not a validated physical grasp or ergonomic optimum.</b> "
        "Eight-gene curved/bulged/elliptical rods with a phenomenological pinch-lift "
        "proxy. No free-form contact solver, MyoHand, food mesh, PPO, or real-world "
        "validation. Human visual review is required.</p>"
        f"<p>Device: {html.escape(str(result['device']))}; iterations: {result['search']['iterations']}; "
        f"elapsed: {result['search']['elapsed_seconds']:.1f} s; seed: {result['search']['seed']}.</p>"
        + "".join(rows) + "</html>")
    (directory / "index.html").write_text(document)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=30.0)
    parser.add_argument("--population", type=int, default=2048)
    parser.add_argument("--train-per-class", type=int, default=16)
    parser.add_argument("--validation-per-class", type=int, default=32)
    parser.add_argument("--test-per-class", type=int, default=64)
    parser.add_argument("--chunk-size", type=int, default=64)
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--random-iterations", type=int, default=12)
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
    baseline_params = torch.tensor([BASELINE_ROWS[name] for name in baseline_names],
                                   dtype=torch.float32, device=device)
    random_generator = torch.Generator(device="cpu").manual_seed(args.seed + 99)
    random_normalized = torch.rand((1, len(WIDE_GENES)), generator=random_generator).to(device)
    random_params = decode_normalized(random_normalized)
    baseline_params = torch.cat((baseline_params, random_params), dim=0)
    baseline_names.append("fixed_random_wide_reference")
    baseline_normalized = encode_normalized(baseline_params)

    mean = torch.full((len(WIDE_GENES),), 0.5, device=device)
    std = torch.full((len(WIDE_GENES),), 0.35, device=device)
    archive = []
    history = []
    start = time.monotonic()
    budget_seconds = max(5.0, args.minutes * 60.0 - 180.0)
    iteration = 0
    best_training_score = float("-inf")
    while (time.monotonic() - start < budget_seconds
           and iteration < args.max_iterations):
        if iteration < args.random_iterations:
            population = torch.rand((args.population, len(WIDE_GENES)), device=device)
        else:
            population = mean + std * torch.randn((args.population, len(WIDE_GENES)), device=device)
        population = population.clamp(0.0, 1.0)
        population[:baseline_params.shape[0]] = baseline_normalized
        parameters = decode_normalized(population)
        metrics = evaluate(parameters, train, config, args.chunk_size)
        scores = metrics["score"]
        elite_count = min(args.population, max(4, int(args.population * 0.05)))
        top = torch.topk(scores, elite_count)
        for index in top.indices.tolist():
            archive.append((float(scores[index].detach().cpu()),
                            parameters[index].detach().cpu()))
        archive.sort(key=lambda item: item[0], reverse=True)
        del archive[768:]
        elite = population[top.indices]
        if iteration < args.random_iterations:
            mean = elite.mean(dim=0)
            std = elite.std(dim=0).clamp(0.05, 0.45)
        else:
            mean = 0.65 * mean + 0.35 * elite.mean(dim=0)
            std = (0.65 * std + 0.35 * elite.std(dim=0)).clamp(0.012, 0.40)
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
                "iteration": iteration, "history": history, "archive_size": len(archive),
            })

    archive.extend((float("-inf"), row.detach().cpu()) for row in baseline_params)
    archive_params = torch.stack([row for _, row in archive], dim=0).to(device)
    # Save the archive before validation/review so a later writer error cannot
    # destroy the only copy of the selected candidates.
    write_json(args.output / "archive.json", {
        "genes": list(WIDE_GENES),
        "candidates": [{"training_score": score if math.isfinite(score) else None,
                        "parameters": [float(v) for v in row]}
                       for score, row in archive],
    })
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
        "status": "wide_provisional_proxy_result_not_physical_validation",
        "disclaimer": ("Eight-gene curved/bulged/elliptical two-rod proxy only. "
                       "No free-form contact solver, MyoHand, food mesh, PPO, or real-world validation."),
        "device": device_name,
        "genome": {
            "names": list(WIDE_GENES),
            "ranges": {
                "length_m": [0.080, 0.320], "handle_diameter_m": [0.004, 0.024],
                "tip_diameter_m": [0.002, 0.024], "alpha": [0.0, 1.0],
                "bulge": [0.0, 1.0], "bulge_u": [0.45, 0.98],
                "curvature": [-1.0, 1.0], "aspect": [0.25, 4.0],
            },
        },
        "config": asdict(config),
        "search": {
            "optimizer": "CEM with initial uniform exploration",
            "seed": args.seed, "iterations": iteration, "elapsed_seconds": elapsed,
            "population": args.population, "random_iterations": args.random_iterations,
            "train_per_class": args.train_per_class,
            "validation_per_class": args.validation_per_class,
            "test_per_class": args.test_per_class, "archive_size": len(archive),
            "class_names": list(CLASS_NAMES),
        },
        "selected": {
            "name": "best_archived_wide_candidate_on_validation",
            "parameters": parameter_dict(selected[0].detach().cpu()),
            "validation_metrics": selected_validation, "test_metrics": selected_test,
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
        writer.writerow(["rank", *WIDE_GENES, "validation_score", "training_score"])
        training_by_row = {tuple(float(v) for v in row): score for score, row in archive}
        order = torch.argsort(validation_metrics["score"], descending=True)[:50]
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
                  for name in baseline_names}, baseline_only_metrics, result)
    print(f"selected={parameter_dict(selected[0].detach().cpu())}", flush=True)
    print(f"selected_test={selected_test}", flush=True)
    print(f"baselines_test={baseline_test}", flush=True)
    print(f"wrote {args.output}", flush=True)


if __name__ == "__main__":
    main()
