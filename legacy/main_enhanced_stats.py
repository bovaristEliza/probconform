from log_parser import parse_xes
from trace_utils import sort_events_by_timestamp
from prolog_interface import run_prolog_query, parse_prolog_result
from compliance import check_trace_compliance
from collections import defaultdict
import argparse
import time
import os
from pathlib import Path
import csv

def create_output_directories(base_output_dir="output"):
    """Create organized output directories"""
    dirs = {
        'base': Path(base_output_dir),
        'stats': Path(base_output_dir) / 'statistics',
        'csv': Path(base_output_dir) / 'csv',
        'inputs': {
            'logs': Path(base_output_dir) / 'inputs' / 'logs',
            'constraints': Path(base_output_dir) / 'inputs' / 'constraints'
        }
    }
    
    # Create all directories
    dirs['base'].mkdir(parents=True, exist_ok=True)
    dirs['stats'].mkdir(parents=True, exist_ok=True)
    dirs['csv'].mkdir(parents=True, exist_ok=True)
    dirs['inputs']['logs'].mkdir(parents=True, exist_ok=True)
    dirs['inputs']['constraints'].mkdir(parents=True, exist_ok=True)
    
    return dirs

def save_results_to_csv(output_dirs, experiment_name, results_data):
    """Save experiment results to CSV files with enhanced statistics"""
    
    # Enhanced summary CSV with component breakdown
    summary_csv = output_dirs['csv'] / 'experiment_summary_120log.csv'
    summary_exists = summary_csv.exists()
    
    with open(summary_csv, 'a', newline='') as f:
        writer = csv.writer(f)
        
        # Enhanced header with component timing breakdown
        if not summary_exists:
            writer.writerow([
                'experiment_name', 'timestamp', 'log_file', 'constraints_file',
                'total_traces', 'total_events', 'unique_events', 'unique_variants', 
                'variant_reduction_ratio', 'det_traces_total',
                'total_pipeline_time', 'parsing_time', 'mapping_time', 'sorting_time',
                'prolog_total_time', 'prolog_avg_time', 'prolog_min_time', 'prolog_max_time',
                'compliance_total_time', 'compliance_avg_time', 'compliance_calls',
                'total_compliance', 'average_compliance', 'bottleneck_component'
            ])
        
        # Write enhanced experiment data
        writer.writerow([
            experiment_name,
            results_data['timestamp'],
            results_data['log_file'],
            results_data['constraints_file'],
            results_data['total_traces'],
            results_data['total_events'],
            results_data['unique_events'],
            results_data['unique_variants'],
            results_data['variant_reduction_ratio'],
            results_data['det_traces_total'],
            results_data['total_pipeline_time'],
            results_data['parsing_time'],
            results_data['mapping_time'],
            results_data['sorting_time'],
            results_data['prolog_total_time'],
            results_data['prolog_avg_time'],
            results_data['prolog_min_time'],
            results_data['prolog_max_time'],
            results_data['compliance_total_time'],
            results_data['compliance_avg_time'],
            results_data['compliance_calls'],
            results_data['total_compliance'],
            results_data['average_compliance'],
            results_data['bottleneck_component']
        ])

def generate_enhanced_stats_output(file_path, constraints_file, stats, total_elapsed, 
                                 final_traces_count, average_compliance):
    """Generate comprehensive statistics output efficiently"""
    from datetime import datetime
    
    # Calculate component statistics efficiently
    prolog_stats = {
        'total': sum(stats['times']['prolog']),
        'avg': sum(stats['times']['prolog']) / len(stats['times']['prolog']) if stats['times']['prolog'] else 0,
        'min': min(stats['times']['prolog']) if stats['times']['prolog'] else 0,
        'max': max(stats['times']['prolog']) if stats['times']['prolog'] else 0,
        'calls': len(stats['times']['prolog'])
    }
    
    compliance_stats = {
        'total': sum(stats['times']['compliance']),
        'avg': sum(stats['times']['compliance']) / len(stats['times']['compliance']) if stats['times']['compliance'] else 0,
        'calls': len(stats['times']['compliance'])
    }
    
    # Identify bottleneck component
    components = [
        ('Parsing', stats['times']['parsing']),
        ('Mapping', stats['times']['mapping']),
        ('Sorting', stats['times']['sorting']),
        ('Prolog', prolog_stats['total']),
        ('Compliance', compliance_stats['total'])
    ]
    bottleneck = max(components, key=lambda x: x[1])
    
    output = []
    output.extend([
        "=" * 70,
        "ENHANCED COMPLIANCE CHECKING EXPERIMENT RESULTS",
        "=" * 70,
        f"Log file: {file_path}",
        f"Constraints file: {constraints_file}",
        f"Experiment timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "--- COMPONENT TIMING BREAKDOWN ---"
    ])
    
    # Component timing with percentages
    for name, time_val in components:
        percentage = (time_val / total_elapsed * 100) if total_elapsed > 0 else 0
        output.append(f"{name}: {time_val:.4f}s ({percentage:.1f}%)")
    
    output.extend([
        f"Total Pipeline Time: {total_elapsed:.4f}s",
        "",
        "--- DETAILED PROCESSING STATISTICS ---",
        f"Total traces processed: {final_traces_count}",
        f"Total events parsed: {stats['counts']['events']}",
        f"Average events per trace: {stats['counts']['events']/final_traces_count:.2f}",
        f"Unique event types discovered: {stats['counts']['unique_events']}",
        f"Unique variants found: {stats['counts']['variants']}",
        f"Variant reduction efficiency: {stats['counts']['variants']/final_traces_count*100:.1f}% variants cover 100% traces",
        f"Reduction ratio: {final_traces_count/stats['counts']['variants']:.2f}x",
        f"Total deterministic traces generated: {stats['counts']['det_traces_total']}",
        f"Avg deterministic traces per variant: {stats['counts']['det_traces_total']/stats['counts']['variants']:.2f}",
        "",
        "--- PROLOG PROCESSING ANALYSIS ---",
        f"Total Prolog calls: {prolog_stats['calls']}",
        f"Total Prolog time: {prolog_stats['total']:.4f}s",
        f"Average time per call: {prolog_stats['avg']:.4f}s",
        f"Fastest call: {prolog_stats['min']:.4f}s",
        f"Slowest call: {prolog_stats['max']:.4f}s",
        f"Time variance: {prolog_stats['max'] - prolog_stats['min']:.4f}s",
        "",
        "--- COMPLIANCE CHECKING ANALYSIS ---",
        f"Total compliance calls: {compliance_stats['calls']}",
        f"Total compliance time: {compliance_stats['total']:.4f}s",
        f"Average time per call: {compliance_stats['avg']:.4f}s",
        f"Estimated negdis invocations: {stats['counts']['det_traces_total']}",
        f"Average time per negdis call: {compliance_stats['total']/stats['counts']['det_traces_total']:.4f}s" if stats['counts']['det_traces_total'] > 0 else "N/A",
        "",
        "--- PERFORMANCE INSIGHTS ---",
        f"Performance bottleneck: {bottleneck[0]} ({bottleneck[1]:.4f}s, {bottleneck[1]/total_elapsed*100:.1f}% of total time)",
    ])
    
    # Efficiency assessment
    efficiency_ratio = final_traces_count / stats['counts']['variants']
    if efficiency_ratio > 3:
        efficiency_msg = f"Excellent efficiency: {efficiency_ratio:.1f}x trace reduction from variant grouping"
    elif efficiency_ratio > 2:
        efficiency_msg = f"Good efficiency: {efficiency_ratio:.1f}x trace reduction from variant grouping"
    elif efficiency_ratio > 1.5:
        efficiency_msg = f"Moderate efficiency: {efficiency_ratio:.1f}x trace reduction from variant grouping"
    else:
        efficiency_msg = f"Low efficiency: {efficiency_ratio:.1f}x trace reduction (consider log diversity)"
    
    output.extend([
        efficiency_msg,
        f"Processing rate: {final_traces_count/total_elapsed:.1f} traces/second",
        f"Event processing rate: {stats['counts']['events']/total_elapsed:.1f} events/second",
        "",
        "--- COMPLIANCE RESULTS ---",
        f"Total weighted compliance: {stats['compliance']['total']}",
        f"Average log compliance: {average_compliance:.6f}",
        f"Compliance distribution: {len([c for c in stats['compliance']['values'] if c > 0.5])} variants > 0.5 compliance",
        "",
        "--- VARIANT DISTRIBUTION ---"
    ])
    
    # Add variant size distribution
    variant_sizes = [len(group) for group in stats['variant_groups']]
    if variant_sizes:
        output.extend([
            f"Largest variant: {max(variant_sizes)} traces",
            f"Smallest variant: {min(variant_sizes)} traces",
            f"Average variant size: {sum(variant_sizes)/len(variant_sizes):.2f} traces",
            f"Median variant size: {sorted(variant_sizes)[len(variant_sizes)//2]} traces"
        ])
    
    output.append("=" * 70)
    return output

def main():
    # Set up argument parser
    parser = argparse.ArgumentParser(description='Process compliance checking for event logs')
    parser.add_argument('log_file', help='Path to the log file (XML format)')
    parser.add_argument('constraints_file', help='Path to the constraints file')
    parser.add_argument('--pos_logs', default='log.xes', help='Path to positive logs file (default: log.xes)')
    parser.add_argument('--templates', default='templates.txt', help='Path to templates file (default: templates.txt)')
    parser.add_argument('--output_dir', default='output', help='Base output directory (default: output)')
    parser.add_argument('--stats_output', help='Path to statistics output file (default: auto-generated)')

    args = parser.parse_args()

    # Create organized output directories
    output_dirs = create_output_directories(args.output_dir)

    # Use parsed arguments
    file_path = args.log_file
    constraints_file = args.constraints_file
    pos_logs = args.pos_logs
    templates = args.templates

    # Generate organized output filenames
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_basename = os.path.splitext(os.path.basename(file_path))[0]
    constraints_basename = os.path.splitext(os.path.basename(constraints_file))[0]
    experiment_name = f"{log_basename}_{constraints_basename}_{timestamp}"

    # Organize output files in dedicated directories
    if args.stats_output:
        stats_output_file = args.stats_output
    else:
        stats_output_file = output_dirs['stats'] / f"stats_{experiment_name}.txt"
    
    # Convert Path objects to strings for compatibility
    stats_output_file = str(stats_output_file)

    # Initialize comprehensive statistics tracking
    stats = {
        'times': {
            'total_start': time.time(),
            'parsing': 0,
            'mapping': 0,
            'sorting': 0,
            'prolog': [],
            'compliance': []
        },
        'counts': {
            'traces': 0,
            'events': 0,
            'unique_events': 0,
            'variants': 0,
            'det_traces_total': 0
        },
        'compliance': {
            'total': 0.0,
            'values': []
        },
        'variant_groups': []  # Store for distribution analysis
    }

    # Efficient parsing with immediate counting
    print("Starting log parsing...")
    parsing_start = time.time()
    traces = parse_xes(file_path)
    stats['times']['parsing'] = time.time() - parsing_start
    stats['counts']['traces'] = len(traces)
    stats['counts']['events'] = sum(len(trace) for trace in traces)
    
    stats['counts']['unique_events'] = len({event for trace in traces for event, _, _ in trace})

    # Combined sorting and grouping for efficiency
    print("Processing traces and grouping variants...")
    sorting_start = time.time()
    variant_dict = defaultdict(list)

    for mapped_trace in traces:
        sorted_trace = sort_events_by_timestamp(mapped_trace)
        # Group immediately instead of storing intermediate final_traces
        variant = tuple((ev, prob) for (ev, _, prob) in sorted_trace)
        variant_dict[variant].append(sorted_trace)
    
    stats['times']['sorting'] = time.time() - sorting_start
    stats['counts']['variants'] = len(variant_dict)
    final_traces_count = sum(len(group) for group in variant_dict.values())
    stats['variant_groups'] = list(variant_dict.values())  # Store for analysis

    print(f"Found {stats['counts']['variants']} unique variants from {final_traces_count} traces")

    # Process variants with enhanced tracking
    print("Processing variants...")
    for i, (variant, trace_group) in enumerate(variant_dict.items(), 1):
        print(f"Processing variant {i}/{len(variant_dict)}...")
        
        # Use the first trace as representative
        representative_trace = trace_group[0]
        prolog_query = f"test4({representative_trace}, Result)"
        
        # Single timing measurement per operation
        prolog_start = time.time()
        prolog_output, _ = run_prolog_query(prolog_query)  # Ignore internal timing to avoid double counting
        prolog_time = time.time() - prolog_start
        stats['times']['prolog'].append(prolog_time)
        
        traces_with_probabilities = parse_prolog_result(prolog_output)
        stats['counts']['det_traces_total'] += len(traces_with_probabilities)

        # Compliance checking with timing
        compliance_start = time.time()
        compliance_sum = check_trace_compliance(
            traces_with_probabilities, pos_logs, constraints_file, templates, 
            "compliance_log.txt", f"modified_log_{experiment_name}.xes"
        )
        compliance_time = time.time() - compliance_start
        stats['times']['compliance'].append(compliance_time)

        # Weight compliance by variant frequency
        variant_count = len(trace_group)
        weighted_compliance = compliance_sum * variant_count
        stats['compliance']['total'] += weighted_compliance
        stats['compliance']['values'].append(compliance_sum)

        print(f"Variant {i}: {variant_count} traces, compliance={compliance_sum:.6f}")

        

    # Calculate final metrics
    total_elapsed = time.time() - stats['times']['total_start']
    average_compliance = stats['compliance']['total'] / final_traces_count

    print(f"Total log compliance: {stats['compliance']['total']}")
    print(f"Average log compliance: {average_compliance:.6f}")

    # Generate enhanced statistics output
    stats_output_lines = generate_enhanced_stats_output(
        file_path, constraints_file, stats, total_elapsed, 
        final_traces_count, average_compliance
    )

    # Write statistics to file
    with open(stats_output_file, 'w') as f:
        f.write('\n'.join(stats_output_lines))

    # Calculate component statistics for CSV
    prolog_times = stats['times']['prolog']
    compliance_times = stats['times']['compliance']
    
    # Identify bottleneck
    component_times = [
        ('Parsing', stats['times']['parsing']),
        ('Mapping', stats['times']['mapping']),
        ('Sorting', stats['times']['sorting']),
        ('Prolog', sum(prolog_times)),
        ('Compliance', sum(compliance_times))
    ]
    bottleneck_component = max(component_times, key=lambda x: x[1])[0]

    # Prepare enhanced data for CSV export
    results_data = {
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'log_file': os.path.basename(file_path),
        'constraints_file': os.path.basename(constraints_file),
        'total_traces': final_traces_count,
        'total_events': stats['counts']['events'],
        'unique_events': stats['counts']['unique_events'],
        'unique_variants': stats['counts']['variants'],
        'variant_reduction_ratio': final_traces_count / stats['counts']['variants'] if stats['counts']['variants'] > 0 else 0,
        'det_traces_total': stats['counts']['det_traces_total'],
        'total_pipeline_time': total_elapsed,
        'parsing_time': stats['times']['parsing'],
        'mapping_time': stats['times']['mapping'],
        'sorting_time': stats['times']['sorting'],
        'prolog_total_time': sum(prolog_times) if prolog_times else 0,
        'prolog_avg_time': sum(prolog_times)/len(prolog_times) if prolog_times else 0,
        'prolog_min_time': min(prolog_times) if prolog_times else 0,
        'prolog_max_time': max(prolog_times) if prolog_times else 0,
        'compliance_total_time': sum(compliance_times) if compliance_times else 0,
        'compliance_avg_time': sum(compliance_times)/len(compliance_times) if compliance_times else 0,
        'compliance_calls': len(compliance_times),
        'total_compliance': stats['compliance']['total'],
        'average_compliance': average_compliance,
        'bottleneck_component': bottleneck_component
    }

    # Save to CSV
    save_results_to_csv(output_dirs, experiment_name, results_data)

    # Print enhanced summary to console
    print(f"\n--- EXPERIMENT COMPLETED ---")
    print(f"Output directory: {output_dirs['base']}")
    print(f"Statistics: {stats_output_file}")
    print(f"CSV summary: {output_dirs['csv']}/experiment_summary.csv")
    print(f"Processed {final_traces_count} traces in {stats['counts']['variants']} variants")
    print(f"Average log compliance: {average_compliance:.6f}")
    print(f"Total processing time: {total_elapsed:.4f} seconds")
    print(f"Processing rate: {final_traces_count/total_elapsed:.1f} traces/second")
    print(f"Performance bottleneck: {bottleneck_component}")

if __name__ == "__main__":
    main()