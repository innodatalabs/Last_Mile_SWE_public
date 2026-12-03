#!/usr/bin/env bash
# Run this task's graded test suite. The repo lives at /app, pinned to base_commit.
# -rA is required: the parser reads pytest's short-test-summary block.
#
# Not `set -e`: pytest exits non-zero whenever anything fails, which is the normal
# case before the feature exists. The verdict is the parser's to make.
set -uo pipefail

cd /app

TEST_FILES=(
  "tests/test_visits.py"
  "tests/test_visits_records.py"
  "tests/test_visits_extensions.py"
  "tests/test_add_remove.py"
  "tests/test_async.py"
  "tests/test_core.py"
  "tests/test_enum.py"
  "tests/test_experimental.py"
  "tests/test_factory.py"
  "tests/test_imports.py"
  "tests/test_markup.py"
  "tests/test_mermaid.py"
  "tests/test_nesting.py"
  "tests/test_parallel.py"
  "tests/test_reuse.py"
  "tests/test_states.py"
  "tests/test_threading.py"
)

# The new test files are created by the test patch and do not exist at the bare
# base commit. pytest aborts the whole session (exit 4, zero tests run) when any
# path argument is missing -- --continue-on-collection-errors does not cover
# that -- so pass only the files that are present.
EXISTING=()
for f in "${TEST_FILES[@]}"; do
  if [ -e "$f" ]; then
    EXISTING+=("$f")
  else
    echo "run_script.sh: skipping missing test file $f" >&2
  fi
done

python -m pytest \
  "${EXISTING[@]}" \
  -rA --tb=short -p no:cacheprovider --color=no --continue-on-collection-errors -o addopts=

exit 0
