#!/usr/bin/env python3
"""Generate clean, self-contained SVG plots (no matplotlib needed) for lkjlm.

Aggregates multi-seed experiments: mean ± std curves as translucent bands.
"""
import csv
import os
import re
import sys
from collections import defaultdict
from math import isfinite, isinf, isnan, sqrt
import xml.sax.saxutils

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Colorblind-friendly color palette
COLORS = [
    "#0f766e",  # teal
    "#dc2626",  # red
    "#2563eb",  # blue
    "#7c3aed",  # purple
    "#ea580c",  # orange
    "#16a34a",  # green
    "#d97706",  # amber
    "#9333ea",  # violet
]


def load_csv(path):
    """Load a CSV file and return list of dicts with float values."""
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                parsed = {}
                for k, v in r.items():
                    try:
                        parsed[k] = float(v)
                    except ValueError:
                        parsed[k] = v
                # Derive elapsed_s from elapsed_ms
                if 'elapsed_ms' in parsed:
                    parsed['elapsed_s'] = parsed['elapsed_ms'] / 1000.0
                rows.append(parsed)
    except FileNotFoundError:
        pass
    return rows


def discover_arms_and_seeds(ckpt_dir):
    """Discover arms and their seeds from CSV filenames.
    
    Handles both multi-seed pattern <arm>_s<seed>.csv and single-seed <arm>.csv.
    Uses sentinel None for unseeded files to avoid duplicate seed 0.
    """
    arms = defaultdict(list)
    
    pattern_multi = re.compile(r'^(.+)_s(\d+)\.csv$')
    pattern_single = re.compile(r'^(.+)\.csv$')
    
    if not os.path.isdir(ckpt_dir):
        return arms
    
    # First pass: collect all filenames
    all_files = [f for f in os.listdir(ckpt_dir) if f.endswith('.csv')]
    seeded_files = set()
    
    for fname in all_files:
        m = pattern_multi.match(fname)
        if m:
            arm = m.group(1)
            seed = int(m.group(2))
            arms[arm].append(seed)
            seeded_files.add(fname)
    
    # Second pass: handle single-seed files (files that don't match multi-seed pattern)
    for fname in all_files:
        if fname in seeded_files:
            continue
        m = pattern_single.match(fname)
        if m:
            arm_name = m.group(1)
            # Check if there's a corresponding _s0.csv
            has_seeded = f"{arm_name}_s0.csv" in all_files
            if not has_seeded:
                # Use sentinel None for unseeded files
                arms[arm_name].append(None)
    
    return arms


def aggregate_arm_data(ckpt_dir, arm, seeds):
    """Aggregate data across seeds for an arm.
    
    Returns dict mapping step -> list of values for each metric.
    seed=None means unseeded file (<arm>.csv).
    seed=0 or other int means <arm>_s{seed}.csv.
    """
    # Collect all rows from all seeds
    all_rows_by_seed = {}
    for seed in seeds:
        if seed is None:
            # Unseeded file
            path = os.path.join(ckpt_dir, f"{arm}.csv")
        else:
            # Seeded file
            path = os.path.join(ckpt_dir, f"{arm}_s{seed}.csv")
        rows = load_csv(path)
        if rows:
            all_rows_by_seed[seed] = rows
    
    if not all_rows_by_seed:
        return None
    
    # Find all unique steps across all seeds
    all_steps = set()
    for seed, rows in all_rows_by_seed.items():
        for row in rows:
            if 'step' in row:
                all_steps.add(int(row['step']))
    
    all_steps = sorted(all_steps)
    
    if not all_steps:
        return None
    
    # For each step, collect values from all seeds
    aggregated = defaultdict(lambda: defaultdict(list))
    
    for step in all_steps:
        for seed, rows in all_rows_by_seed.items():
            # Find the row closest to this step (or exact match)
            closest_row = None
            closest_diff = float('inf')
            for row in rows:
                if 'step' in row:
                    diff = abs(row['step'] - step)
                    if diff < closest_diff:
                        closest_diff = diff
                        closest_row = row
            
            if closest_row:
                for key, value in closest_row.items():
                    if isinstance(value, (int, float)):
                        aggregated[step][key].append(value)
    
    # Compute mean and std for each step and metric
    result = {}
    for step in all_steps:
        result[step] = {}
        for key, values in aggregated[step].items():
            n = len(values)
            if n == 0:
                continue
            mean_val = sum(values) / n
            if n > 1:
                variance = sum((v - mean_val) ** 2 for v in values) / (n - 1)
                std_val = sqrt(variance)
            else:
                std_val = 0.0
            result[step][key] = {'mean': mean_val, 'std': std_val, 'n': n}
    
    return result


def svg_line_chart_with_bands(series_list, title, xlabel, ylabel, out_path, 
                               x_key="step", y_key="val_loss", has_mflops=False):
    """Generate SVG line chart with mean ± std bands.
    
    series_list: list of (label, color, aggregated_data, n_seeds)
    aggregated_data: dict mapping step -> {metric: {mean, std, n}}
    """
    w, h = 760, 420
    ml, mr, mt, mb = 72, 30, 50, 62
    pw, ph = w - ml - mr, h - mt - mb

    # Collect all x and y values
    all_x = []
    all_y = []
    for label, color, agg_data, n_seeds in series_list:
        for step in agg_data:
            if x_key in agg_data[step] and y_key in agg_data[step]:
                x_val = agg_data[step][x_key]['mean']
                y_val = agg_data[step][y_key]['mean']
                # Guard against NaN/Inf values
                if isfinite(x_val) and isfinite(y_val):
                    all_x.append(x_val)
                    all_y.append(y_val)
    
    if not all_x or not all_y:
        print(f"Warning: No valid data for {out_path}")
        return
    
    xmin, xmax = min(all_x), max(all_x)
    ymin, ymax = min(all_y), max(all_y)
    
    # Add padding
    x_range = xmax - xmin
    y_range = ymax - ymin
    if x_range == 0:
        x_range = 1.0
    if y_range == 0:
        y_range = 1.0
    
    xmin -= x_range * 0.02
    xmax += x_range * 0.02
    ymin -= y_range * 0.05
    ymax += y_range * 0.05
    
    def sx(x):
        return ml + (x - xmin) / (xmax - xmin) * pw

    def sy(y):
        return mt + ph - (y - ymin) / (ymax - ymin) * ph

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{w/2:.1f}" y="28" text-anchor="middle" font-family="sans-serif" font-size="16" font-weight="bold" fill="#111">{xml.sax.saxutils.escape(title)}</text>',
        f'<text x="{w/2:.1f}" y="44" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#666">Mean ± std across seeds</text>',
    ]
    
    # Grid lines
    for i in range(6):
        yv = ymin + (ymax - ymin) * i / 5.0
        yp = sy(yv)
        lines.append(f'<line x1="{ml}" y1="{yp:.1f}" x2="{ml+pw}" y2="{yp:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        lines.append(f'<text x="{ml-10}" y="{yp+4:.1f}" text-anchor="end" font-family="monospace" font-size="11" fill="#444">{yv:.2f}</text>')
    
    for i in range(6):
        xv = xmin + (xmax - xmin) * i / 5.0
        xp = sx(xv)
        lines.append(f'<line x1="{xp:.1f}" y1="{mt}" x2="{xp:.1f}" y2="{mt+ph}" stroke="#f3f4f6" stroke-width="1"/>')
        # Guard against NaN/Inf in coordinates
        if not isfinite(xv):
            xv_label = "N/A"
        elif has_mflops:
            # mflops column is ALREADY in MFLOPs (millions of FLOPs)
            # Format: if xmax >= 10000, use G (xv/1000), else use M (xv)
            if xmax >= 10000:
                xv_label = f"{xv/1000:.0f}G"
            else:
                xv_label = f"{xv:.0f}M"
        else:
            xv_label = str(int(round(xv)))
        lines.append(f'<text x="{xp:.1f}" y="{mt+ph+18}" text-anchor="middle" font-family="monospace" font-size="11" fill="#444">{xml.sax.saxutils.escape(xv_label)}</text>')

    # Axes
    lines.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#333" stroke-width="1.5"/>')
    lines.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" stroke="#333" stroke-width="1.5"/>')
    lines.append(f'<text x="{ml+pw/2:.1f}" y="{h-16}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#222">{xml.sax.saxutils.escape(xlabel)}</text>')
    lines.append(f'<text x="18" y="{mt+ph/2:.1f}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#222" transform="rotate(-90 18 {mt+ph/2:.1f})">{xml.sax.saxutils.escape(ylabel)}</text>')

    # Draw bands first (behind lines)
    for idx, (label, color, agg_data, n_seeds) in enumerate(series_list):
        # Collect points for the band
        steps = sorted(agg_data.keys())
        
        # Build upper and lower band points
        upper_points = []
        lower_points = []
        mean_points = []
        
        for step in steps:
            if x_key not in agg_data[step] or y_key not in agg_data[step]:
                continue
            x = agg_data[step][x_key]['mean']
            y_mean = agg_data[step][y_key]['mean']
            y_std = agg_data[step][y_key]['std']
            
            # Guard against NaN/Inf values
            if not isfinite(x) or not isfinite(y_mean) or not isfinite(y_std):
                continue
            
            upper_points.append((x, y_mean + y_std))
            lower_points.append((x, y_mean - y_std))
            mean_points.append((x, y_mean))
        
        if len(upper_points) < 2:
            continue
        
        # Draw band (upper -> lower -> lower reversed -> upper reversed)
        band_path = []
        for x, y in upper_points:
            band_path.append(f"{sx(x):.1f},{sy(y):.1f}")
        for x, y in reversed(lower_points):
            band_path.append(f"{sx(x):.1f},{sy(y):.1f}")
        band_path_str = " ".join(band_path)
        lines.append(f'<polygon points="{band_path_str}" fill="{color}" fill-opacity="0.16" stroke="none"/>')
        
        # Draw mean line
        mean_path = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in mean_points)
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{mean_path}"/>')
    
    # Draw lines on top of bands
    for idx, (label, color, agg_data, n_seeds) in enumerate(series_list):
        steps = sorted(agg_data.keys())
        mean_points = []
        for step in steps:
            if x_key not in agg_data[step] or y_key not in agg_data[step]:
                continue
            x = agg_data[step][x_key]['mean']
            y_mean = agg_data[step][y_key]['mean']
            # Guard against NaN/Inf values
            if not isfinite(x) or not isfinite(y_mean):
                continue
            mean_points.append((x, y_mean))
        
        if len(mean_points) < 2:
            continue
        
        mean_path = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in mean_points)
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{mean_path}"/>')
    
    # Legend
    legend_x = ml + pw - 240
    legend_y_start = mt + 18
    
    for idx, (label, color, agg_data, n_seeds) in enumerate(series_list):
        ly = legend_y_start + idx * 20
        
        # Get final value
        steps = sorted(agg_data.keys())
        final_step = steps[-1] if steps else None
        final_mean = None
        final_std = None
        if final_step and y_key in agg_data[final_step]:
            final_mean = agg_data[final_step][y_key]['mean']
            final_std = agg_data[final_step][y_key]['std']
        
        # Draw legend entry
        lines.append(f'<rect x="{legend_x}" y="{ly-10}" width="14" height="4" fill="{color}"/>')
        if final_mean is not None:
            # Guard against NaN/Inf in final values
            if not isfinite(final_mean):
                final_mean = 0.0
            if not isfinite(final_std):
                final_std = 0.0
            if final_std > 0:
                final_str = f"{final_mean:.3f} ± {final_std:.3f}"
            else:
                final_str = f"{final_mean:.3f}"
            lines.append(f'<text x="{legend_x+20}" y="{ly-4}" font-family="sans-serif" font-size="11" fill="#111">{xml.sax.saxutils.escape(label)} (n={n_seeds}, {final_str})</text>')
        else:
            lines.append(f'<text x="{legend_x+20}" y="{ly-4}" font-family="sans-serif" font-size="11" fill="#111">{xml.sax.saxutils.escape(label)} (n={n_seeds})</text>')

    lines.append("</svg>")
    
    os.makedirs(os.path.dirname(out_path) if os.path.dirname(out_path) else '.', exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote plot: {out_path}")


def main():
    ckpt_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO_ROOT, "checkpoints")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO_ROOT, "artifacts", "plots")
    
    # Discover arms and seeds
    arms_data = discover_arms_and_seeds(ckpt_dir)
    
    if not arms_data:
        print(f"No CSV files found in {ckpt_dir}")
        sys.exit(1)
    
    print(f"Found {len(arms_data)} arms: {list(arms_data.keys())}")
    
    # Aggregate data for each arm
    arm_aggregated = {}
    arm_seeds = {}
    
    for arm, seeds in arms_data.items():
        agg = aggregate_arm_data(ckpt_dir, arm, seeds)
        if agg:
            arm_aggregated[arm] = agg
            # Count only non-None seeds
            arm_seeds[arm] = len([s for s in seeds if s is not None])
    
    if not arm_aggregated:
        print("No valid data to plot")
        sys.exit(1)
    
    # Determine which arms to plot for each chart
    all_arms = sorted(arm_aggregated.keys())
    
    # Primary arms for val_loss_curve - include any *muon* or *adamw* arms
    primary_arms = [a for a in all_arms if 'muon' in a or 'adamw' in a]
    if not primary_arms:
        primary_arms = all_arms
    
    # Build series for val_loss_curve.svg
    series_val_loss = []
    for arm in primary_arms:
        if arm in arm_aggregated:
            color = COLORS[len(series_val_loss) % len(COLORS)]
            series_val_loss.append((arm, color, arm_aggregated[arm], arm_seeds[arm]))
    
    # Build series for val_multi_curve.svg
    series_val_multi = []
    for arm in primary_arms:
        if arm in arm_aggregated:
            color = COLORS[len(series_val_multi) % len(COLORS)]
            series_val_multi.append((arm, color, arm_aggregated[arm], arm_seeds[arm]))
    
    # Check if mflops column exists
    has_mflops = False
    for arm, agg in arm_aggregated.items():
        for step, data in agg.items():
            if 'mflops' in data:
                has_mflops = True
                break
        if has_mflops:
            break
    
    # Generate val_loss_curve.svg (vs step)
    if series_val_loss:
        svg_line_chart_with_bands(
            series_val_loss,
            "Held-out Balanced Validation Loss",
            "Training Step",
            "Validation Cross-Entropy (nats/token)",
            os.path.join(out_dir, "val_loss_curve.svg"),
            x_key="step",
            y_key="val_loss",
            has_mflops=False
        )
    
    # Generate val_loss_mflops.svg (vs mflops) if available
    if has_mflops:
        series_mflops = []
        for arm in primary_arms:
            if arm in arm_aggregated:
                color = COLORS[len(series_mflops) % len(COLORS)]
                series_mflops.append((arm, color, arm_aggregated[arm], arm_seeds[arm]))
        
        if series_mflops:
            svg_line_chart_with_bands(
                series_mflops,
                "Held-out Validation Loss vs Compute (FLOPs-matched)",
                "MFLOPs",
                "Validation Cross-Entropy (nats/token)",
                os.path.join(out_dir, "val_loss_mflops.svg"),
                x_key="mflops",
                y_key="val_loss",
                has_mflops=True
            )
    
    # Check if elapsed_s column exists
    has_elapsed_s = False
    for arm, agg in arm_aggregated.items():
        for step, data in agg.items():
            if 'elapsed_s' in data:
                has_elapsed_s = True
                break
        if has_elapsed_s:
            break
    
    # Generate val_loss_walltime.svg (vs elapsed_s) if available
    if has_elapsed_s:
        series_walltime = []
        for arm in primary_arms:
            if arm in arm_aggregated:
                color = COLORS[len(series_walltime) % len(COLORS)]
                series_walltime.append((arm, color, arm_aggregated[arm], arm_seeds[arm]))
        
        if series_walltime:
            svg_line_chart_with_bands(
                series_walltime,
                "Held-out Validation Loss vs Wall-Clock Time (CPU-s)",
                "Elapsed Wall Time (s)",
                "Validation Cross-Entropy (nats/token)",
                os.path.join(out_dir, "val_loss_walltime.svg"),
                x_key="elapsed_s",
                y_key="val_loss",
                has_mflops=False
            )
    
    # Generate val_multi_curve.svg (vs step)
    if series_val_multi:
        svg_line_chart_with_bands(
            series_val_multi,
            "Held-out Multi-Tool Validation Loss",
            "Training Step",
            "Multi-Tool Val Loss (nats/token)",
            os.path.join(out_dir, "val_multi_curve.svg"),
            x_key="step",
            y_key="val_multi",
            has_mflops=False
        )
    
    print("Done!")


if __name__ == "__main__":
    main()
