#!/bin/sh
# End-to-end clean-clone reproduction script for lkjlm.
# Rebuilds pinned lkjscript, verifies e-means parity against faiss 1.16.0,
# runs Spherical e-means curation + 3 matched nGPT pretraining arms,
# evaluates the confined deterministic agent on the 50-task benchmark,
# and generates plots & SHA-256 records.
set -eu

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$REPO_ROOT"

LKJSCRIPT_COMMIT="449caebb3045027964e859dcc1a2d6cb0d42e8bb"
STEPS="${LKJLM_STEPS:-350}"
BATCH="${LKJLM_BATCH:-4}"
SEED="${LKJLM_SEED:-42}"

mkdir -p .toolchain .cache target data checkpoints artifacts/emeans_parity artifacts/train artifacts/agent artifacts/plots

echo "=== [1/7] Pin & bootstrap lkjscript ($LKJSCRIPT_COMMIT) ==="
if [ ! -x ".toolchain/lkjscript/target/lkjscript" ]; then
    if [ ! -d ".toolchain/lkjscript/.git" ]; then
        if [ -d "/home/coder/workspace/lkjscript/.git" ]; then
            git clone --no-checkout /home/coder/workspace/lkjscript .toolchain/lkjscript
        else
            git clone --no-checkout https://github.com/lkjsxc/lkjscript.git .toolchain/lkjscript
        fi
    fi
    git -C .toolchain/lkjscript checkout "$LKJSCRIPT_COMMIT"
    (cd .toolchain/lkjscript && nice -n 19 sh tools/bootstrap.sh)
fi
LKJ="$REPO_ROOT/.toolchain/lkjscript/target/lkjscript"

echo "=== [2/7] Setup repo-local .venv with faiss-cpu 1.16.0 (parity check only) ==="
if [ ! -x ".venv/bin/python" ]; then
    mkdir -p .venv/lib/python3.12/site-packages .venv/bin
    FAISS_URL="https://files.pythonhosted.org/packages/19/a8/82737cf7c2171287ca38c9e0b07e62607c4ab1cbfaaec5f8919595ca44b5/faiss_cpu-1.16.0-cp310-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
    curl -fLsS "$FAISS_URL" -o .cache/faiss_cpu.whl
    python3 -c '
import zipfile
with zipfile.ZipFile(".cache/faiss_cpu.whl") as z:
    z.extractall(".venv/lib/python3.12/site-packages")
'
    cat > .venv/bin/python <<EOF
#!/bin/sh
export PYTHONPATH="$REPO_ROOT/.venv/lib/python3.12/site-packages\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/python3 "\$@"
EOF
    chmod +x .venv/bin/python
fi

echo "=== [3/7] Run pure-lkjscript unit tests (math, nGPT gradcheck, confinement safety) ==="
nice -n 19 "$LKJ" test src/test_math.lkj --engine native
nice -n 19 "$LKJ" test src/test_gradcheck.lkj --engine native

echo "=== [4/7] Build all pure-lkjscript static x86-64 ELF binaries ==="
"$LKJ" build src/emeans_parity.lkj \
    --grant out --grant workdir=env:LKJLM_WORKDIR \
    -o target/emeans_parity
"$LKJ" build src/curate.lkj \
    --grant out --grant datadir=env:LKJLM_DATADIR --grant clock \
    -o target/curate
"$LKJ" build src/train.lkj \
    --grant out --grant args_cap --grant datadir=env:LKJLM_DATADIR --grant outdir=env:LKJLM_OUTDIR --grant clock \
    -o target/train
"$LKJ" build src/agent.lkj \
    --grant out --grant args_cap \
    --grant ckptdir=env:LKJLM_CKPTDIR \
    --grant datadir=env:LKJLM_DATADIR \
    --grant fixtures=env:LKJLM_FIXTURES \
    --grant outdir=env:LKJLM_OUTDIR \
    --grant clock \
    -o target/agent
"$LKJ" build src/test_agent_safety.lkj \
    --grant out --grant fixtures=env:LKJLM_FIXTURES \
    -o target/test_agent_safety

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
