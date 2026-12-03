#!/bin/bash
# Runs the graded tests in two phases and prints libtest results to stdout. Executed with cwd=/app by tests/grade.py.
#
#   phase P2P : the candidate tree WITHOUT the held-out test file -> cargo test --lib --bins --tests --no-fail-fast
#   phase F2P : the held-out test file planted from test_patch.diff -> cargo test --test alert_backtest
#
# Two phases so that a held-out test file that fails to compile against a candidate tree can only cost the held-out
# tests, never the existing ones (one test target that fails to compile stops `cargo test` from running any target).
# Doc-tests are not run: they are slow to build one by one and their names embed line numbers.
# The held-out file is authoritative: whatever the candidate left at tests/alert_backtest.rs is replaced by it.
set -uo pipefail
cd /app
export PATH="${CARGO_HOME:-/usr/local/cargo}/bin:$PATH"
git config --global --add safe.directory '*' >/dev/null 2>&1 || true
TP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/test_patch.diff"
HIDDEN=tests/alert_backtest.rs

rm -f "$HIDDEN"
echo "### PHASE P2P"
cargo test --lib --bins --tests --no-fail-fast 2>&1 || true

echo "### PHASE F2P"
rm -f "$HIDDEN"
if git apply --whitespace=nowarn --include="$HIDDEN" "$TP"; then
  echo "### planted $HIDDEN"
  cargo test --test alert_backtest --no-fail-fast 2>&1 || true
else
  echo "### test_patch.diff does not apply: the held-out tests cannot run"
fi
exit 0
