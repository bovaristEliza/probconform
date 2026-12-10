#!/usr/bin/env python3
"""Make events of a prepared XES log uncertain, for runtime experiments.

Every trace gets k = min(n, eligible events, trace length - 1) uncertain events,
each with an occurrence probability drawn from U[pmin, pmax]. By default at least
one event per trace stays certain, so no possible world is empty (--allow-empty
lifts this cap). The probabilities are synthetic: the experiment measures the cost
of the event dimension on the structure of a real log (variants, trace lengths);
it is not a real-world event-uncertainty benchmark.

Placements
  variant   positions and probabilities are a deterministic function of the trace's
            activity sequence, so all traces of a variant stay one variant
            (variant grouping keeps working).
  trace     drawn independently for every trace, so almost every trace becomes its
            own variant (variant grouping is defeated).
  distinct  like `variant`, but positions with pairwise distinct activity labels are
            preferred; when the k uncertain events of a trace have distinct labels,
            its 2^k worlds are pairwise distinct sequences.
Scopes
  all            any event may become uncertain
  unconstrained  only events whose activity is not mentioned by any constraint of
                 --model (such uncertainty cannot change the compliance score for
                 most templates)
  model          only events whose activity IS mentioned by a constraint of --model,
                 the only events whose absence can change a verdict. A trace with
                 fewer such events than n gets all of them (counted in the manifest
                 as traces_with_k_lt_n).

Traces are read with ProbConform's own parser (log_parser.parse_xes), so the event
order is exactly the one the pipeline uses; the output XES carries nominal increasing
timestamps that preserve that order, plus a `prob` attribute on uncertain events.
A JSON manifest next to the output records parameters, input/output checksums and
the predicted number of possible worlds.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import quoteattr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from log_parser import parse_xes  # noqa: E402

DEFAULT_SEED = 20261130


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def constraint_activities(model: Path) -> set[str]:
    """Activities mentioned inside Template[...] of a .decl model."""
    acts: set[str] = set()
    for line in model.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*[A-Za-z0-9 ]+\[(.*?)\]", line)
        if m and not line.startswith("activity"):
            acts.update(a.strip() for a in m.group(1).split(","))
    return acts


def rng_for(seed: int, *parts: str) -> random.Random:
    digest = hashlib.sha256("\x1f".join((str(seed),) + parts).encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def choose_positions(acts, eligible, k, rng, placement):
    if placement != "distinct":
        return sorted(rng.sample(eligible, k))
    order = eligible[:]
    rng.shuffle(order)
    seen, first, rest = set(), [], []
    for pos in order:
        (rest if acts[pos] in seen else first).append(pos)
        seen.add(acts[pos])
    return sorted((first + rest)[:k])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", type=Path, required=True, help="input XES log")
    ap.add_argument("--n", type=int, required=True, help="uncertain events per trace (capped by eligible events)")
    ap.add_argument("--placement", choices=["variant", "trace", "distinct"], required=True)
    ap.add_argument("--scope", choices=["all", "unconstrained", "model"], default="all")
    ap.add_argument("--model", type=Path, help=".decl model (required for --scope unconstrained/model)")
    ap.add_argument("--pmin", type=float, default=0.6)
    ap.add_argument("--pmax", type=float, default=0.95)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--out", type=Path, required=True, help="output XES; manifest goes to <out>.json")
    ap.add_argument("--allow-empty", action="store_true",
                    help="allow all events of a trace to be uncertain (empty possible worlds)")
    args = ap.parse_args()
    if args.scope in ("unconstrained", "model") and args.model is None:
        ap.error(f"--scope {args.scope} needs --model")

    excluded = constraint_activities(args.model) if args.scope == "unconstrained" else set()
    included = constraint_activities(args.model) if args.scope == "model" else None
    traces = parse_xes(str(args.log), activity_key="concept:name")

    k_hist: Counter = Counter()
    distinct_label_traces = 0
    worlds_per_trace_total = 0          # sum over traces of 2^k  (no variant caching)
    variant_worlds: dict[tuple, int] = {}  # pipeline variant key -> 2^k  (with caching)
    events_total = uncertain_total = 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        fh.write('<log xes.version="1.0" xmlns="http://www.xes-standard.org/">\n')
        for idx, trace in enumerate(traces):
            acts = [name for name, _pos, _p in trace]
            eligible = [i for i, a in enumerate(acts)
                        if a not in excluded and (included is None or a in included)]
            k = min(args.n, len(eligible))
            if not args.allow_empty:
                k = min(k, len(acts) - 1)
            if args.placement == "trace":
                rng = rng_for(args.seed, args.placement, args.scope, str(args.n), f"trace{idx}")
            else:
                rng = rng_for(args.seed, args.placement, args.scope, str(args.n), *acts)
            positions = choose_positions(acts, eligible, k, rng, args.placement) if k else []
            probs = {pos: round(rng.uniform(args.pmin, args.pmax), 4) for pos in positions}

            k_hist[k] += 1
            if len({acts[p] for p in positions}) == k:
                distinct_label_traces += 1
            worlds_per_trace_total += 2 ** k
            variant_worlds[tuple((a, probs.get(i, 1.0)) for i, a in enumerate(acts))] = 2 ** k
            events_total += len(acts)
            uncertain_total += k

            fh.write(f'  <trace>\n    <string key="concept:name" value="case_{idx}"/>\n')
            for i, a in enumerate(acts):
                ts = f"2000-01-01T{i // 3600:02d}:{(i // 60) % 60:02d}:{i % 60:02d}.000+00:00"
                fh.write(f'    <event><string key="concept:name" value={quoteattr(a)}/>'
                         f'<date key="time:timestamp" value="{ts}"/>')
                if i in probs:
                    fh.write(f'<string key="prob" value="{probs[i]}"/>')
                fh.write("</event>\n")
            fh.write("  </trace>\n")
        fh.write("</log>\n")

    try:
        commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        commit = "unknown"

    manifest = {
        "input_log": str(args.log), "input_sha256": sha256(args.log),
        "output_log": str(args.out), "output_sha256": sha256(args.out),
        "n": args.n, "placement": args.placement, "scope": args.scope,
        "model": str(args.model) if args.model else None,
        "excluded_activities": sorted(excluded),
        "included_activities": sorted(included) if included is not None else None,
        "prob_range": [args.pmin, args.pmax], "seed": args.seed, "git_commit": commit,
        "allow_empty": args.allow_empty,
        "traces": len(traces), "events": events_total, "uncertain_events": uncertain_total,
        "pipeline_variants": len(variant_worlds),
        "k_histogram": {str(k): c for k, c in sorted(k_hist.items())},
        "traces_with_k_lt_n": sum(c for k, c in k_hist.items() if k < args.n),
        "traces_with_distinct_uncertain_labels": distinct_label_traces,
        "predicted_worlds_with_variant_caching": sum(variant_worlds.values()),
        "predicted_worlds_without_variant_caching": worlds_per_trace_total,
    }
    Path(str(args.out) + ".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in (
        "n", "placement", "scope", "pipeline_variants", "uncertain_events",
        "predicted_worlds_with_variant_caching", "predicted_worlds_without_variant_caching")}))


if __name__ == "__main__":
    main()
