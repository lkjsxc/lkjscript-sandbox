#!/bin/sh
# Shared helpers for project.sh and run-all.sh. Source this file; do not execute it.
# Everything generated stays inside this project directory and is git-ignored.
REPO_ROOT=${REPO_ROOT:-$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)}
LKJSCRIPT_COMMIT="449caebb3045027964e859dcc1a2d6cb0d42e8bb"
# Override only to point at a mirror/local clone of the same public repository.
LKJSCRIPT_REPO="${LKJLM_LKJSCRIPT_REPO:-https://github.com/lkjsxc/lkjscript.git}"
FAISS_URL="https://files.pythonhosted.org/packages/19/a8/82737cf7c2171287ca38c9e0b07e62607c4ab1cbfaaec5f8919595ca44b5/faiss_cpu-1.16.0-cp310-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
FAISS_SHA256="876abdd551465c9a81c27eda6f42cbe76d17592acb582834e9ec53b763ff5724"
LKJ="$REPO_ROOT/.toolchain/lkjscript/target/lkjscript"

ensure_dirs() {
    mkdir -p "$REPO_ROOT/.toolchain" "$REPO_ROOT/.cache" "$REPO_ROOT/target" "$REPO_ROOT/data" \
        "$REPO_ROOT/checkpoints" "$REPO_ROOT/artifacts/emeans_parity" "$REPO_ROOT/artifacts/train" \
        "$REPO_ROOT/artifacts/agent" "$REPO_ROOT/artifacts/plots"
}

# Clone and bootstrap the pinned lkjscript (generation two) into .toolchain/lkjscript.
ensure_toolchain() {
    ensure_dirs
    tc="$REPO_ROOT/.toolchain/lkjscript"
    if [ ! -d "$tc/.git" ]; then
        git clone --no-checkout "$LKJSCRIPT_REPO" "$tc"
    fi
    git -C "$tc" checkout --quiet "$LKJSCRIPT_COMMIT"
    [ "$(git -C "$tc" rev-parse HEAD)" = "$LKJSCRIPT_COMMIT" ] || { echo "lkjscript checkout is not $LKJSCRIPT_COMMIT" >&2; exit 1; }
    if [ ! -x "$tc/target/lkjscript" ]; then
        (cd "$tc" && nice -n 19 sh tools/bootstrap.sh)
    fi
}

require_toolchain() {
    [ -x "$LKJ" ] || { echo "Pinned lkjscript missing; run: ./sandbox lkjscript-lm setup" >&2; exit 2; }
    [ "$(git -C "$REPO_ROOT/.toolchain/lkjscript" rev-parse HEAD 2>/dev/null)" = "$LKJSCRIPT_COMMIT" ] || { echo "Toolchain is not the pinned commit; run setup." >&2; exit 2; }
}

# Repo-local faiss-cpu 1.16.0 for the e-means parity check only (checksum-verified wheel).
ensure_venv() {
    ensure_dirs
    [ -x "$REPO_ROOT/.venv/bin/python" ] && return 0
    pyver=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
    site="$REPO_ROOT/.venv/lib/python$pyver/site-packages"
    mkdir -p "$site" "$REPO_ROOT/.venv/bin"
    curl -fLsS "$FAISS_URL" -o "$REPO_ROOT/.cache/faiss_cpu.whl"
    printf '%s  %s\n' "$FAISS_SHA256" "$REPO_ROOT/.cache/faiss_cpu.whl" | sha256sum -c - >/dev/null \
        || { echo "faiss wheel SHA-256 mismatch" >&2; rm -f "$REPO_ROOT/.cache/faiss_cpu.whl"; exit 1; }
    python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$REPO_ROOT/.cache/faiss_cpu.whl" "$site"
    cat > "$REPO_ROOT/.venv/bin/python" <<PYEOF
#!/bin/sh
export PYTHONPATH="$site\${PYTHONPATH:+:\$PYTHONPATH}"
exec /usr/bin/env python3 "\$@"
PYEOF
    chmod +x "$REPO_ROOT/.venv/bin/python"
}

# Build every static ELF into target/ (granted authorities are listed explicitly).
build_all() {
    ensure_dirs
    cd "$REPO_ROOT"
    nice -n 19 "$LKJ" build src/emeans_parity.lkj \
        --grant out --grant workdir=env:LKJLM_WORKDIR \
        -o target/emeans_parity
    nice -n 19 "$LKJ" build src/curate.lkj \
        --grant out --grant datadir=env:LKJLM_DATADIR --grant clock \
        -o target/curate
    nice -n 19 "$LKJ" build src/train.lkj \
        --grant out --grant args_cap --grant datadir=env:LKJLM_DATADIR --grant outdir=env:LKJLM_OUTDIR --grant clock \
        -o target/train
    nice -n 19 "$LKJ" build src/agent.lkj \
        --grant out --grant args_cap \
        --grant ckptdir=env:LKJLM_CKPTDIR \
        --grant datadir=env:LKJLM_DATADIR \
        --grant fixtures=env:LKJLM_FIXTURES \
        --grant outdir=env:LKJLM_OUTDIR \
        --grant clock \
        -o target/agent
    nice -n 19 "$LKJ" build src/test_agent_safety.lkj \
        --grant out --grant fixtures=env:LKJLM_FIXTURES \
        -o target/test_agent_safety
}
