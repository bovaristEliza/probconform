import argparse
import csv
import subprocess
import sys
from pathlib import Path


def parse_scenarios(value):
    scenarios = []
    for chunk in value.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "-" in chunk:
            start, end = chunk.split("-", maxsplit=1)
            scenarios.extend(range(int(start), int(end) + 1))
        else:
            scenarios.append(int(chunk))
    return scenarios


def find_log(logs_dir, year):
    matches = sorted(logs_dir.glob(f"*{year}*.xes"))
    if len(matches) != 1:
        found = ", ".join(str(match) for match in matches) or "none"
        raise FileNotFoundError(
            f"Expected exactly one XES log matching '*{year}*.xes' in {logs_dir}; found {found}"
        )
    return matches[0]


def build_command(args, log_file, model_file, output_dir, stats_file):
    command = [
        str(args.python),
        str(args.main),
        str(log_file),
        str(model_file),
        "--probabilistic_monitor_adapter",
        "--xes_activity_key",
        args.xes_activity_key,
        "--world_generator",
        args.world_generator,
        "--output_dir",
        str(output_dir),
        "--stats_output",
        str(stats_file),
        "--quiet_variants",
        "--batch_compliance",
    ]

    if args.normalize_activity_labels:
        command.append("--normalize_activity_labels")

    if args.templates:
        command.extend(["--templates", str(args.templates)])

    if args.max_traces is not None:
        command.extend(["--max_traces", str(args.max_traces)])

    return command


def main():
    parser = argparse.ArgumentParser(
        description="Run the ProbabilisticMonitor conformance-checking grid through ProbConform."
    )
    parser.add_argument(
        "--models_dir",
        required=True,
        type=Path,
        help="Directory containing ful_scenario_N.decl and viol_scenario_N.decl files.",
    )
    parser.add_argument(
        "--logs_dir",
        required=True,
        type=Path,
        help="Directory containing one XES log per year, e.g. files with 2016 and 2017 in their names.",
    )
    parser.add_argument(
        "--output_dir",
        default=Path("output/probabilistic_monitor"),
        type=Path,
        help="Directory for ProbConform outputs and the combined summary CSV.",
    )
    parser.add_argument(
        "--main",
        default=Path("main.py"),
        type=Path,
        help="Path to ProbConform main.py.",
    )
    parser.add_argument(
        "--python",
        default=Path(sys.executable),
        type=Path,
        help="Python executable to use.",
    )
    parser.add_argument(
        "--templates",
        default=Path("templates.txt"),
        type=Path,
        help="Declare templates file.",
    )
    parser.add_argument(
        "--years",
        nargs="+",
        default=["2016", "2017"],
        help="Log years to run.",
    )
    parser.add_argument(
        "--kinds",
        nargs="+",
        default=["ful", "viol"],
        choices=["ful", "viol"],
        help="Scenario families to run.",
    )
    parser.add_argument(
        "--scenarios",
        default="1-9",
        help="Scenario numbers, using comma/range syntax such as 1-9 or 1,2,3.",
    )
    parser.add_argument(
        "--xes_activity_key",
        default="Activity",
        help="XES event string key to use as the activity label.",
    )
    parser.add_argument(
        "--no_normalize_activity_labels",
        action="store_false",
        dest="normalize_activity_labels",
        help="Disable process-mining label normalization.",
    )
    parser.add_argument(
        "--world_generator",
        choices=["python", "prolog", "compare"],
        default="python",
        help="World-generation backend passed to main.py.",
    )
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Print commands without running them.",
    )
    parser.add_argument(
        "--max_traces",
        type=int,
        help="Process only the first N traces in each log; useful for fast smoke tests.",
    )
    parser.set_defaults(normalize_activity_labels=True)
    args = parser.parse_args()

    scenarios = parse_scenarios(args.scenarios)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    stats_dir = args.output_dir / "stats"
    stats_dir.mkdir(parents=True, exist_ok=True)
    summary_file = args.output_dir / "probabilistic_monitor_summary.csv"

    rows = []
    for kind in args.kinds:
        for scenario in scenarios:
            model_file = args.models_dir / f"{kind}_scenario_{scenario}.decl"
            if not model_file.exists():
                raise FileNotFoundError(f"Missing model file: {model_file}")

            for year in args.years:
                log_file = find_log(args.logs_dir, year)
                run_name = f"{kind}_scenario_{scenario}_{year}"
                run_output_dir = args.output_dir / run_name
                stats_file = stats_dir / f"{run_name}.txt"
                command = build_command(args, log_file, model_file, run_output_dir, stats_file)

                print(" ".join(command), flush=True)
                if args.dry_run:
                    status = "dry_run"
                else:
                    completed = subprocess.run(command, check=False)
                    status = "ok" if completed.returncode == 0 else f"failed:{completed.returncode}"
                    if completed.returncode != 0:
                        raise subprocess.CalledProcessError(completed.returncode, command)

                rows.append(
                    {
                        "kind": kind,
                        "scenario": scenario,
                        "year": year,
                        "log_file": log_file,
                        "model_file": model_file,
                        "stats_file": stats_file,
                        "status": status,
                    }
                )

    with summary_file.open("w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(
            csvfile,
            fieldnames=[
                "kind",
                "scenario",
                "year",
                "log_file",
                "model_file",
                "stats_file",
                "status",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote summary: {summary_file}")


if __name__ == "__main__":
    main()
