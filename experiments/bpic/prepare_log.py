"""Prepare a BPIC log for the ProbConform vs ProbabilisticMonitor benchmark.

Produces two plain XES files (discovery / conformance) that are fed unchanged to
both tools, so both see exactly the same traces:

* keeps only events whose lifecycle:transition is "complete" (case-insensitive;
  events without a lifecycle attribute are kept);
* optionally keeps only events whose concept:name has a given prefix
  (e.g. 'A_' for the application-state events of BPI 2012);
* orders events of a trace by timestamp (stable, so ties keep file order) and
  writes timestamps in UTC, so ProbConform's string-based timestamp sort and the
  Java tool's file order agree;
* drops traces left empty by the filters;
* splits cases by case start time (first event): discovery = earlier cases,
  conformance = later cases, mirroring the 2015 -> 2016 drift of Alman et al.'s
  BPI 2018 protocol.

Activity names that contain characters with a meaning in the .decl syntax
(',', '[', ']', ';', '|') are rewritten; the mapping is reported in stats.json.

Usage:
  python -I experiments/bpic/prepare_log.py LOG.xes[.gz] --out_dir data/bpic/<name> \
      [--split_fraction 0.5 | --split_date 2012-01-01] [--name_prefix A_]
"""

import argparse
import gzip
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import quoteattr

FORBIDDEN = {",": " ", "[": "(", "]": ")", ";": " ", "|": "/"}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _open(path):
    return gzip.open(path, "rb") if str(path).endswith(".gz") else open(path, "rb")


def _parse_time(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sanitize(name, mapping):
    clean = name
    for bad, good in FORBIDDEN.items():
        clean = clean.replace(bad, good)
    clean = " ".join(clean.split())
    if clean != name:
        mapping[name] = clean
    return clean


def read_log(path, name_prefix=None):
    """Yield (case_id, [(name, datetime_utc)]) after filtering and ordering."""
    mapping = {}
    cases = []
    dropped_events = Counter()
    with _open(path) as handle:
        for _, elem in ET.iterparse(handle, events=("end",)):
            if _local(elem.tag) != "trace":
                continue
            case_id = None
            events = []
            for child in elem:
                tag = _local(child.tag)
                if tag == "string" and child.get("key") == "concept:name":
                    case_id = child.get("value")
                elif tag == "event":
                    attrs = {a.get("key"): a.get("value") for a in child}
                    life = attrs.get("lifecycle:transition")
                    if life is not None and life.lower() != "complete":
                        dropped_events["lifecycle"] += 1
                        continue
                    name = attrs.get("concept:name")
                    if name_prefix and not name.startswith(name_prefix):
                        dropped_events["prefix"] += 1
                        continue
                    ts = attrs.get("time:timestamp")
                    events.append((sanitize(name, mapping), _parse_time(ts), len(events)))
            elem.clear()
            if not events:
                dropped_events["empty_trace"] += 1
                continue
            events.sort(key=lambda e: (e[1], e[2]))
            cases.append((case_id, [(n, t) for n, t, _ in events]))
    return cases, mapping, dict(dropped_events)


XES_HEADER = """<?xml version="1.0" encoding="UTF-8" ?>
<log xes.version="1.0" xes.features="nested-attributes" openxes.version="1.0RC7" xmlns="http://www.xes-standard.org/">
\t<extension name="Lifecycle" prefix="lifecycle" uri="http://www.xes-standard.org/lifecycle.xesext"/>
\t<extension name="Time" prefix="time" uri="http://www.xes-standard.org/time.xesext"/>
\t<extension name="Concept" prefix="concept" uri="http://www.xes-standard.org/concept.xesext"/>
"""


def write_xes(path, cases):
    with open(path, "w", encoding="utf-8") as out:
        out.write(XES_HEADER)
        for case_id, events in cases:
            out.write(f'\t<trace>\n\t\t<string key="concept:name" value={quoteattr(str(case_id))}/>\n')
            for name, ts in events:
                stamp = ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}+00:00"
                out.write(
                    "\t\t<event>\n"
                    f'\t\t\t<string key="concept:name" value={quoteattr(name)}/>\n'
                    '\t\t\t<string key="lifecycle:transition" value="complete"/>\n'
                    f'\t\t\t<date key="time:timestamp" value="{stamp}"/>\n'
                    "\t\t</event>\n"
                )
            out.write("\t</trace>\n")
        out.write("</log>\n")


def describe(cases):
    variants = Counter(tuple(n for n, _ in ev) for _, ev in cases)
    lengths = [len(ev) for _, ev in cases]
    return {
        "cases": len(cases),
        "events": sum(lengths),
        "activities": len({n for _, ev in cases for n, _ in ev}),
        "variants": len(variants),
        "mean_trace_length": round(sum(lengths) / len(cases), 2),
        "max_trace_length": max(lengths),
        "first_case_start": min(ev[0][1] for _, ev in cases).isoformat(),
        "last_case_start": max(ev[0][1] for _, ev in cases).isoformat(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("log", type=Path)
    parser.add_argument("--out_dir", required=True, type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--split_fraction", type=float, default=0.5,
                       help="Fraction of cases (by start time) used for discovery.")
    group.add_argument("--split_date", help="Cases starting before this date (UTC) go to discovery.")
    parser.add_argument("--name_prefix", help="Keep only events whose name starts with this prefix.")
    args = parser.parse_args()

    cases, mapping, dropped = read_log(args.log, args.name_prefix)
    cases.sort(key=lambda c: c[1][0][1])
    if args.split_date:
        cut = _parse_time(args.split_date)
        discovery = [c for c in cases if c[1][0][1] < cut]
        conformance = [c for c in cases if c[1][0][1] >= cut]
    else:
        k = round(len(cases) * args.split_fraction)
        discovery, conformance = cases[:k], cases[k:]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_xes(args.out_dir / "discovery.xes", discovery)
    write_xes(args.out_dir / "conformance.xes", conformance)
    stats = {
        "source": str(args.log),
        "filters": {"lifecycle": "complete", "name_prefix": args.name_prefix},
        "split": {"date": args.split_date} if args.split_date else {"fraction": args.split_fraction},
        "dropped": dropped,
        "renamed_activities": mapping,
        "full": describe(cases),
        "discovery": describe(discovery),
        "conformance": describe(conformance),
    }
    (args.out_dir / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({k: stats[k] for k in ("dropped", "full", "discovery", "conformance")}, indent=2))
    if mapping:
        print(f"Renamed {len(mapping)} activity names; see stats.json")


if __name__ == "__main__":
    main()
