#!/bin/bash
# Runs the graded tests in two phases and prints libtest results to stdout. Executed with cwd=/app by tests/grade.py.
#
#   phase P2P : the candidate tree WITHOUT the held-out test file -> cargo test -p redb@4.4.0 --no-fail-fast
#   phase F2P : the held-out test file planted from test_patch.diff -> cargo test -p redb@4.4.0 --test clone_tests
#
# Two phases because the held-out tests call the new public API: on a tree without it (e.g. the base commit) they do
# not compile, and in Rust one test target that fails to compile stops `cargo test` from running any target. The
# held-out file is authoritative: whatever the candidate left at tests/clone_tests.rs is replaced by it for phase F2P.
set -uo pipefail
cd /app
export PATH="${CARGO_HOME:-/usr/local/cargo}/bin:$PATH"
git config --global --add safe.directory '*' >/dev/null 2>&1 || true
TP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/test_patch.diff"
HIDDEN=tests/clone_tests.rs

rm -f "$HIDDEN"
echo "### PHASE P2P"
cargo test -p redb@4.4.0 --no-fail-fast 2>&1 || true

echo "### PHASE F2P"
rm -f "$HIDDEN"
if git apply --whitespace=nowarn --include="$HIDDEN" "$TP"; then
  echo "### planted $HIDDEN"
  cargo test -p redb@4.4.0 --test clone_tests --no-fail-fast 2>&1 || true
else
  echo "### test_patch.diff does not apply: the held-out tests cannot run"
fi
exit 0
