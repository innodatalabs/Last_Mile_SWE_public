#!/bin/bash
# Harbor run_script for quickwit__es-async-search. Runs from /app (cwd set by grade.py).
export CARGO_HOME="${CARGO_HOME:-/usr/local/cargo}"
export RUSTUP_HOME="${RUSTUP_HOME:-/usr/local/rustup}"
export PATH="$CARGO_HOME/bin:$PATH"
set -uo pipefail

cd quickwit || exit 1

# One crate per cargo invocation, and the marker the parser keys on. A crate that fails to
# COMPILE aborts only its own invocation; with a single invocation no other crate would report
# at all, and a solution that broke one crate's build would look like a solution that broke
# every test in the workspace.
for crate in quickwit-integration-tests quickwit-serve; do
  echo "===HARBOR_SUITE=== $crate"
  cargo test -p "$crate" -- --test-threads=1 2>&1
done
