# Task Guide: Second-Model Code Review Checklist

## Purpose

Before accepting any code or script change produced by a Mistral model in `projects/lkjscript-lm/`, a second distinct Mistral model reviews the `git diff` against this checklist.

## Review Criteria

1. **Correctness & Edge Cases:**
   - Are arithmetic, parsing, indexing, and loop bounds exact (no off-by-one, division by zero, or silent NaN/0 fallback)?
   - Are CLI argument positions and defaults 100% backward-compatible with existing scripts (`scripts/run-all.sh`, `scripts/summarize_study.py`, `scripts/plot_curves.py`)?
2. **Determinism & Bit-Identical Reproducibility:**
   - Does any change introduce nondeterministic ordering, wall-clock branching inside optimizer/training updates, or unseeded RNG?
3. **`lkjscript` Language Compatibility (pin `449caebb3`):**
   - No unsupported `f64` methods (`.sqrt()`, `.abs()`, `.parse::<f64>()`), no float `Display` in `format!`, explicit typed integer literals (`0usize`, `1usize`, `0.0f64`).
4. **Scientific Honesty & Scope:**
   - Are all metrics, column names, and labels accurate (no FLOP/wall-time conflation, no hardcoded fake numbers)?
5. **Repository Hygiene:**
   - No local `/home/...` paths, secrets, tokens, or generated outputs committed.

## Output Format

Respond concisely with:
- **Verdict:** `APPROVE` or `REQUEST_CHANGES`
- **Blocking issues** (file, line/hunk, exact bug and fix)
- **Non-blocking notes** (optional)
