#!/usr/bin/env python3
"""Run a paired variant-grouping ablation and summarize the timings."""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import subprocess
import sys
from pathlib import Path


TIMING_COLUMNS = (
    "total_pipeline_time",
    "parsing_time",
    "variant_grouping_time",
    "world_expansion_time",
    "negdis_compliance_time",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("log_file", type=Path)
    parser.add_argument("constraints_file", type=Path)
    parser.add_argument("--output_dir", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--templates", type=Path, default=Path("templates.txt"))
    parser.add_argument("--max_traces", type=int)
    return parser.parse_args()


def read_result(path: Path) -> dict[str, str]:
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 1:
        raise RuntimeError(f"Expected one result row in {path}, found {len(rows)}")
    return rows[0]


def main() -> None:
    args = parse_args()
    if args.repetitions < 1:
        raise ValueError("--repetitions must be at least 1")

    repo = Path(__file__).resolve().parents[1]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_rows: list[dict[str, str | int | float]] = []

    for repetition in range(1, args.repetitions + 1):
        # Alternate execution order to limit warm-cache/order bias.
        modes = ("grouped", "ungrouped")
        if repetition % 2 == 0:
            modes = tuple(reversed(modes))

        for mode in modes:
            run_dir = args.output_dir / f"rep_{repetition}_{mode}"
            stats_file = run_dir / "statistics.txt"
            command = [
                sys.executable,
                str(repo / "main.py"),
                str(args.log_file),
                str(args.constraints_file),
                "--world_generator",
                "python",
                "--batch_compliance",
                "--quiet_variants",
                "--templates",
                str(args.templates),
                "--output_dir",
                str(run_dir),
                "--stats_output",
                str(stats_file),
            ]
            if args.max_traces is not None:
                command.extend(("--max_traces", str(args.max_traces)))
            if mode == "ungrouped":
                command.append("--no_variant_grouping")

            print(f"[repetition {repetition}] {mode}", flush=True)
            subprocess.run(command, cwd=repo, check=True)
            result = read_result(run_dir / "csv" / "experiment_summary.csv")

            row: dict[str, str | int | float] = {
                "repetition": repetition,
                "mode": mode,
                "total_traces": int(float(result["total_traces"])),
                "processed_representatives": int(float(result["unique_variants"])),
                "generated_worlds": int(float(result["det_traces_per_prob"])),
                "average_compliance": float(result["average_compliance"]),
            }
            for column in TIMING_COLUMNS:
                row[column] = float(result[column])
            row["post_parsing_time"] = (
                float(result["total_pipeline_time"])
                - float(result["parsing_time"])
            )
            raw_rows.append(row)

        repetition_rows = [
            row for row in raw_rows if row["repetition"] == repetition
        ]
        grouped_score = float(
            next(row for row in repetition_rows if row["mode"] == "grouped")[
                "average_compliance"
            ]
        )
        ungrouped_score = float(
            next(row for row in repetition_rows if row["mode"] == "ungrouped")[
                "average_compliance"
            ]
        )
        if not math.isclose(grouped_score, ungrouped_score, rel_tol=1e-10, abs_tol=1e-12):
            raise RuntimeError(
                "Ablation changed the compliance result: "
                f"grouped={grouped_score}, ungrouped={ungrouped_score}"
            )

    raw_path = args.output_dir / "variant_ablation_raw.csv"
    with raw_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(raw_rows[0]))
        writer.writeheader()
        writer.writerows(raw_rows)

    metric_columns = (*TIMING_COLUMNS, "post_parsing_time")
    medians: dict[str, dict[str, float]] = {}
    for mode in ("grouped", "ungrouped"):
        mode_rows = [row for row in raw_rows if row["mode"] == mode]
        medians[mode] = {
            metric: statistics.median(float(row[metric]) for row in mode_rows)
            for metric in metric_columns
        }

    summary_path = args.output_dir / "variant_ablation_summary.csv"
    with summary_path.open("w", newline="") as handle:
        fields = ("metric", "grouped_median_s", "ungrouped_median_s", "speedup")
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for metric in metric_columns:
            grouped = medians["grouped"][metric]
            ungrouped = medians["ungrouped"][metric]
            writer.writerow(
                {
                    "metric": metric,
                    "grouped_median_s": grouped,
                    "ungrouped_median_s": ungrouped,
                    "speedup": ungrouped / grouped if grouped else float("inf"),
                }
            )

    print(f"Raw results: {raw_path}")
    print(f"Median summary: {summary_path}")


if __name__ == "__main__":
    main()
