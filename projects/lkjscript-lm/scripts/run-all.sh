#!/bin/sh
# End-to-end clean-clone reproduction script for lkjlm.
# Rebuilds pinned lkjscript, verifies e-means parity against faiss 1.16.0,
# runs Spherical e-means curation + 3 matched nGPT pretraining arms,
# evaluates the confined deterministic agent on the 50-task benchmark,
# and generates plots & SHA-256 records.
set -eu

. "$(dirname -- "$0")/lib.sh"
cd "$REPO_ROOT"

STEPS="${LKJLM_STEPS:-350}"
BATCH="${LKJLM_BATCH:-4}"
SEED="${LKJLM_SEED:-42}"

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

echo "=== [7/7] Run 3 matched pretraining arms (3 processes, nice -n 19) & evaluate agent ==="
LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
    nice -n 19 target/train train_emeans.txt emeans_muon.ckpt emeans_muon.csv 1 "$STEPS" "$BATCH" "$SEED" \
    > artifacts/train/emeans_muon.log 2>&1 &
PID1=$!
LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
    nice -n 19 target/train train_random.txt random_muon.ckpt random_muon.csv 1 "$STEPS" "$BATCH" "$SEED" \
    > artifacts/train/random_muon.log 2>&1 &
PID2=$!
LKJLM_DATADIR="$REPO_ROOT/data" LKJLM_OUTDIR="$REPO_ROOT/checkpoints" \
    nice -n 19 target/train train_emeans.txt emeans_adamw.ckpt emeans_adamw.csv 0 "$STEPS" "$BATCH" "$SEED" \
    > artifacts/train/emeans_adamw.log 2>&1 &
PID3=$!

wait "$PID1"
wait "$PID2"
wait "$PID3"

echo "--- Pretraining Headline Summary ---"
for arm in emeans_muon random_muon emeans_adamw; do
    echo "[$arm]"
    tail -n 3 "artifacts/train/${arm}.log"
done

echo "--- Confined Agent 50-Task Benchmark ---"
for arm in emeans_muon random_muon emeans_adamw; do
    LKJLM_CKPTDIR="$REPO_ROOT/checkpoints" \
    LKJLM_DATADIR="$REPO_ROOT/data" \
    LKJLM_FIXTURES="$REPO_ROOT/fixtures" \
    LKJLM_OUTDIR="$REPO_ROOT/artifacts/agent" \
        nice -n 19 target/agent "${arm}.ckpt" agent_tasks.tsv memory_bank.tsv "${arm}_agent.txt"
done

python3 scripts/plot_curves.py checkpoints artifacts/plots
sha256sum checkpoints/*.ckpt data/*.tsv data/train_*.txt > artifacts/SHA256SUMS.txt
echo "=== ALL REPRODUCTION CHECKS COMPLETE ==="
