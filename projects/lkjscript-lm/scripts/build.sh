#!/bin/sh
# Build all static x86-64 ELF binaries into target/.
set -eu
. "$(dirname -- "$0")/lib.sh"
require_toolchain
build_all
echo "built: $(ls "$REPO_ROOT/target" | tr '\n' ' ')"
