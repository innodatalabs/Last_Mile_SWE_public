#!/usr/bin/env bash
# Run this task's graded test suite. The repo lives at /app, pinned to base_commit.
# -rA is required: the parser reads pytest's short-test-summary block.
# -o addopts= drops the repo's pytest.ini addopts (doctest collection of the whole
# package, xdist -n=1); the integration tests are run serially.
set -euo pipefail

cd /app

TEST_FILES=(
  "tests/integration/test_config.py"
  "tests/integration/test_reload.py"
  "tests/integration/test_sequential_xtriggers.py"
  "tests/integration/test_subprocctx.py"
  "tests/integration/test_workflow_db_mgr.py"
  "tests/integration/test_xtrigger_book.py"
  "tests/integration/test_xtrigger_mgr.py"
  "tests/unit/cfgspec/test_globalcfg.py"
  "tests/unit/cfgspec/test_workflow.py"
  "tests/unit/test_db_compat.py"
  "tests/unit/test_rundb.py"
  "tests/unit/test_workflow_db_mgr.py"
  "tests/unit/test_xtrigger_mgr.py"
  "tests/unit/xtrigger_book/test_book.py"
  "tests/unit/xtrigger_book/test_manager.py"
  "tests/unit/xtrigger_book/test_pickup.py"
  "tests/unit/xtriggers/test_echo.py"
  "tests/unit/xtriggers/test_wall_clock.py"
  "tests/unit/xtriggers/test_workflow_state.py"
  "tests/unit/xtriggers/test_xrandom.py"
)

# Files created by the test patch do not exist at the bare base commit; pytest
# aborts the whole session when a path argument is missing, so pass only the
# files that are present.
EXISTING=()
for f in "${TEST_FILES[@]}"; do
  if [ -e "$f" ]; then
    EXISTING+=("$f")
  else
    echo "run_script.sh: skipping missing test file $f" >&2
  fi
done

python -m pytest -o addopts= -p no:tornado \
  "${EXISTING[@]}" \
  --deselect tests/integration/test_config.py::test_CYLC_WORKFLOW_SRC_DIR_correctly_set \
  -rA --tb=short -p no:cacheprovider --color=no --continue-on-collection-errors
