#!/bin/sh
# Fast static checks: shell/python syntax, JSON, data-manifest sanity, lkjscript type/check of every source.
set -eu
. "$(dirname -- "$0")/lib.sh"
require_toolchain
cd "$REPO_ROOT"
for f in scripts/*.sh project.sh; do sh -n "$f" 2>/dev/null || bash -n "$f"; done
for f in scripts/*.py; do python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f"; done
python3 -c 'import json; json.load(open("DATA_MANIFEST.json"))'
# Check every crate root (submodules math, emeans, tokenizer, model are checked via their crate roots).
for f in src/emeans_parity.lkj src/curate.lkj src/train.lkj src/agent.lkj \
         src/test_math.lkj src/test_gradcheck.lkj src/test_agent_safety.lkj; do
    nice -n 19 "$LKJ" check "$f"
    echo "checked $f"
done
nice -n 19 "$LKJ" authority src/agent.lkj | sed -n '1,9p'
echo "PASS lkjscript-lm check"
