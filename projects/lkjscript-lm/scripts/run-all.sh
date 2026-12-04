#!/bin/sh
# End-to-end clean-clone reproduction script for lkjlm.
# Rebuilds pinned lkjscript, verifies e-means parity against faiss 1.16.0,
# runs Spherical e-means curation + 4 matched nGPT pretraining arms,
# evaluates the confined deterministic agent on the 50-task benchmark,
# and generates plots & SHA-256 records.
set -eu

. "$(dirname -- "$0")/lib.sh"
cd "$REPO_ROOT"

STEPS_MUON="${LKJLM_STEPS:-100}"
STEPS_ADAMW="${LKJLM_STEPS_ADAMW:-$((STEPS_MUON * 2))}"
BATCH="${LKJLM_BATCH:-4}"
SEEDS="${LKJLM_SEEDS:-${LKJLM_SEED:-42}}"
LR_ADAM_TUNED="${LKJLM_LR_ADAM:-0.020}"
LR_ADAM_DEF="0.012"
LR_MUON="${LKJLM_LR_MUON:-0.045}"
MEM_MODE="${LKJLM_MEM_MODE:-0}"
SCALE="${LKJLM_SCALE:-small}"
AGENT_MEM_MODE="${LKJLM_AGENT_MEM_MODE:-off}"

ensure_dirs

echo "=== [1/7] Pin & bootstrap lkjscript ($LKJSCRIPT_COMMIT) ==="
ensure_toolchain

echo "=== [2/7] Setup repo-local .venv with faiss-cpu 1.16.0 (parity check only) ==="
ensure_venv

echo "=== [3/7] Run pure-lkjscript unit tests (math, nGPT gradcheck, confinement safety) ==="
nice -n 19 "$LKJ" test src/test_math.lkj --engine native
nice -n 19 "$LKJ" test src/test_gradcheck.lkj --engine native

echo "=== [4/7] Build all pure-lkjscript static x86-64 ELF binaries ==="
build_all

echo "=== [5/7] Verify e-means parity against faiss 1.16.0 & benchmark vs Lloyd ==="
nice -n 19 .venv/bin/python scripts/verify_emeans_parity.py

echo "=== [6/7] Generate corpus & run unsupervised pure-lkjscript Spherical e-means curation ==="
nice -n 19 python3 scripts/prepare_corpus.py
LKJLM_FIXTURES="$REPO_ROOT/fixtures" nice -n 19 target/test_agent_safety
LKJLM_DATADIR="$REPO_ROOT/data" nice -n 19 target/curate

echo "=== [7/7] Run 4 matched pretraining arms per seed & evaluate agent ==="
for seed in $SEEDS; do
    echo "--- Seed $seed: Training 4 arms ---"
    LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
        OMP_NUM_THREADS=1 nice -n 19 target/train train_emeans.txt "emeans_muon_s${seed}.ckpt" "emeans_muon_s${seed}.csv" 1 "$STEPS_MUON" "$BATCH" "$seed" "$MEM_MODE" "$SCALE" "$LR_ADAM_DEF" "$LR_MUON" \
        > "artifacts/train/emeans_muon_s${seed}.log" 2>&1 &
    PID1=$!
    LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
        OMP_NUM_THREADS=1 nice -n 19 target/train train_random.txt "random_muon_s${seed}.ckpt" "random_muon_s${seed}.csv" 1 "$STEPS_MUON" "$BATCH" "$seed" "$MEM_MODE" "$SCALE" "$LR_ADAM_DEF" "$LR_MUON" \
        > "artifacts/train/random_muon_s${seed}.log" 2>&1 &
    PID2=$!
    LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
        OMP_NUM_THREADS=1 nice -n 19 target/train train_rule.txt "rule_muon_s${seed}.ckpt" "rule_muon_s${seed}.csv" 1 "$STEPS_MUON" "$BATCH" "$seed" "$MEM_MODE" "$SCALE" "$LR_ADAM_DEF" "$LR_MUON" \
        > "artifacts/train/rule_muon_s${seed}.log" 2>&1 &
    PID3=$!
    LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
        OMP_NUM_THREADS=1 nice -n 19 target/train train_emeans.txt "emeans_adamw_s${seed}.ckpt" "emeans_adamw_s${seed}.csv" 0 "$STEPS_ADAMW" "$BATCH" "$seed" "$MEM_MODE" "$SCALE" "$LR_ADAM_TUNED" "$LR_MUON" \
        > "artifacts/train/emeans_adamw_s${seed}.log" 2>&1 &
    PID4=$!

    wait "$PID1"
    wait "$PID2"
    wait "$PID3"
    wait "$PID4"

    echo "--- Seed $seed: Agent evaluation ---"
    LKJLM_CKPTDIR="$REPO_ROOT/checkpoints" \
    LKJLM_DATADIR="$REPO_ROOT/data" \
    LKJLM_FIXTURES="$REPO_ROOT/fixtures" \
    LKJLM_OUTDIR="$REPO_ROOT/artifacts/agent" \
        OMP_NUM_THREADS=1 nice -n 19 target/agent "emeans_muon_s${seed}.ckpt" agent_tasks.tsv memory_bank.tsv "emeans_muon_s${seed}_${AGENT_MEM_MODE}.txt" "$AGENT_MEM_MODE" \
        > "artifacts/agent/emeans_muon_s${seed}.log" 2>&1 &
    PID1=$!
    LKJLM_CKPTDIR="$REPO_ROOT/checkpoints" \
    LKJLM_DATADIR="$REPO_ROOT/data" \
    LKJLM_FIXTURES="$REPO_ROOT/fixtures" \
    LKJLM_OUTDIR="$REPO_ROOT/artifacts/agent" \
        OMP_NUM_THREADS=1 nice -n 19 target/agent "random_muon_s${seed}.ckpt" agent_tasks.tsv memory_bank.tsv "random_muon_s${seed}_${AGENT_MEM_MODE}.txt" "$AGENT_MEM_MODE" \
        > "artifacts/agent/random_muon_s${seed}.log" 2>&1 &
    PID2=$!
    LKJLM_CKPTDIR="$REPO_ROOT/checkpoints" \
    LKJLM_DATADIR="$REPO_ROOT/data" \
    LKJLM_FIXTURES="$REPO_ROOT/fixtures" \
    LKJLM_OUTDIR="$REPO_ROOT/artifacts/agent" \
        OMP_NUM_THREADS=1 nice -n 19 target/agent "rule_muon_s${seed}.ckpt" agent_tasks.tsv memory_bank.tsv "rule_muon_s${seed}_${AGENT_MEM_MODE}.txt" "$AGENT_MEM_MODE" \
        > "artifacts/agent/rule_muon_s${seed}.log" 2>&1 &
    PID3=$!
    LKJLM_CKPTDIR="$REPO_ROOT/checkpoints" \
    LKJLM_DATADIR="$REPO_ROOT/data" \
    LKJLM_FIXTURES="$REPO_ROOT/fixtures" \
    LKJLM_OUTDIR="$REPO_ROOT/artifacts/agent" \
        OMP_NUM_THREADS=1 nice -n 19 target/agent "emeans_adamw_s${seed}.ckpt" agent_tasks.tsv memory_bank.tsv "emeans_adamw_s${seed}_${AGENT_MEM_MODE}.txt" "$AGENT_MEM_MODE" \
        > "artifacts/agent/emeans_adamw_s${seed}.log" 2>&1 &
    PID4=$!

    wait "$PID1"
    wait "$PID2"
    wait "$PID3"
    wait "$PID4"
done

echo "--- Pretraining Headline Summary ---"
for seed in $SEEDS; do
    for arm in emeans_muon random_muon rule_muon emeans_adamw; do
        echo "[$arm seed=$seed]"
        tail -n 3 "artifacts/train/${arm}_s${seed}.log"
    done
done

echo "--- Confined Agent Summary ---"
for seed in $SEEDS; do
    for arm in emeans_muon random_muon rule_muon emeans_adamw; do
        echo "[$arm seed=$seed]"
        head -n 3 "artifacts/agent/${arm}_s${seed}_${AGENT_MEM_MODE}.txt"
    done
done

python3 scripts/summarize_study.py --ckpt-dir checkpoints --agent-dir artifacts/agent --out-json artifacts/study_summary.json --out-md artifacts/study_summary.md
python3 scripts/plot_curves.py checkpoints artifacts/plots
sha256sum checkpoints/*.ckpt data/*.tsv data/train_*.txt | LC_ALL=C sort -k2 > artifacts/SHA256SUMS.txt
echo "=== ALL REPRODUCTION CHECKS COMPLETE ==="
