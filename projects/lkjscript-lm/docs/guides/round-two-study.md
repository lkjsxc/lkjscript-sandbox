# Task Guide: Round-Two De-Confounded Multi-Seed Study

## Purpose

Eliminate the four confounds documented in [round-one-report.md](../round-one-report.md) and reinforced by the 2026-12-04 Gemini review ([survey.md](../survey.md)):

1. **Positional shift & prefix memorization:** Already addressed in code by RoPE (`src/model.lkj`) and varied filename/key lengths (`scripts/prepare_corpus.py`).
2. **Single-seed variance:** Run `>= 5` paired seeds (`42, 43, 44, 45, 46`) per arm and report means, standard deviations (`ddof=1`), min/max ranges, and paired seed-by-seed comparisons.
3. **Curation baseline confound:** Evaluate three curation arms at identical budget (`N_select = 1200`), architecture, optimizer (`Muon+AdamW`), and seeds:
   - `emeans_muon` — unsupervised Spherical `e-means` cluster-stratified curation (`train_emeans.txt`)
   - `random_muon` — uniform random control (`train_random.txt`)
   - `rule_muon` — deterministic prefix-based boilerplate-filter control (`train_rule.txt`)
4. **Optimizer compute & tuning confounds:**
   - Run an explicit **AdamW learning-rate sweep** on `train_emeans.txt` (e.g., `lr ∈ {0.004, 0.008, 0.012, 0.020, 0.030}`) before locking the AdamW arm.
   - Calibrate per-step wall-clock time of `Muon+AdamW` vs `AdamW` on this host under the exact concurrency regime (`<= 4` processes, `nice -n 19`), then set `STEPS_ADAMW` deterministically so `emeans_adamw` matches (or slightly exceeds) `emeans_muon`'s **wall-clock CPU time**, rather than matching step count or FLOPs alone.
   - Report both FLOP-matched (`val_loss_mflops.svg`) and wall-clock-matched (`val_loss_walltime.svg`) curves alongside step curves (`val_loss_curve.svg`).
5. **Agent evaluation:** Evaluate every checkpoint on the 50-task confined agent benchmark (`target/agent`) under strict trajectory validity gating and compare episodic-memory modes (`off`, `emeans`, `random`).

## Host & Execution Rules

- Every heavy command (calibration, LR sweep, multi-seed training, `run-all.sh`) MUST run via `crew job run <name> --timeout <seconds> -- ...`.
- Always use `nice -n 19` and at most **4 concurrent processes/threads** (`OMP_NUM_THREADS=1` per process, max 4 parallel training processes).
- Never commit `data/`, `checkpoints/`, `artifacts/`, `.cache/`, or `.work/` to Git.
- Record verified SHA-256 hashes of the deterministic single-seed reproduction (`scripts/run-all.sh`) in `ARTIFACTS.sha256` and update `README.md` and `docs/round-two-report.md` strictly with numbers measured on the committed sources.
