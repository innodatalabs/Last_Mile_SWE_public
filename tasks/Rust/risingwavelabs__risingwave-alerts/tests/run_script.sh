#!/bin/bash
# Runs the pass-to-pass suite and the held-out suite of the one crate this task touches.
# Never fails: the parser, not the exit status, decides. A suite that does not compile
# contributes no test names, which the grader scores as not passed.
set +e
exec 2>&1
export CARGO_HOME="${CARGO_HOME:-/usr/local/cargo}" RUSTUP_HOME="${RUSTUP_HOME:-/usr/local/rustup}"
export PATH="$CARGO_HOME/bin:$PATH"
command -v cargo >/dev/null || { echo "FATAL: cargo not on PATH ($PATH)"; exit 0; }
echo "===CRATE:risingwave_common_metrics==="
cargo test --offline -p risingwave_common_metrics --lib
cargo test --offline -p risingwave_common_metrics --test alerts
exit 0
