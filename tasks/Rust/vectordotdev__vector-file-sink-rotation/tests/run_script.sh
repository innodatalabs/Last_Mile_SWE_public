#!/bin/bash
# Runs the graded cargo command for vectordotdev__vector-file-sink-rotation and prints machine-readable libtest results to stdout.
# Executed with cwd=/app by tests/grade.py (kit template, unmodified).
#
# Steps (the task 6 verifier, bundles/verifier_tests/test.sh, expressed in the Harbor layout):
#   1 plant the held-out suite: write src/sinks/file/rotation_tests.rs from test_patch.diff by force (SHA256 logged)
#     and declare it at the end of src/sinks/file/mod.rs unless `mod rotation_tests;` is already there - only if the
#     file was planted (a run without the test patch must still compile: the validator's pure-base state)
#   2 #![deny(warnings)] -> #![warn(warnings)] in src/lib.rs
#   3 cargo test --lib --no-default-features --features sinks-file -- --test-threads=4 (3600 s timeout)
#   4 re-run listed tests that FAILED, isolated and serially, up to 2 rounds; parser.py counts a test as passed if
#     any run passed
# The script never aborts early.
set -uo pipefail

cd /app
export PATH="${CARGO_HOME:-/usr/local/cargo}/bin:$PATH"
TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEST_PATCH="$TESTS_DIR/test_patch.diff"
LOGDIR=/logs/verifier
mkdir -p "$LOGDIR"
git config --global --add safe.directory '*' >/dev/null 2>&1 || true

# --- 1. plant the held-out suite (authoritative; overwrites whatever is in the tree) ---
HIDDEN=src/sinks/file/rotation_tests.rs
rm -f "$HIDDEN"
git apply --whitespace=nowarn --include="$HIDDEN" "$TEST_PATCH" || echo "### WARNING: could not plant the held-out suite"
if [ -f "$HIDDEN" ] && ! grep -qxF 'mod rotation_tests;' src/sinks/file/mod.rs; then
  printf '\n#[cfg(test)]\nmod rotation_tests;\n' >> src/sinks/file/mod.rs
  echo "### declared the hidden test module in src/sinks/file/mod.rs"
fi
echo "### planted:"
sha256sum "$HIDDEN" 2>&1 | sed 's/^/###   /'

# --- 2. warnings in the solution must not mask behaviour ---
sed -i 's/^#!\[deny(warnings)\]/#![warn(warnings)]/' src/lib.rs
echo "### /tmp: $(df -h /tmp | tail -1)"

# --- 3. the graded command ---
export CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-2}" TMPDIR=/tmp
FEATS="sinks-file"
echo "### RUN main: cargo test --lib --no-default-features --features $FEATS -- --test-threads=4"
timeout 3600 cargo test --lib --no-default-features --features "$FEATS" -- --test-threads=4 \
  2>&1 | tee "$LOGDIR/run_main.log"
echo "### cargo exit code: ${PIPESTATUS[0]}"

# --- 4. retry listed tests that FAILED (not missing), up to 2 rounds ---
failing() {
  # listed tests reported FAILED in the given logs (the last log wins)
  python3 - "$TESTS_DIR" "$@" <<'PY'
import json, os, re, sys
d = sys.argv[1]
listed = set(json.load(open(os.path.join(d, 'fail_to_pass.json')))) | set(json.load(open(os.path.join(d, 'pass_to_pass.json'))))
status = {}
for path in sys.argv[2:]:
    for name, st in re.findall(r'^test (\S+) \.\.\. (ok|FAILED|ignored)\b', open(path, errors='replace').read(), re.M):
        status[name] = st
print(' '.join(sorted(n for n, st in status.items() if st == 'FAILED' and n in listed)))
PY
}
TODO=$(failing "$LOGDIR/run_main.log")
for round in 1 2; do
  [ -z "$TODO" ] && break
  echo "### RUN retry $round: $TODO"
  # shellcheck disable=SC2086
  timeout 1200 cargo test --lib --no-default-features --features "$FEATS" -- --exact --test-threads=1 $TODO \
    2>&1 | tee "$LOGDIR/run_retry_$round.log"
  TODO=$(failing "$LOGDIR/run_retry_$round.log")
done
echo "### END"
exit 0
