import re
from pathlib import Path


DECLARE_CONSTRAINT_RE = re.compile(
    r"^\s*(?P<template>[A-Za-z][A-Za-z0-9_]*)\s*"
    r"\[(?P<args>[^\]]*)\]\s*"
    r"(?:\|[^;]*)?"
    r"(?:;\s*(?P<prob>[0-9]*\.?[0-9]+))?\s*$"
)


def normalize_activity_label(label):
    """Convert a full activity label to a process-mining friendly symbol."""
    normalized = label.strip().lower()
    separator = "zzdoubleunderscoreseparatorzz"
    normalized = re.sub(r"\s+-\s+", separator, normalized)
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized)
    normalized = normalized.strip("_")
    normalized = normalized.replace(separator, "__")
    return normalized


def adapt_trace_labels(traces):
    # normalize_activity_label is a pure function of the label, but BPI logs repeat
    # the same few hundred labels across hundreds of thousands of events. Memoize per
    # distinct label so the (5-regex) normalization runs once per label instead of
    # once per event. Result is bit-identical; only the redundant work is removed.
    label_cache = {}

    def cached_normalize(event_name):
        normalized = label_cache.get(event_name)
        if normalized is None:
            normalized = normalize_activity_label(event_name)
            label_cache[event_name] = normalized
        return normalized

    return [
        [
            (cached_normalize(event_name), timestamp, probability)
            for event_name, timestamp, probability in trace
        ]
        for trace in traces
    ]


def _split_decl_args(args_text):
    return [arg.strip() for arg in args_text.split(",") if arg.strip()]


def parse_decl_constraint(line, normalize_labels=False):
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or stripped.startswith("//"):
        return None

    match = DECLARE_CONSTRAINT_RE.match(stripped)
    if not match:
        return None

    template = match.group("template")
    args = _split_decl_args(match.group("args"))
    if normalize_labels:
        args = [normalize_activity_label(arg) for arg in args]

    probability = float(match.group("prob") or 1.0)
    return template, args, probability


def adapt_decl_file(input_file, output_file, normalize_labels=False):
    input_path = Path(input_file)
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    converted = 0
    skipped = []
    with input_path.open("r", encoding="utf-8") as infile, output_path.open(
        "w", encoding="utf-8"
    ) as outfile:
        for line_no, line in enumerate(infile, start=1):
            parsed = parse_decl_constraint(line, normalize_labels=normalize_labels)
            if parsed is None:
                if line.strip() and not line.lstrip().startswith(("activity", "bind")):
                    skipped.append((line_no, line.strip()))
                continue

            template, args, probability = parsed
            outfile.write(f"{template}({', '.join(args)}) : {probability}\n")
            converted += 1

    if converted == 0:
        raise ValueError(f"No Declare constraints could be converted from {input_file}")

    return {
        "input_file": str(input_path),
        "output_file": str(output_path),
        "converted": converted,
        "skipped": skipped,
    }
