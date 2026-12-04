#!/usr/bin/env python3
"""Generate clean, self-contained SVG plots (no matplotlib needed) for lkjlm."""
import csv
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_csv(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({k: float(v) for k, v in r.items()})
    return rows


def svg_line_chart(series_list, title, xlabel, ylabel, out_path, x_key="step", y_key="val_loss"):
    w, h = 760, 420
    ml, mr, mt, mb = 72, 30, 50, 62
    pw, ph = w - ml - mr, h - mt - mb

    all_x = [r[x_key] for _, _, rows in series_list for r in rows]
    all_y = [r[y_key] for _, _, rows in series_list for r in rows]
    xmin, xmax = min(all_x), max(all_x)
    ymin = min(all_y) * 0.92
    ymax = max(all_y) * 1.04
    if xmax <= xmin:
        xmax = xmin + 1.0
    if ymax <= ymin:
        ymax = ymin + 1.0

    def sx(x):
        return ml + (x - xmin) / (xmax - xmin) * pw

    def sy(y):
        return mt + ph - (y - ymin) / (ymax - ymin) * ph

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{w/2:.1f}" y="28" text-anchor="middle" font-family="sans-serif" font-size="16" font-weight="bold" fill="#111">{title}</text>',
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
        lines.append(f'<text x="{xp:.1f}" y="{mt+ph+18}" text-anchor="middle" font-family="monospace" font-size="11" fill="#444">{int(round(xv))}</text>')

    # Axes
    lines.append(f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt+ph}" stroke="#333" stroke-width="1.5"/>')
    lines.append(f'<line x1="{ml}" y1="{mt+ph}" x2="{ml+pw}" y2="{mt+ph}" stroke="#333" stroke-width="1.5"/>')
    lines.append(f'<text x="{ml+pw/2:.1f}" y="{h-16}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#222">{xlabel}</text>')
    lines.append(f'<text x="18" y="{mt+ph/2:.1f}" text-anchor="middle" font-family="sans-serif" font-size="12" fill="#222" transform="rotate(-90 18 {mt+ph/2:.1f})">{ylabel}</text>')

    # Series polylines + points
    for idx, (label, color, rows) in enumerate(series_list):
        pts = " ".join(f"{sx(r[x_key]):.1f},{sy(r[y_key]):.1f}" for r in rows)
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{pts}"/>')
        for r in rows:
            lines.append(f'<circle cx="{sx(r[x_key]):.1f}" cy="{sy(r[y_key]):.1f}" r="3.2" fill="{color}"/>')
        # Legend
        lx = ml + pw - 240
        ly = mt + 18 + idx * 20
        lines.append(f'<rect x="{lx}" y="{ly-10}" width="14" height="4" fill="{color}"/>')
        final_y = rows[-1][y_key]
        lines.append(f'<text x="{lx+20}" y="{ly-4}" font-family="sans-serif" font-size="12" fill="#111">{label} (final={final_y:.3f})</text>')

    lines.append("</svg>")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote plot: {out_path}")


def main():
    ckpt_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO_ROOT, "checkpoints")
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO_ROOT, "artifacts", "plots")
    s1 = load_csv(os.path.join(ckpt_dir, "emeans_muon.csv"))
    s2 = load_csv(os.path.join(ckpt_dir, "random_muon.csv"))
    s3 = load_csv(os.path.join(ckpt_dir, "emeans_adamw.csv"))

    series = [
        ("e-means curated + Muon", "#0f766e", s1),
        ("Random control + Muon", "#dc2626", s2),
        ("e-means curated + AdamW", "#2563eb", s3),
    ]
    svg_line_chart(
        series,
        "lkjlm (312K nGPT in lkjscript): Held-out Balanced Validation Loss",
        "Training Step (batch=4, matched init seed=42)",
        "Validation Cross-Entropy (nats/token)",
        os.path.join(out_dir, "val_loss_curve.svg"),
        x_key="step",
        y_key="val_loss",
    )
    svg_line_chart(
        series,
        "lkjlm (312K nGPT in lkjscript): Held-out Multi-Tool Validation Loss",
        "Training Step (batch=4, matched init seed=42)",
        "Multi-Tool Val Loss (nats/token)",
        os.path.join(out_dir, "val_multi_curve.svg"),
        x_key="step",
        y_key="val_multi",
    )


if __name__ == "__main__":
    main()
