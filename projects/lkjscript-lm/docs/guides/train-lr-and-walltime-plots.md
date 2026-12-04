# Task Guide: Optional Learning-Rate CLI Args in `src/train.lkj` & Wall-Time Curve Plotting in `scripts/plot_curves.py`

## Purpose

Round two's de-confounded study must sweep AdamW's learning rate and match AdamW to Muon on **wall-clock CPU time** (not FLOPs or step count alone), while preserving 100% backward compatibility with existing positional arguments and deterministic bit-identical training.

## Scope & Files

- `src/train.lkj`: add two optional trailing CLI arguments (positions 9 and 10, 0-indexed):
  - `[peak_lr_adam]` (default `0.012`, parsed as decimal `f64`, e.g., `0.005`, `0.020`, `0.030`)
  - `[peak_lr_muon]` (default `0.045`, parsed as decimal `f64`)
- `scripts/plot_curves.py`: add a wall-clock plot (`val_loss_walltime.svg`, x-axis = `elapsed_s` derived from `elapsed_ms / 1000.0`, y-axis = `val_loss`) alongside `val_loss_curve.svg`, `val_loss_mflops.svg`, and `val_multi_curve.svg`.
- `scripts/summarize_study.py`: fix win-direction bug in `compute_paired_comparisons` (all `val_*` domain losses are lower-is-better, not higher-is-better) and populate derived `ppl`, `elapsed_s`, `steps` in `arm_seed_data` so paired comparisons work for them too.

## Exact Requirements

1. **Pure-lkjscript decimal `f64` parser in `src/train.lkj`:**
   - Do not assume `str::parse::<f64>()` exists in pinned `lkjscript` (`449caebb3`); implement a small deterministic `parse_f64_arg(raw: &[u8]) -> f64` supporting non-negative decimal strings like `"0.012"`, `"0.005"`, `"1.5"`, `"0.045"` (digits + optional single `.`), panicking on invalid/empty input or `<= 0.0`.
   - Keep `argv.len() < 7` usage message updated to document `[mem_mode:0|1] [model_scale:small|medium|large] [peak_lr_adam] [peak_lr_muon]`.
   - When `argv.len() <= 9`, `peak_lr_adam` MUST default to `0.012f64`; when `argv.len() <= 10`, `peak_lr_muon` MUST default to `0.045f64`.
   - Log `lr_adam=...` and `lr_muon=...` (via `math::fmt_f64(..., 5usize)`) in the `[train]` header line so every training log is self-documenting.
   - Keep the CSV schema (`step,tokens_seen,mflops,elapsed_ms,train_loss,val_loss,val_prose,val_calc,val_kv,val_read,val_multi`) unchanged so `scripts/summarize_study.py` and `scripts/plot_curves.py` continue to work seamlessly.

2. **Wall-time plot in `scripts/plot_curves.py`:**
   - When loading CSV rows, if `elapsed_ms` is present (float), also populate `parsed["elapsed_s"] = parsed["elapsed_ms"] / 1000.0`.
   - When `elapsed_s` is present in aggregated data, emit `val_loss_walltime.svg` with title `"Held-out Validation Loss vs Wall-Clock Time (CPU-s)"`, x-axis `"Elapsed Wall Time (s)"`, y-axis `"Validation Cross-Entropy (nats/token)"`.
   - Keep all existing plots (`val_loss_curve.svg`, `val_loss_mflops.svg`, `val_multi_curve.svg`) intact and handle both `emeans_adamw` and `emeans_adamw_matched` (or any `*adamw*` / `*muon*` arm) cleanly in `primary_arms`.

## Verification Checklist

Run from `projects/lkjscript-lm/` (with `nice -n 19`):
1. `nice -n 19 .toolchain/lkjscript/target/lkjscript check src/train.lkj`
2. `nice -n 19 sh scripts/build.sh`
3. `python3 -c 'import ast; ast.parse(open("scripts/plot_curves.py").read())'`
4. Quick smoke check of `target/train` usage output (0 args) and a 2-step run with custom `peak_lr_adam` verifying the `[train]` header prints the requested LR.

## Boundaries & Safety

- Do not touch `.toolchain/` or anything outside `projects/lkjscript-lm/`.
- Do not commit generated files, logs, or absolute `/home/` paths.
- Keep all edits minimal, clean, and deterministic.
