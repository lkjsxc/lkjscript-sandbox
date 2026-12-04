#!/bin/sh
# Unit tests, confinement/safety test, and e-means parity vs faiss 1.16.0. No training; takes seconds to minutes.
set -eu
. "$(dirname -- "$0")/lib.sh"
require_toolchain
[ -x "$REPO_ROOT/.venv/bin/python" ] || { echo "faiss venv missing; run: ./sandbox lkjscript-lm setup" >&2; exit 2; }
cd "$REPO_ROOT"
ensure_dirs
nice -n 19 "$LKJ" test src/test_math.lkj --engine native
nice -n 19 "$LKJ" test src/test_gradcheck.lkj --engine native
build_all
LKJLM_FIXTURES="$REPO_ROOT/fixtures" nice -n 19 target/test_agent_safety
nice -n 19 .venv/bin/python scripts/verify_emeans_parity.py
echo "PASS lkjscript-lm test"
