from log_parser import parse_xes
from compliance import check_trace_compliance, parse_constraints
from world_generator import compare_worlds, generate_worlds
from probabilistic_monitor_adapter import adapt_decl_file, adapt_trace_labels
from collections import defaultdict
from datetime import datetime
import argparse
import time
import os
from pathlib import Path
import csv


def generate_worlds_with_prolog(trace):
    from prolog_interface import run_prolog_query, parse_prolog_result

    prolog_query = f"test4({trace}, Result)"
    prolog_output, _ = run_prolog_query(prolog_query)
    return parse_prolog_result(prolog_output)


def generate_trace_worlds(trace, generator):
    if generator == "python":
        return generate_worlds(trace)

    if generator == "prolog":
        return generate_worlds_with_prolog(trace)

    python_worlds = generate_worlds(trace)
    prolog_worlds = generate_worlds_with_prolog(trace)
    matches, message = compare_worlds(prolog_worlds, python_worlds)
    if not matches:
        raise ValueError(f"Python world generator does not match Prolog: {message}")

    return python_worlds


def create_output_directories(base_output_dir="output"):
    """Create organized output directories"""
    dirs = {
        'base': Path(base_output_dir),
        'stats': Path(base_output_dir) / 'statistics',
        'csv': Path(base_output_dir) / 'csv',  # Add CSV directory
        'inputs': {
            'logs': Path(base_output_dir) / 'inputs' / 'logs',
            'constraints': Path(base_output_dir) / 'inputs' / 'constraints'
        }
    }
    
    # Create all directories
    dirs['base'].mkdir(parents=True, exist_ok=True)
    dirs['stats'].mkdir(parents=True, exist_ok=True)
    dirs['csv'].mkdir(parents=True, exist_ok=True)  # Create CSV directory
    dirs['inputs']['logs'].mkdir(parents=True, exist_ok=True)
    dirs['inputs']['constraints'].mkdir(parents=True, exist_ok=True)
    
    return dirs


def save_results_to_csv(output_dirs, experiment_name, results_data):
    """Save experiment results to CSV files"""
    
    # 1. Summary CSV (one row per experiment)
    summary_csv = output_dirs['csv'] / 'experiment_summary.csv'
    summary_exists = summary_csv.exists()
    
    with open(summary_csv, 'a', newline='') as f:
        writer = csv.writer(f)
        
        # Write header if file doesn't exist
        if not summary_exists:
            writer.writerow([
                'experiment_name', 'timestamp', 'log_file', 'constraints_file',
                'total_traces', 'unique_variants', 'det_traces_per_prob',
                'total_pipeline_time', 'avg_prolog_time', 'total_prolog_time',
                'avg_compliance_time', 'total_compliance_time',
                'total_compliance', 'average_compliance',
                # per-stage timing breakdown (current pipeline)
                'parsing_time', 'normalization_time', 'constraint_parsing_time',
                'variant_grouping_time', 'world_expansion_time',
                'negdis_compliance_time', 'other_overhead_time',
                # negdis compliance sub-stages
                'compliance_dedup_time', 'compliance_prepare_time',
                'compliance_negdis_run_time', 'compliance_parse_time',
                'compliance_build_lookup_time', 'compliance_aggregation_time',
                'compliance_cleanup_time', 'bottleneck_component'
            ])

        # Write experiment data
        writer.writerow([
            experiment_name,
            results_data['timestamp'],
            results_data['log_file'],
            results_data['constraints_file'],
            results_data['total_traces'],
            results_data['unique_variants'],
            results_data['det_traces_per_prob'],
            results_data['total_pipeline_time'],
            results_data['avg_prolog_time'],
            results_data['total_prolog_time'],
            results_data['avg_compliance_time'],
            results_data['total_compliance_time'],
            results_data['total_compliance'],
            results_data['average_compliance'],
            results_data['parsing_time'],
            results_data['normalization_time'],
            results_data['constraint_parsing_time'],
            results_data['variant_grouping_time'],
            results_data['world_expansion_time'],
            results_data['negdis_compliance_time'],
            results_data['other_overhead_time'],
            results_data['compliance_dedup_time'],
            results_data['compliance_prepare_time'],
            results_data['compliance_negdis_run_time'],
            results_data['compliance_parse_time'],
            results_data['compliance_build_lookup_time'],
            results_data['compliance_aggregation_time'],
            results_data['compliance_cleanup_time'],
            results_data['bottleneck_component']
        ])
    
    # 2. Detailed CSV (one row per variant)
    #detailed_csv = output_dirs['csv'] / f'variants_{experiment_name}.csv'
    
    #with open(detailed_csv, 'w', newline='') as f:
        #writer = csv.writer(f)
        
        # Write header
        #writer.writerow([
            #'experiment_name', 'variant_id', 'variant_count', 'compliance_value',
            #'prolog_time', 'compliance_time'
        #])
        
        # Write variant data
        #for i, variant_data in enumerate(results_data['variants'], 1):
            #writer.writerow([
                #experiment_name,
                #i,
                #variant_data['count'],
                #variant_data['compliance'],
                #variant_data['prolog_time'],
                #variant_data['compliance_time']
            #])


def main():
    total_start_time = time.time()  # Start timing the whole pipeline
    timing_breakdown = {}

    # Set up argument parser
    parser = argparse.ArgumentParser(description='Process compliance checking for event logs')
    parser.add_argument('log_file', help='Path to the log file (XML format)')
    parser.add_argument('constraints_file', help='Path to the constraints file')
    parser.add_argument('--pos_logs', default='log.xes', help='Path to positive logs file (default: log.xes)')
    parser.add_argument('--templates', default='templates.txt', help='Path to templates file (default: templates.txt)')
    parser.add_argument('--output_dir', default='output', help='Base output directory (default: output)')
    parser.add_argument('--stats_output', help='Path to statistics output file (default: auto-generated)')
    parser.add_argument(
        '--probabilistic_monitor_adapter',
        action='store_true',
        help='Convert ProbabilisticMonitor .decl constraints before running ProbConform'
    )
    parser.add_argument(
        '--normalize_activity_labels',
        action='store_true',
        help='Normalize full activity labels, e.g. "Payment application - Application - calculate" to payment_application__application__calculate'
    )
    parser.add_argument(
        '--xes_activity_key',
        default='concept:name',
        help='XES event string key to use as the activity label (default: concept:name; BPI logs also often provide Activity)'
    )
    parser.add_argument(
        '--quiet_variants',
        action='store_true',
        help='Suppress per-variant compliance logging; summary and stats files are still written'
    )
    parser.add_argument(
        '--batch_compliance',
        action='store_true',
        help='Evaluate all generated variant worlds in one negdis call instead of one call per variant'
    )
    parser.add_argument(
        '--no_variant_grouping',
        action='store_true',
        help=(
            'Ablation mode: process every trace independently instead of one '
            'representative per variant'
        )
    )
    parser.add_argument(
        '--max_traces',
        type=int,
        help='Process only the first N parsed traces; useful for fast smoke tests'
    )
    parser.add_argument(
        '--world_generator',
        choices=['python', 'prolog', 'compare'],
        default='python',
        help='World generation backend: python is fastest; compare verifies python against Prolog'
    )

    args = parser.parse_args()

    # Create organized output directories
    output_dirs = create_output_directories(args.output_dir)

     # Use parsed arguments
    file_path = args.log_file
    constraints_file = args.constraints_file
    pos_logs = args.pos_logs
    templates = args.templates

    # Generate organized output filenames
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_basename = os.path.splitext(os.path.basename(file_path))[0]
    constraints_basename = os.path.splitext(os.path.basename(constraints_file))[0]
    experiment_name = f"{log_basename}_{constraints_basename}_{timestamp}"

    adapter_report = None
    effective_constraints_file = constraints_file
    adapter_start = time.time()
    if args.probabilistic_monitor_adapter:
        adapted_name = f"{constraints_basename}_probconform_{timestamp}.txt"
        effective_constraints_file = output_dirs['inputs']['constraints'] / adapted_name
        adapter_report = adapt_decl_file(
            constraints_file,
            effective_constraints_file,
            normalize_labels=args.normalize_activity_labels,
        )
        effective_constraints_file = str(effective_constraints_file)
    timing_breakdown["constraint_adapter"] = time.time() - adapter_start
    
    # Organize output files in dedicated directories
    if args.stats_output:
        stats_output_file = args.stats_output
    else:
        stats_output_file = output_dirs['stats'] / f"stats_{experiment_name}.txt"
    
    # Convert Path objects to strings for compatibility
    stats_output_file = str(stats_output_file)

    parsing_start = time.time()
    traces = parse_xes(file_path, activity_key=args.xes_activity_key, max_traces=args.max_traces)
    timing_breakdown["log_parsing"] = time.time() - parsing_start

    normalization_start = time.time()
    if args.normalize_activity_labels:
        traces = adapt_trace_labels(traces)
    timing_breakdown["activity_label_normalization"] = time.time() - normalization_start

    trace_limit_start = time.time()
    if args.max_traces is not None:
        traces = traces[:args.max_traces]
    timing_breakdown["trace_limit"] = time.time() - trace_limit_start

    if not traces:
        raise ValueError(
            f"No traces were parsed from {file_path}. Check the XES file and --xes_activity_key."
        )

    constraints_parse_start = time.time()
    constraints_dict = parse_constraints(effective_constraints_file)
    timing_breakdown["constraint_parsing"] = time.time() - constraints_parse_start

    final_traces = traces
    
    # ---- GROUPING BY VARIANT ----
    grouping_start = time.time()
    variant_dict = defaultdict(list)
    if args.no_variant_grouping:
        # Give every trace its own group while leaving world generation,
        # compliance checking, and result aggregation unchanged. This is an
        # experimental ablation of variant grouping, not a production mode.
        for trace_index, trace in enumerate(final_traces):
            variant_dict[trace_index].append(trace)
    else:
        # Group traces by both event names and probabilities.
        for trace in final_traces:
            variant = tuple((ev, prob) for (ev, _, prob) in trace)
            variant_dict[variant].append(trace)
    # ---- END GROUPING BY VARIANT ----
    timing_breakdown["variant_grouping"] = time.time() - grouping_start

    world_generation_times = []
    compliance_times = []
    compliance_timing_breakdown = defaultdict(float)
    total_log_compliance = 0.0
    det_traces_count = 0

    if args.batch_compliance:
        weighted_worlds_start = time.time()
        weighted_worlds = []
        for variant, trace_group in variant_dict.items():
            representative_trace = trace_group[0]
            variant_count = len(trace_group)

            world_generation_start = time.time()
            traces_with_probabilities = generate_trace_worlds(
                representative_trace,
                args.world_generator,
            )
            world_generation_time = time.time() - world_generation_start
            world_generation_times.append(world_generation_time)
            det_traces_count += len(traces_with_probabilities)

            weighted_worlds.extend(
                (trace, probability * variant_count)
                for trace, probability in traces_with_probabilities
            )
        timing_breakdown["world_expansion_and_weighting"] = time.time() - weighted_worlds_start

        compliance_start = time.time()
        total_log_compliance = check_trace_compliance(
            weighted_worlds,
            pos_logs,
            effective_constraints_file,
            templates,
            f"modified_log_{experiment_name}.xes",
            constraints_dict,
            compliance_timing_breakdown,
        )
        compliance_time = time.time() - compliance_start
        compliance_times.append(compliance_time)
        timing_breakdown["negdis_compliance_check"] = compliance_time
    else:
        per_variant_loop_start = time.time()
        for variant, trace_group in variant_dict.items():
            # Use the first trace as representative; assume all traces are identical in event/prob
            representative_trace = trace_group[0]
            world_generation_start = time.time()
            traces_with_probabilities = generate_trace_worlds(
                representative_trace,
                args.world_generator,
            )
            world_generation_time = time.time() - world_generation_start
            world_generation_times.append(world_generation_time)
            det_traces_count = len(traces_with_probabilities)

            # Generate unique filenames for this job/variant
            #unique_modified_log = f"modified_log_{experiment_name}_{variant_count}.xes"
            #unique_compliance_log = f"compliance_log_{experiment_name}_{variant_count}.txt"
            
            #print(f"traces with probabilities: {traces_with_probabilities}")
            # For the variant, compute compliance ONCE:
            # check_trace_compliance expects a list of (trace, probability) pairs
            compliance_start = time.time()
            compliance_sum = check_trace_compliance(
                traces_with_probabilities,
                pos_logs,
                effective_constraints_file,
                templates,
                f"modified_log_{experiment_name}.xes",
                constraints_dict,
                compliance_timing_breakdown,
            )

            # Multiply by the number of times this variant occurs
            variant_count = len(trace_group)
            total_log_compliance += compliance_sum * variant_count

            if not args.quiet_variants:
                print(f"Variant {variant}: count={variant_count}, compliance={compliance_sum}")
                print(f"Total log compliance: {total_log_compliance}")

            # Log the compliance for this variant
            compliance_end = time.time()
            compliance_time = compliance_end - compliance_start
            compliance_times.append(compliance_time)
        timing_breakdown["world_expansion_and_weighting"] = sum(world_generation_times)
        timing_breakdown["negdis_compliance_check"] = sum(compliance_times)
        timing_breakdown["per_variant_loop_overhead"] = (
            time.time()
            - per_variant_loop_start
            - timing_breakdown["world_expansion_and_weighting"]
            - timing_breakdown["negdis_compliance_check"]
        )

        # Store details for CSV
        #variant_details.append({
            #'count': variant_count,
            #'compliance': compliance_sum,
            #'prolog_time': prolog_time,
            #'compliance_time': compliance_time
        #})
    
     # NORMALIZATION HERE
    result_normalization_start = time.time()
    average_log_compliance = total_log_compliance / len(final_traces)
    timing_breakdown["result_normalization"] = time.time() - result_normalization_start

    total_end_time = time.time()
    total_elapsed = total_end_time - total_start_time
    measured_breakdown = sum(timing_breakdown.values())
    timing_breakdown["other_python_overhead"] = max(0.0, total_elapsed - measured_breakdown)

    # Prepare statistics output
    stats_output = []
    stats_output.append("=" * 60)
    stats_output.append("COMPLIANCE CHECKING EXPERIMENT RESULTS")
    stats_output.append("=" * 60)
    stats_output.append(f"Log file: {file_path}")
    stats_output.append(f"Constraints file: {constraints_file}")
    if adapter_report:
        stats_output.append(f"Adapted constraints file: {effective_constraints_file}")
        stats_output.append(f"Adapted constraints converted: {adapter_report['converted']}")
        stats_output.append(f"Adapted constraints skipped: {len(adapter_report['skipped'])}")
    stats_output.append(f"XES activity key: {args.xes_activity_key}")
    stats_output.append(f"Normalize activity labels: {args.normalize_activity_labels}")
    if args.max_traces is not None:
        stats_output.append(f"Max traces: {args.max_traces}")
    stats_output.append(f"Experiment timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    stats_output.append("")
    stats_output.append("--- PROCESSING STATISTICS ---")
    stats_output.append(f"Total traces processed: {len(final_traces)}")
    stats_output.append(f"Unique variants found: {len(variant_dict)} out of {len(final_traces)} traces")
    stats_output.append(f"Variant grouping: {'disabled (ablation)' if args.no_variant_grouping else 'enabled'}")
    stats_output.append(f"World generator: {args.world_generator}")
    stats_output.append(f"Compliance mode: {'batch' if args.batch_compliance else 'per_variant'}")
    stats_output.append(f"Deterministic traces per probabilistic trace: {det_traces_count}")
    stats_output.append("")
    stats_output.append("--- TIMING STATISTICS ---")
    stats_output.append(f"Total pipeline time: {total_elapsed:.4f} seconds")
    stats_output.append("")
    stats_output.append("Pipeline time breakdown:")
    for label, seconds in timing_breakdown.items():
        percentage = (seconds / total_elapsed * 100) if total_elapsed else 0.0
        pretty_label = label.replace("_", " ").capitalize()
        stats_output.append(f"- {pretty_label}: {seconds:.4f} seconds ({percentage:.1f}%)")
    stats_output.append("")
    if world_generation_times:
        stats_output.append(f"Average world-generation time per variant: {sum(world_generation_times)/len(world_generation_times):.4f} seconds")
        stats_output.append(f"Total world-generation time: {sum(world_generation_times):.4f} seconds")
    if compliance_times:
        stats_output.append(f"Average compliance check time per variant: {sum(compliance_times)/len(compliance_times):.4f} seconds")
        stats_output.append(f"Total compliance check time: {sum(compliance_times):.4f} seconds")
    if compliance_timing_breakdown:
        stats_output.append("")
        stats_output.append("Compliance check breakdown:")
        total_compliance_timing = sum(compliance_timing_breakdown.values())
        for label, seconds in compliance_timing_breakdown.items():
            percentage = (seconds / total_compliance_timing * 100) if total_compliance_timing else 0.0
            pretty_label = label.replace("compliance_", "").replace("_", " ").capitalize()
            stats_output.append(f"- {pretty_label}: {seconds:.4f} seconds ({percentage:.1f}%)")
    stats_output.append("")
    stats_output.append("--- COMPLIANCE RESULTS ---")
    stats_output.append(f"Total compliance: {total_log_compliance}")
    stats_output.append(f"Average log compliance: {average_log_compliance:.6f}")
    stats_output.append("")
    stats_output.append("--- VARIANT DETAILS ---")
    for i, (variant, trace_group) in enumerate(variant_dict.items(), 1):
        stats_output.append(f"Variant {i}: {len(trace_group)} traces")
    stats_output.append("=" * 60)

    # Write statistics to file
    with open(stats_output_file, 'w') as f:
        f.write('\n'.join(stats_output))

    
    # Prepare data for CSV export
    results_data = {
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'log_file': os.path.basename(file_path),
        'constraints_file': os.path.basename(constraints_file),
        'total_traces': len(final_traces),
        'unique_variants': len(variant_dict),
        'det_traces_per_prob': det_traces_count,
        'total_pipeline_time': total_elapsed,
        'avg_prolog_time': sum(world_generation_times)/len(world_generation_times) if world_generation_times else 0,
        'total_prolog_time': sum(world_generation_times) if world_generation_times else 0,
        'avg_compliance_time': sum(compliance_times)/len(compliance_times) if compliance_times else 0,
        'total_compliance_time': sum(compliance_times) if compliance_times else 0,
        'total_compliance': total_log_compliance,
        'average_compliance': average_log_compliance,
    }

    # Per-stage timing breakdown (seconds), in the style of the lpad_compl
    # enhanced CSV: lets phase times be compared across many experiments without
    # opening each stats file. Missing stages default to 0.0.
    tb = timing_breakdown
    cb = compliance_timing_breakdown
    results_data.update({
        'parsing_time': tb.get('log_parsing', 0.0),
        'normalization_time': tb.get('activity_label_normalization', 0.0),
        'constraint_parsing_time': tb.get('constraint_parsing', 0.0),
        'variant_grouping_time': tb.get('variant_grouping', 0.0),
        'world_expansion_time': tb.get('world_expansion_and_weighting', 0.0),
        'negdis_compliance_time': tb.get('negdis_compliance_check', 0.0),
        'other_overhead_time': tb.get('other_python_overhead', 0.0),
        'compliance_dedup_time': cb.get('compliance_deduplicate_worlds', 0.0),
        'compliance_prepare_time': cb.get('compliance_prepare_negdis_input', 0.0),
        'compliance_negdis_run_time': cb.get('compliance_negdis_run', 0.0),
        'compliance_parse_time': cb.get('compliance_parse_negdis_output', 0.0),
        'compliance_build_lookup_time': cb.get('compliance_build_lookup', 0.0),
        'compliance_aggregation_time': cb.get('compliance_probability_aggregation', 0.0),
        'compliance_cleanup_time': cb.get('compliance_cleanup', 0.0),
        'bottleneck_component': max(tb, key=tb.get) if tb else '',
    })

    # Save to CSV
    save_results_to_csv(output_dirs, experiment_name, results_data)

    # Print summary to console
    print(f"\n--- EXPERIMENT COMPLETED ---")
    print(f"Output directory: {output_dirs['base']}")
    print(f"Statistics: {stats_output_file}")
    print(f"Input logs directory: {output_dirs['inputs']['logs']}")
    print(f"Input constraints directory: {output_dirs['inputs']['constraints']}")
    print(f"Average log compliance: {average_log_compliance:.6f}")
    print(f"Total processing time: {total_elapsed:.4f} seconds")

if __name__ == "__main__":
    main()



# python main.py <log_file> <constraints_file> [OPTIONS]
# python main.py path/to/your/log.xes output/inputs/constraints/model_0prob_21total.txt
