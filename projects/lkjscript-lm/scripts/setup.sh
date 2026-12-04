#!/bin/sh
# Fetch the pinned lkjscript and the checksum-verified faiss wheel into project-local ignored directories.
set -eu
. "$(dirname -- "$0")/lib.sh"
ensure_toolchain
ensure_venv
echo "lkjscript-lm setup complete (lkjscript $LKJSCRIPT_COMMIT)."
