#!/bin/bash
# Run the task's two suites in the one crate the task touches. Invoked from /app
# by Harbor's grade.py; never fails, because the parser -- not the exit status --
# decides the result. A suite that does not compile simply contributes no test
# names, which the grader scores as "not passed".
#
# The `===CRATE:` marker tells the parser which crate the section belongs to;
# cargo's own `Running ...` banners identify the target within a section.
set +e
# Cargo prints the `Running <target>` banners on stderr but the `test ... ok`
# lines on stdout. Merge the streams here so the parser sees each banner
# immediately before the results it introduces; splitting them would strand
# every test result from the target it belongs to.
exec 2>&1

# A login shell re-sets PATH from /etc/profile, which drops the cargo bin dir the
# base image puts there via ENV. Put it back rather than depending on how the
# harness happens to spawn us.
export CARGO_HOME="${CARGO_HOME:-/usr/local/cargo}"
export RUSTUP_HOME="${RUSTUP_HOME:-/usr/local/rustup}"
export PATH="$CARGO_HOME/bin:$PATH"
command -v cargo >/dev/null || { echo "FATAL: cargo not on PATH ($PATH)"; exit 0; }

# --offline: the image carries the whole dependency graph and the verifier runs
# with no network, so a build that reaches for the registry should say so at
# once rather than retry until the timeout.
echo "===CRATE:remote_storage==="
cargo test --offline -p remote_storage --lib
cargo test --offline -p remote_storage --test apportion

exit 0
