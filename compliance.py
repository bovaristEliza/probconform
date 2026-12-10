import json
import math
import re
import time
from log_parser import create_log_text, create_log_xes
from negdis import tools
import os


CONSTRAINT_RE = re.compile(r"^(?P<template>[A-Za-z][A-Za-z0-9_]*)\((?P<args>.*)\)$")


def text_format_symbols():
    ranges = [
        (ord("A"), ord("Z")),
        (ord("a"), ord("z")),
        (0x00C0, 0x02AF),
        (0x0370, 0x052F),
        (0x1E00, 0x1EFF),
    ]
    for start, end in ranges:
        for codepoint in range(start, end + 1):
            symbol = chr(codepoint)
            if symbol.isalpha() and len(symbol) == 1:
                yield symbol


def parse_constraint_key(constraint):
    match = CONSTRAINT_RE.match(constraint)
    if not match:
        return None
    args = [arg.strip() for arg in match.group("args").split(",") if arg.strip()]
    return match.group("template"), args


def can_use_negdis_text_format(traces, constraints_dict=None):
    for trace, _probability in traces:
        if not trace:
            return False
        for event, _timestamp in trace:
            if not str(event):
                return False
    if constraints_dict is not None:
        for constraint in constraints_dict:
            if parse_constraint_key(constraint) is None:
                return False
    return True


def build_text_encoding(traces, constraints_dict):
    activities = []
    seen = set()

    def add_activity(activity):
        if activity not in seen:
            seen.add(activity)
            activities.append(activity)

    for trace, _probability in traces:
        for event, _timestamp in trace:
            add_activity(str(event))

    for constraint in constraints_dict:
        parsed = parse_constraint_key(constraint)
        if parsed is None:
            return None
        _template, args = parsed
        for arg in args:
            add_activity(arg)

    symbols = list(text_format_symbols())
    if len(activities) > len(symbols):
        return None

    return dict(zip(activities, symbols))


def encode_trace_for_text(trace, activity_encoding):
    return [(activity_encoding[str(event)], timestamp) for event, timestamp in trace]


def encode_constraint_for_text(constraint, activity_encoding):
    parsed = parse_constraint_key(constraint)
    if parsed is None:
        return None
    template, args = parsed
    encoded_args = [activity_encoding[arg] for arg in args]
    return f"{template}({','.join(encoded_args)})"


def create_encoded_constraints_file(constraints_dict, activity_encoding, temp_file):
    original_to_encoded = {}
    encoded_to_original = {}
    with open(temp_file, "w", encoding="utf-8") as outfile:
        for constraint in constraints_dict:
            encoded_constraint = encode_constraint_for_text(constraint, activity_encoding)
            if encoded_constraint is None:
                return None
            original_to_encoded[constraint] = encoded_constraint
            encoded_to_original[encoded_constraint] = constraint
            outfile.write(f"{encoded_constraint}\n")
    return original_to_encoded, encoded_to_original


def empty_trace_satisfaction(constraints_dict, templates_file):
    """Return each constraint's verdict on the empty trace.

    NegDis drops empty traces, so an empty possible world (every event of the
    trace absent) gets no verdict from it. Each template is a regular expression
    over the activity sequence, so its verdict on the empty trace is whether that
    expression fully matches the empty string, whatever its arguments: Existence,
    Init and Choice are violated; Absence, Response and Precedence are satisfied.
    """
    patterns = {}
    with open(templates_file, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or "):" not in line:
                continue
            head, regex = line.split("):", 1)
            patterns[head.split("(", 1)[0].strip()] = regex.strip()

    satisfaction = {}
    for constraint in constraints_dict:
        parsed = parse_constraint_key(constraint)
        if parsed is None or parsed[0] not in patterns:
            raise ValueError(f"Cannot evaluate {constraint!r} on the empty trace: unknown template")
        satisfaction[constraint] = re.fullmatch(patterns[parsed[0]], "") is not None
    return satisfaction


def add_timing(timing_breakdown, label, seconds):
    if timing_breakdown is not None:
        timing_breakdown[label] = timing_breakdown.get(label, 0.0) + seconds


def check_trace_compliance(
    traces,
    pos_logs,
    constraints_file,
    templates,
    modified_log_file="modified_log.xes",
    constraints_dict=None,
    timing_breakdown=None,
):
    if constraints_dict is None:
        constraints_parse_start = time.time()
        constraints_dict = parse_constraints(constraints_file)
        add_timing(
            timing_breakdown,
            "compliance_constraint_parsing",
            time.time() - constraints_parse_start,
        )

    base_name = os.path.splitext(os.path.basename(modified_log_file))[0]
    temp_constraints_file = f'temp_constraints_{base_name}.txt'

    try:
        # NegDis depends only on the ordered activity-name sequence. Deduplicate
        # compliance checks while retaining every world's probability below.
        unique_worlds = {}
        dedup_start = time.time()
        for trace, _probability in traces:
            key = tuple(event for event, _ in trace)
            if key not in unique_worlds:
                unique_worlds[key] = trace
        # NegDis drops empty traces, and a single empty trace would force the
        # slower XES input format, so the empty world is scored separately.
        has_empty_world = unique_worlds.pop((), None) is not None
        unique_trace_entries = [(trace, 1.0) for trace in unique_worlds.values()]
        add_timing(timing_breakdown, "compliance_deduplicate_worlds", time.time() - dedup_start)
        if os.environ.get("PROBCONFORM_WORLD_STATS") == "1":
            # Opt-in: number of worlds received and of distinct sequences checked.
            print(
                f"[probconform-world-stats] worlds={len(traces)} "
                f"unique_worlds={len(unique_worlds) + has_empty_world}",
                flush=True,
            )

        negdis_lookup = {}
        if unique_trace_entries:
            prepare_start = time.time()
            encoded_to_original_constraint = None
            activity_decoding = None
            if can_use_negdis_text_format(unique_trace_entries, constraints_dict):
                activity_encoding = build_text_encoding(unique_trace_entries, constraints_dict)
            else:
                activity_encoding = None

            if activity_encoding is not None:
                log_file = f"{base_name}.txt"
                log_format = "text"
                activity_decoding = {encoded: original for original, encoded in activity_encoding.items()}
                encoded_trace_entries = [
                    (encode_trace_for_text(trace, activity_encoding), probability)
                    for trace, probability in unique_trace_entries
                ]
                encoded_constraints = create_encoded_constraints_file(
                    constraints_dict,
                    activity_encoding,
                    temp_constraints_file,
                )
                if encoded_constraints is None:
                    create_temp_constraints_file(constraints_file, temp_constraints_file)
                    log_file = modified_log_file
                    log_format = "xes"
                    create_log_xes(unique_trace_entries, log_file)
                else:
                    _original_to_encoded_constraint, encoded_to_original_constraint = encoded_constraints
                    create_log_text(encoded_trace_entries, log_file)
            else:
                create_temp_constraints_file(constraints_file, temp_constraints_file)
                log_file = modified_log_file
                log_format = "xes"
                create_log_xes(unique_trace_entries, log_file)
            add_timing(timing_breakdown, "compliance_prepare_negdis_input", time.time() - prepare_start)

            negdis = tools.Negdis()
            negdis_start = time.time()
            result = negdis.check(log_file, temp_constraints_file, templates, fmt=log_format)
            add_timing(timing_breakdown, "compliance_negdis_run", time.time() - negdis_start)

            parse_start = time.time()
            try:
                negdis_results = json.loads(result.stdout)
            except json.JSONDecodeError as e:
                print("Error decoding JSON:", e)
                return 0.0
            add_timing(timing_breakdown, "compliance_parse_negdis_output", time.time() - parse_start)

            # Map each activity sequence to its constraint verdicts.
            lookup_start = time.time()
            if log_format == "text":
                negdis_lookup = {
                    tuple(activity_decoding[event] for event in r["trace"]): {
                        encoded_to_original_constraint[constraint]: sat
                        for constraint, sat in r["sat"].items()
                    }
                    for r in negdis_results
                }
            else:
                negdis_lookup = {tuple(r["trace"]): r["sat"] for r in negdis_results}
            add_timing(timing_breakdown, "compliance_build_lookup", time.time() - lookup_start)
        if has_empty_world:
            negdis_lookup[()] = empty_trace_satisfaction(constraints_dict, templates)

        # Precompute log(1 - q) once per constraint.
        aggregation_start = time.time()
        constraint_log_terms = {
            constraint: math.log(max(1e-20, 1 - prob))
            for constraint, prob in constraints_dict.items()
        }

        total_log_probability_sum = -math.inf
        for trace, orig_prob in traces:
            safe_orig_prob = max(1e-20, orig_prob)

            _, final_prob = check_compliance(trace, constraint_log_terms, negdis_lookup)
            safe_final_prob = max(1e-20, final_prob)
            log_final_prob = math.log(safe_final_prob) + math.log(safe_orig_prob)

            total_log_probability_sum = log_add(total_log_probability_sum, log_final_prob)

        result_value = math.exp(total_log_probability_sum)
        add_timing(
            timing_breakdown,
            "compliance_probability_aggregation",
            time.time() - aggregation_start,
        )
        return result_value

    finally:
        cleanup_start = time.time()
        if os.path.exists(temp_constraints_file):
            os.remove(temp_constraints_file)
        text_log_file = f"{base_name}.txt"
        if os.path.exists(text_log_file):
            os.remove(text_log_file)
        if os.path.exists(modified_log_file) and modified_log_file != "modified_log.xes":
            os.remove(modified_log_file)
        add_timing(timing_breakdown, "compliance_cleanup", time.time() - cleanup_start)


def log_add(log_x, log_y):
    if log_x == -math.inf:
        return log_y
    if log_y == -math.inf:
        return log_x
    if log_x > log_y:
        return log_x + math.log1p(math.exp(log_y - log_x))
    else:
        return log_y + math.log1p(math.exp(log_x - log_y))


def parse_constraints(constraints_file):
    constraints = {}
    with open(constraints_file, 'r') as file:
        for line in file:
            if ':' in line:
                constraint, prob = line.split(':')
                constraints[constraint.replace(' ', '').strip()] = float(prob.strip())
    return constraints


def create_temp_constraints_file(constraints_file, temp_file):
    with open(constraints_file, 'r') as infile, open(temp_file, 'w') as outfile:
        for line in infile:
            if ':' in line:
                constraint, _ = line.split(':')
                outfile.write(f"{constraint.strip()}\n")


def check_compliance(trace, constraint_log_terms, negdis_lookup):
    trace_events = tuple(event for event, _ in trace)
    sat_map = negdis_lookup.get(trace_events, {})

    total_log_probability = 0.0
    for constraint, log_term in constraint_log_terms.items():
        if not sat_map.get(constraint, False):
            total_log_probability += log_term

    return trace, math.exp(total_log_probability)
