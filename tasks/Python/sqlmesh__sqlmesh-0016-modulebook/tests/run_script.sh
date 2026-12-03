#!/usr/bin/env bash
# Run this task's graded test suite. The repo lives at /app, pinned to base_commit.
# -rA is required: the parser reads pytest's short-test-summary block.
set -euo pipefail

cd /app

TEST_FILES=(
  "tests/core/module_book/test_cli.py"
  "tests/core/module_book/test_config.py"
  "tests/core/module_book/test_context.py"
  "tests/core/module_book/test_enlisting.py"
  "tests/core/module_book/test_inspection.py"
  "tests/core/module_book/test_lanes.py"
  "tests/core/module_book/test_loading.py"
  "tests/core/module_book/test_operators.py"
  "tests/core/module_book/test_pick_up.py"
  "tests/core/module_book/test_retries.py"
  "tests/core/module_book/test_rules.py"
  "tests/core/module_book/test_selecting.py"
  "tests/core/module_book/test_settling.py"
  "tests/core/module_book/test_store.py"
  "tests/cli/test_cli.py"
  "tests/core/test_context.py"
  "tests/core/test_loader.py"
)

# The tests/core/module_book files are created by the test patch and do not exist at the bare
# base commit. pytest aborts the whole session (exit 4, zero tests run) when any path
# argument is missing -- --continue-on-collection-errors does not cover that -- so pass
# only the files that are present.
EXISTING=()
for f in "${TEST_FILES[@]}"; do
  if [ -e "$f" ]; then
    EXISTING+=("$f")
  else
    echo "run_script.sh: skipping missing test file $f" >&2
  fi
done

python -m pytest   "${EXISTING[@]}"   -rA --tb=short -p no:cacheprovider --color=no --continue-on-collection-errors
