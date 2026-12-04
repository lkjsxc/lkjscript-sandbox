# Task Guide: Update `scripts/run-all.sh` for Round-Two 4-Arm Multi-Seed Reproduction

## Purpose

Update `scripts/run-all.sh` from round one's 3-arm single-seed script to round two's de-confounded 4-arm pipeline (including the rule-based boilerplate-filter control and wall-time-matched tuned AdamW arm), supporting both single-seed default reproduction (`LKJLM_SEEDS="42"`) and multi-seed reproduction (`LKJLM_SEEDS="42 43 44 45 46"`).

## Exact Requirements

1. **POSIX `sh` (`#!/bin/sh`, `set -eu`), sourcing `lib.sh`.**
2. **Environment variables & defaults:**
   - `STEPS_MUON="${LKJLM_STEPS:-100}"`
   - `STEPS_ADAMW="${LKJLM_STEPS_ADAMW:-$((STEPS_MUON * 2))}"` (automatically scales for `LKJLM_STEPS=20` smoke tests)
   - `BATCH="${LKJLM_BATCH:-4}"`
   - `SEEDS="${LKJLM_SEEDS:-${LKJLM_SEED:-42}}"`
   - `LR_ADAM_TUNED="${LKJLM_LR_ADAM:-0.020}"`
   - `LR_ADAM_DEF="0.012"`
   - `LR_MUON="${LKJLM_LR_MUON:-0.045}"`
   - `MEM_MODE="${LKJLM_MEM_MODE:-0}"`
   - `SCALE="${LKJLM_SCALE:-small}"`
   - `AGENT_MEM_MODE="${LKJLM_AGENT_MEM_MODE:-off}"`
3. **Steps [1/7] through [6/7]:** Keep identical to current `scripts/run-all.sh` (toolchain, faiss venv, unit tests, static ELF build, faiss parity, corpus prep + `test_agent_safety` + `curate`).
4. **Step [7/7] (4 matched arms per seed, `<= 4` concurrent processes, `nice -n 19`, `OMP_NUM_THREADS=1`):**
   - For each `seed` in `$SEEDS`:
     - Train all 4 arms in parallel:
       - `emeans_muon_s${seed}`: `train_emeans.txt`, `use_muon=1`, `$STEPS_MUON`, `$LR_ADAM_DEF`, `$LR_MUON`
       - `random_muon_s${seed}`: `train_random.txt`, `use_muon=1`, `$STEPS_MUON`, `$LR_ADAM_DEF`, `$LR_MUON`
       - `rule_muon_s${seed}`: `train_rule.txt`, `use_muon=1`, `$STEPS_MUON`, `$LR_ADAM_DEF`, `$LR_MUON`
       - `emeans_adamw_s${seed}`: `train_emeans.txt`, `use_muon=0`, `$STEPS_ADAMW`, `$LR_ADAM_TUNED`, `$LR_MUON`
     - Wait for all 4 PIDs.
     - Run `target/agent` on all 4 arms in parallel (`${arm}_s${seed}.ckpt`, output `${arm}_s${seed}_${AGENT_MEM_MODE}.txt`, mode `$AGENT_MEM_MODE`), and wait for all 4 PIDs.
   - Print concise pretraining & agent summaries.
   - Run `python3 scripts/summarize_study.py --ckpt-dir checkpoints --agent-dir artifacts/agent --out-json artifacts/study_summary.json --out-md artifacts/study_summary.md`.
   - Run `python3 scripts/plot_curves.py checkpoints artifacts/plots`.
   - Write sorted `sha256sum` digests of `checkpoints/*.ckpt data/*.tsv data/train_*.txt` to `artifacts/SHA256SUMS.txt`.

## Verification

- `sh -n scripts/run-all.sh && bash -n scripts/run-all.sh`
- Do NOT run `scripts/run-all.sh` directly inside this task (a heavy study job is already running on the host).
