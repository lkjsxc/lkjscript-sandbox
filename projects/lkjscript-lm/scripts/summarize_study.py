#!/usr/bin/env python3
"""Summarize multi-seed experiments: means, stds, paired comparisons, markdown tables."""
import argparse
import csv
import glob
import json
import os
import re
import sys
from collections import defaultdict
from itertools import combinations
from math import exp, isinf, sqrt


class SafeJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder that handles inf/-inf by converting to strings."""
    def encode(self, obj):
        # First convert inf/-inf to strings in the object
        def convert_inf(o):
            if isinstance(o, float):
                if isinf(o):
                    return 'inf' if o > 0 else '-inf'
            elif isinstance(o, dict):
                return {k: convert_inf(v) for k, v in o.items()}
            elif isinstance(o, list):
                return [convert_inf(item) for item in o]
            return o
        
        converted = convert_inf(obj)
        return super().encode(converted)


def parse_args():
    parser = argparse.ArgumentParser(description="Summarize multi-seed study results")
    parser.add_argument("--ckpt-dir", default="checkpoints", help="Directory with training CSVs")
    parser.add_argument("--agent-dir", default="artifacts/agent", help="Directory with agent summary logs")
    parser.add_argument("--out-json", default="artifacts/study_summary.json", help="Output JSON path")
    parser.add_argument("--out-md", default="artifacts/study_summary.md", help="Output Markdown path")
    parser.add_argument("--arms", default=None, help="Comma-separated list of arm names (auto-discover if not provided)")
    parser.add_argument("--seeds", default=None, help="Comma-separated list of seeds (auto-discover if not provided)")
    return parser.parse_args()


def discover_arms_and_seeds(ckpt_dir):
    """Discover arms and seeds from CSV filenames like <arm>_s<seed>.csv or <arm>.csv.
    
    Uses sentinel None for unseeded files to avoid duplicate seed 0 when both
    <arm>.csv and <arm>_s0.csv exist.
    """
    arms = set()
    seeds = set()
    
    pattern_multi = re.compile(r'^(.+)_s(\d+)\.csv$')
    pattern_single = re.compile(r'^(.+)\.csv$')
    
    if not os.path.isdir(ckpt_dir):
        return sorted(arms), sorted(seeds)
    
    # First pass: collect all multi-seed files
    all_files = [f for f in os.listdir(ckpt_dir) if f.endswith('.csv')]
    seeded_files = set()
    
    for fname in all_files:
        m = pattern_multi.match(fname)
        if m:
            arm = m.group(1)
            seed = int(m.group(2))
            arms.add(arm)
            seeds.add(seed)
            seeded_files.add(fname)
    
    # Second pass: handle single-seed files, but only if no _s0.csv exists
    for fname in all_files:
        if fname in seeded_files:
            continue
        m = pattern_single.match(fname)
        if m:
            arm_name = m.group(1)
            # Check if there's a corresponding _s0.csv
            has_seeded_0 = f"{arm_name}_s0.csv" in all_files
            if not has_seeded_0:
                arms.add(arm_name)
                seeds.add(None)  # Sentinel for unseeded files
    
    return sorted(arms), sorted(seeds)


def load_csv_data(ckpt_dir, arm, seed):
    """Load CSV data for a specific arm and seed.
    
    seed=None means unseeded file (<arm>.csv).
    seed=0 or other int means <arm>_s{seed}.csv.
    """
    if seed is None:
        # Unseeded file
        path = os.path.join(ckpt_dir, f"{arm}.csv")
        if os.path.exists(path):
            return load_csv(path)
    else:
        # Seeded file
        path = os.path.join(ckpt_dir, f"{arm}_s{seed}.csv")
        if os.path.exists(path):
            return load_csv(path)
    return None


def load_csv(path):
    """Load a CSV file and return list of dicts with float values."""
    rows = []
    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            parsed = {}
            for k, v in row.items():
                try:
                    parsed[k] = float(v)
                except ValueError:
                    parsed[k] = v
            rows.append(parsed)
    return rows


def get_final_values(rows):
    """Get final values from a list of training rows."""
    if not rows:
        return {}
    final = rows[-1]
    return final


def mean_std_min_max(values):
    """Compute mean, std (ddof=1), min, max for a list of values.
    
    Returns None if values is empty, otherwise (mean, std, min, max).
    """
    n = len(values)
    if n == 0:
        return None
    if n == 1:
        return values[0], 0.0, values[0], values[0]
    
    mean_val = sum(values) / n
    variance = sum((x - mean_val) ** 2 for x in values) / (n - 1)
    std_val = sqrt(variance)
    min_val = min(values)
    max_val = max(values)
    return mean_val, std_val, min_val, max_val


def parse_agent_summary(path):
    """Parse agent summary log file and extract metrics."""
    metrics = {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        return metrics
    
    if not lines:
        return metrics
    
    # Parse first line (SUMMARY)
    summary_line = lines[0].strip()
    summary_match = re.search(r'strict_pass=(\d+)/(\d+)', summary_line)
    if summary_match:
        metrics['strict_pass'] = int(summary_match.group(1))
        metrics['strict_pass_total'] = int(summary_match.group(2))
    
    raw_ans_match = re.search(r'raw_ans=(\d+)/(\d+)', summary_line)
    if raw_ans_match:
        metrics['raw_ans'] = int(raw_ans_match.group(1))
        metrics['raw_ans_total'] = int(raw_ans_match.group(2))
    
    parse_valid_match = re.search(r'parse_valid=(\d+)/(\d+)', summary_line)
    if parse_valid_match:
        metrics['parse_valid'] = int(parse_valid_match.group(1))
        metrics['parse_valid_total'] = int(parse_valid_match.group(2))
    
    tool_ok_match = re.search(r'tool_ok=(\d+)/(\d+)', summary_line)
    if tool_ok_match:
        metrics['tool_ok'] = int(tool_ok_match.group(1))
        metrics['tool_ok_total'] = int(tool_ok_match.group(2))
    
    arg_ok_match = re.search(r'arg_ok=(\d+)/(\d+)', summary_line)
    if arg_ok_match:
        metrics['arg_ok'] = int(arg_ok_match.group(1))
        metrics['arg_ok_total'] = int(arg_ok_match.group(2))
    
    emeans_mem_routing_match = re.search(r'emeans_mem_routing=(\d+)/(\d+)', summary_line)
    if emeans_mem_routing_match:
        metrics['emeans_mem_routing'] = int(emeans_mem_routing_match.group(1))
        metrics['emeans_mem_routing_total'] = int(emeans_mem_routing_match.group(2))
    
    mem_emeans_mse_match = re.search(r'mem_emeans_mse=([\d.]+)', summary_line)
    if mem_emeans_mse_match:
        metrics['mem_emeans_mse'] = float(mem_emeans_mse_match.group(1))
    
    mem_rand_mse_match = re.search(r'mem_rand_mse=([\d.]+)', summary_line)
    if mem_rand_mse_match:
        metrics['mem_rand_mse'] = float(mem_rand_mse_match.group(1))
    
    elapsed_match = re.search(r'elapsed_ms=(\d+)', summary_line)
    if elapsed_match:
        metrics['elapsed_ms'] = int(elapsed_match.group(1))
    
    # Parse second line (BY_DOMAIN_STRICT)
    if len(lines) > 1:
        domain_strict = lines[1].strip()
        for domain in ['calc', 'kv', 'read_file', 'multi_tool']:
            match = re.search(rf'{domain}=(\d+)/(\d+)', domain_strict)
            if match:
                metrics[f'{domain}_strict'] = int(match.group(1))
                metrics[f'{domain}_strict_total'] = int(match.group(2))
    
    # Parse third line (BY_DOMAIN_RAW)
    if len(lines) > 2:
        domain_raw = lines[2].strip()
        for domain in ['calc', 'kv', 'read_file', 'multi_tool']:
            # Allow optional spaces before (tool=...)
            match = re.search(rf'{domain}=(\d+)/(\d+)\s*\(tool=(\d+)\)', domain_raw)
            if match:
                metrics[f'{domain}_raw'] = int(match.group(1))
                metrics[f'{domain}_raw_total'] = int(match.group(2))
                metrics[f'{domain}_tool'] = int(match.group(3))
    
    return metrics


def discover_mem_modes(agent_dir, arms, seeds):
    """Discover available memory modes from agent log filenames."""
    mem_modes = set()
    pattern = re.compile(r'^(.+)_s\d+_(.+)\.txt$')
    
    if not os.path.isdir(agent_dir):
        return sorted(mem_modes)
    
    for fname in os.listdir(agent_dir):
        if not fname.endswith('.txt'):
            continue
        m = pattern.match(fname)
        if m:
            mem_modes.add(m.group(2))
    
    return sorted(mem_modes)


def get_agent_metrics_for_arm_seed_mem(agent_dir, arm, seed, mem_mode):
    """Get agent metrics for a specific arm, seed, and memory mode."""
    path = os.path.join(agent_dir, f"{arm}_s{seed}_{mem_mode}.txt")
    return parse_agent_summary(path)


def compute_paired_comparisons(arms, seeds, ckpt_dir, agent_dir):
    """Compute paired seed-by-seed comparisons for all arm pairs."""
    comparisons = {}
    
    # Get all arm-seed combinations that have data
    arm_seed_data = {}
    for arm in arms:
        for seed in seeds:
            rows = load_csv_data(ckpt_dir, arm, seed)
            if rows:
                final = get_final_values(rows)
                # Derive additional metrics on final row
                if 'val_loss' in final:
                    final['ppl'] = exp(final['val_loss'])
                if 'elapsed_ms' in final:
                    final['elapsed_s'] = final['elapsed_ms'] / 1000.0
                if 'step' in final:
                    final['steps'] = final['step']
                arm_seed_data[(arm, seed)] = final
    
    # Also get agent data
    mem_modes = discover_mem_modes(agent_dir, arms, seeds)
    arm_seed_mem_data = {}
    for arm in arms:
        for seed in seeds:
            for mem_mode in mem_modes:
                metrics = get_agent_metrics_for_arm_seed_mem(agent_dir, arm, seed, mem_mode)
                if metrics:
                    arm_seed_mem_data[(arm, seed, mem_mode)] = metrics
    
    # For training metrics (from checkpoints)
    training_metrics = ['val_loss', 'ppl', 'val_prose', 'val_calc', 'val_kv', 'val_read', 'val_multi', 
                        'train_loss', 'tokens_seen', 'mflops', 'elapsed_s', 'steps']
    
    # All loss metrics are lower-is-better
    lower_is_better_metrics = {'val_loss', 'train_loss', 'ppl', 'val_prose', 'val_calc', 'val_kv', 'val_read', 'val_multi'}
    
    # For each pair of arms
    for (arm_a, arm_b) in combinations(arms, 2):
        key = f"{arm_a}_vs_{arm_b}"
        comparisons[key] = {}
        
        # Find common seeds
        common_seeds = []
        for seed in seeds:
            if (arm_a, seed) in arm_seed_data and (arm_b, seed) in arm_seed_data:
                common_seeds.append(seed)
        
        if not common_seeds:
            continue
        
        for metric in training_metrics:
            values_a = []
            values_b = []
            for seed in common_seeds:
                final_a = arm_seed_data[(arm_a, seed)]
                final_b = arm_seed_data[(arm_b, seed)]
                if metric in final_a and metric in final_b:
                    values_a.append(final_a[metric])
                    values_b.append(final_b[metric])
            
            if len(values_a) < 2:
                continue
            
            # Compute paired differences
            diffs = [a - b for a, b in zip(values_a, values_b)]
            mean_diff = sum(diffs) / len(diffs)
            n = len(diffs)
            if n > 1:
                std_diff = sqrt(sum((d - mean_diff) ** 2 for d in diffs) / (n - 1))
            else:
                std_diff = 0.0
            
            # Paired t-statistic
            # When std_diff == 0: inf if mean_diff != 0, else 0.0
            if std_diff == 0:
                if mean_diff > 0:
                    t_stat = float('inf')
                elif mean_diff < 0:
                    t_stat = float('-inf')
                else:
                    t_stat = 0.0
            elif n > 1:
                t_stat = mean_diff / (std_diff / sqrt(n))
            else:
                t_stat = 0.0
            
            # Win count: all loss metrics are lower-is-better
            if metric in lower_is_better_metrics:
                wins = sum(1 for a, b in zip(values_a, values_b) if a < b)
            else:
                wins = sum(1 for a, b in zip(values_a, values_b) if a > b)
            
            comparisons[key][metric] = {
                'mean_diff': mean_diff,
                'std_diff': std_diff,
                't_stat': t_stat,
                'wins': wins,
                'n': n
            }
    
    # For memory mode comparisons within arms
    for arm in arms:
        for (mem_a, mem_b) in combinations(mem_modes, 2):
            key = f"{arm}_{mem_a}_vs_{mem_b}"
            comparisons[key] = {}
            
            common_seeds = []
            for seed in seeds:
                if (arm, seed, mem_a) in arm_seed_mem_data and (arm, seed, mem_b) in arm_seed_mem_data:
                    common_seeds.append(seed)
            
            if not common_seeds:
                continue
            
            # Compare strict_pass
            values_a = []
            values_b = []
            for seed in common_seeds:
                metrics_a = arm_seed_mem_data[(arm, seed, mem_a)]
                metrics_b = arm_seed_mem_data[(arm, seed, mem_b)]
                if 'strict_pass' in metrics_a and 'strict_pass' in metrics_b:
                    values_a.append(metrics_a['strict_pass'])
                    values_b.append(metrics_b['strict_pass'])
            
            if len(values_a) >= 2:
                diffs = [a - b for a, b in zip(values_a, values_b)]
                mean_diff = sum(diffs) / len(diffs)
                n = len(diffs)
                if n > 1:
                    std_diff = sqrt(sum((d - mean_diff) ** 2 for d in diffs) / (n - 1))
                else:
                    std_diff = 0.0
                
                # Paired t-statistic
                if std_diff == 0:
                    if mean_diff > 0:
                        t_stat = float('inf')
                    elif mean_diff < 0:
                        t_stat = float('-inf')
                    else:
                        t_stat = 0.0
                elif n > 1:
                    t_stat = mean_diff / (std_diff / sqrt(n))
                else:
                    t_stat = 0.0
                
                wins = sum(1 for a, b in zip(values_a, values_b) if a > b)  # Higher strict_pass is better
                
                comparisons[key]['strict_pass'] = {
                    'mean_diff': mean_diff,
                    'std_diff': std_diff,
                    't_stat': t_stat,
                    'wins': wins,
                    'n': n
                }
    
    return comparisons


def format_mean_std_min_max(mean, std, min_val, max_val):
    """Format a metric value with mean ± std [min, max]."""
    if std == 0:
        return f"{mean:.4f}"
    return f"{mean:.4f} ± {std:.4f} [{min_val:.4f}, {max_val:.4f}]"


def format_t_stat(t_stat):
    """Format t-statistic, handling inf/-inf gracefully for Markdown."""
    if isinstance(t_stat, float) and isinf(t_stat):
        if t_stat > 0:
            return '+inf'
        else:
            return '-inf'
    return f"{t_stat:.4f}"


def format_pct(value, total=50):
    """Format a count as percentage."""
    if total == 0:
        return f"{value}/0 (N/A)"
    return f"{value}/{total} ({value/total*100:.1f}%)"


def build_summary(arms, seeds, ckpt_dir, agent_dir):
    """Build the complete study summary."""
    summary = {
        'arms': arms,
        'seeds': seeds,
        'metrics': {},
        'agent_metrics': {},
        'comparisons': {}
    }
    
    # Collect training metrics across seeds for each arm
    training_metrics = ['val_loss', 'ppl', 'val_prose', 'val_calc', 'val_kv', 'val_read', 'val_multi',
                        'train_loss', 'tokens_seen', 'mflops', 'elapsed_s', 'steps']
    
    for arm in arms:
        summary['metrics'][arm] = {}
        
        # Collect values for each metric across seeds
        metric_values = defaultdict(list)
        
        for seed in seeds:
            rows = load_csv_data(ckpt_dir, arm, seed)
            if not rows:
                continue
            
            final = get_final_values(rows)
            
            # Handle ppl (exp of val_loss)
            if 'val_loss' in final:
                metric_values['val_loss'].append(final['val_loss'])
                metric_values['ppl'].append(exp(final['val_loss']))
            
            for metric in ['val_prose', 'val_calc', 'val_kv', 'val_read', 'val_multi', 'train_loss']:
                if metric in final:
                    metric_values[metric].append(final[metric])
            
            if 'tokens_seen' in final:
                metric_values['tokens_seen'].append(final['tokens_seen'])
            
            if 'mflops' in final:
                metric_values['mflops'].append(final['mflops'])
            
            if 'elapsed_ms' in final:
                metric_values['elapsed_s'].append(final['elapsed_ms'] / 1000.0)
            
            if 'step' in final:
                metric_values['steps'].append(final['step'])
        
        for metric in training_metrics:
            values = metric_values.get(metric, [])
            if values:
                result = mean_std_min_max(values)
                if result is None:
                    continue
                mean_val, std_val, min_val, max_val = result
                summary['metrics'][arm][metric] = {
                    'n': len(values),
                    'mean': mean_val,
                    'std': std_val,
                    'min': min_val,
                    'max': max_val
                }
    
    # Collect agent metrics
    mem_modes = discover_mem_modes(agent_dir, arms, seeds)
    
    for arm in arms:
        summary['agent_metrics'][arm] = {}
        
        for mem_mode in mem_modes:
            agent_metric_values = defaultdict(list)
            
            for seed in seeds:
                metrics = get_agent_metrics_for_arm_seed_mem(agent_dir, arm, seed, mem_mode)
                if not metrics:
                    continue
                
                for key, value in metrics.items():
                    if isinstance(value, (int, float)):
                        agent_metric_values[key].append(value)
            
            if agent_metric_values:
                summary['agent_metrics'][arm][mem_mode] = {}
                
                # Process strict_pass and other counts
                for key in ['strict_pass', 'raw_ans', 'parse_valid', 'tool_ok', 'arg_ok',
                           'calc_strict', 'kv_strict', 'read_file_strict', 'multi_tool_strict',
                           'calc_raw', 'kv_raw', 'read_file_raw', 'multi_tool_raw',
                           'emeans_mem_routing', 'mem_emeans_mse', 'mem_rand_mse', 'elapsed_ms']:
                    values = agent_metric_values.get(key, [])
                    if values:
                        result = mean_std_min_max(values)
                        if result is None:
                            continue
                        mean_val, std_val, min_val, max_val = result
                        summary['agent_metrics'][arm][mem_mode][key] = {
                            'n': len(values),
                            'mean': mean_val,
                            'std': std_val,
                            'min': min_val,
                            'max': max_val
                        }
    
    # Compute paired comparisons
    summary['comparisons'] = compute_paired_comparisons(arms, seeds, ckpt_dir, agent_dir)
    
    return summary


def write_json(summary, out_path):
    """Write summary to JSON file."""
    os.makedirs(os.path.dirname(out_path) if os.path.dirname(out_path) else '.', exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2, sort_keys=True, cls=SafeJSONEncoder)
    print(f"Wrote JSON: {out_path}")


def write_markdown(summary, out_path):
    """Write summary to Markdown file with tables."""
    os.makedirs(os.path.dirname(out_path) if os.path.dirname(out_path) else '.', exist_ok=True)
    
    lines = []
    lines.append("# Study Summary")
    lines.append("")
    lines.append(f"**Arms:** {', '.join(summary['arms'])}")
    lines.append(f"**Seeds:** {', '.join(map(str, summary['seeds']))}")
    lines.append("")
    
    # Training metrics table
    lines.append("## Training Metrics (Final Values)")
    lines.append("")
    
    training_metrics = ['val_loss', 'ppl', 'val_prose', 'val_calc', 'val_kv', 'val_read', 'val_multi',
                        'train_loss', 'tokens_seen', 'mflops', 'elapsed_s', 'steps']
    
    # Filter to only metrics that exist
    available_metrics = []
    for metric in training_metrics:
        for arm in summary['arms']:
            if metric in summary['metrics'].get(arm, {}):
                available_metrics.append(metric)
                break
    
    if available_metrics:
        header = "| Arm | " + " | ".join(available_metrics) + " |"
        lines.append(header)
        lines.append("| " + " | ".join("------" for _ in available_metrics) + " |------|")
        
        for arm in summary['arms']:
            row = [arm]
            for metric in available_metrics:
                if metric in summary['metrics'].get(arm, {}):
                    m = summary['metrics'][arm][metric]
                    if m['std'] == 0:
                        row.append(f"{m['mean']:.4f}")
                    else:
                        row.append(f"{m['mean']:.4f} ± {m['std']:.4f}")
                else:
                    row.append("-")
            lines.append("| " + " | ".join(row) + " |")
        lines.append("")
    
    # Agent metrics tables (per mem_mode)
    mem_modes = set()
    for arm in summary['arms']:
        if 'agent_metrics' in summary and arm in summary['agent_metrics']:
            for mem_mode in summary['agent_metrics'][arm]:
                mem_modes.add(mem_mode)
    
    if mem_modes:
        lines.append("## Agent Metrics")
        lines.append("")
        
        agent_metrics_order = ['strict_pass', 'raw_ans', 'parse_valid', 'tool_ok', 'arg_ok',
                               'calc_strict', 'kv_strict', 'read_file_strict', 'multi_tool_strict']
        
        for mem_mode in sorted(mem_modes):
            lines.append(f"### Memory Mode: {mem_mode}")
            lines.append("")
            
            # Filter to metrics that exist
            available_agent_metrics = []
            for metric in agent_metrics_order:
                for arm in summary['arms']:
                    if (arm in summary['agent_metrics'] and 
                        mem_mode in summary['agent_metrics'][arm] and 
                        metric in summary['agent_metrics'][arm][mem_mode]):
                        available_agent_metrics.append(metric)
                        break
            
            if available_agent_metrics:
                header = "| Arm | " + " | ".join(available_agent_metrics) + " |"
                lines.append(header)
                lines.append("| " + " | ".join("------" for _ in available_agent_metrics) + " |------|")
                
                for arm in summary['arms']:
                    row = [arm]
                    for metric in available_agent_metrics:
                        if (arm in summary['agent_metrics'] and 
                            mem_mode in summary['agent_metrics'][arm] and 
                            metric in summary['agent_metrics'][arm][mem_mode]):
                            m = summary['agent_metrics'][arm][mem_mode][metric]
                            if metric.endswith('_strict'):
                                # Format as count/total using parsed total if available
                                total_key = f"{metric}_total"
                                total = m.get('total', 50)
                                if total_key in summary['agent_metrics'][arm][mem_mode]:
                                    total = summary['agent_metrics'][arm][mem_mode][total_key]['mean']
                                row.append(f"{m['mean']:.1f}/{total:.0f}")
                            else:
                                if m['std'] == 0:
                                    row.append(f"{m['mean']:.1f}")
                                else:
                                    row.append(f"{m['mean']:.1f} ± {m['std']:.1f}")
                        else:
                            row.append("-")
                    lines.append("| " + " | ".join(row) + " |")
                lines.append("")
    
    # Paired comparisons
    if summary['comparisons']:
        lines.append("## Paired Comparisons")
        lines.append("")
        
        for comp_key, comp_data in sorted(summary['comparisons'].items()):
            lines.append(f"### {comp_key}")
            lines.append("")
            lines.append("| Metric | Mean Diff | Std Diff | t-stat | Wins | n |")
            lines.append("| ------ | ---------- | -------- | ------ | ---- | --- |")
            
            for metric, stats in sorted(comp_data.items()):
                lines.append(f"| {metric} | {stats['mean_diff']:.4f} | {stats['std_diff']:.4f} | {format_t_stat(stats['t_stat'])} | {stats['wins']} | {stats['n']} |")
            lines.append("")
    
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print(f"Wrote Markdown: {out_path}")


def main():
    args = parse_args()
    
    # Determine arms and seeds
    if args.arms:
        arms = args.arms.split(',')
    else:
        arms, _ = discover_arms_and_seeds(args.ckpt_dir)
    
    if args.seeds:
        seeds = [int(s) for s in args.seeds.split(',')]
    else:
        _, seeds = discover_arms_and_seeds(args.ckpt_dir)
    
    if not arms:
        print("No arms found! Check --ckpt-dir or --arms")
        sys.exit(1)
    
    if not seeds:
        print("No seeds found! Check --ckpt-dir or --seeds")
        sys.exit(1)
    
    print(f"Processing {len(arms)} arms × {len(seeds)} seeds...")
    
    # Build summary
    summary = build_summary(arms, seeds, args.ckpt_dir, args.agent_dir)
    
    # Write outputs
    write_json(summary, args.out_json)
    write_markdown(summary, args.out_md)
    
    print("Done!")


if __name__ == "__main__":
    main()
