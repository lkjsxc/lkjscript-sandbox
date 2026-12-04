#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
task=${1:-help}
[[ $# -eq 0 ]] || shift
case "$task" in
  setup) exec sh scripts/setup.sh "$@" ;;
  build) exec sh scripts/build.sh "$@" ;;
  check) exec sh scripts/check.sh "$@" ;;
  test) exec sh scripts/test.sh "$@" ;;
  run) exec sh scripts/run-all.sh "$@" ;;
  help|--help|-h) printf '%s\n' 'lkjscript-lm tasks: setup build check test run' \
    'run = full reproduction (~12+ min, nice -n 19, 3 training processes); LKJLM_STEPS=20 for a smoke run.' ;;
  *) printf 'Unknown lkjscript-lm task: %s\n' "$task" >&2; exit 2 ;;
esac
