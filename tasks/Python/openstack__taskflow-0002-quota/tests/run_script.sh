#!/bin/bash
# Runs the selected test files and prints pytest -rA results to stdout.
# Executed with cwd=/app by tests/grade.py.
#
# Only files that exist are passed to pytest: before the held-out tests are added the
# taskflow/tests/unit/quota files are absent, and naming a missing path would abort the
# whole run. --continue-on-collection-errors keeps the P2P files running when a held-out
# file fails to import (feature not implemented yet). -o addopts= drops any addopts so
# that the result lines stay plain.
cd /app
FILES=""
for f in \
  taskflow/tests/unit/quota/test_engine.py \
  taskflow/tests/unit/quota/test_inspection.py \
  taskflow/tests/unit/quota/test_pick_up.py \
  taskflow/tests/unit/quota/test_pools.py \
  taskflow/tests/unit/quota/test_record.py \
  taskflow/tests/unit/quota/test_starting.py \
  taskflow/tests/unit/quota/test_streaks.py \
  taskflow/tests/unit/test_retries.py \
  taskflow/tests/unit/test_suspend.py \
  taskflow/tests/unit/test_engine_helpers.py \
  taskflow/tests/unit/action_engine/test_builder.py \
  taskflow/tests/unit/action_engine/test_compile.py \
  taskflow/tests/unit/action_engine/test_creation.py \
  taskflow/tests/unit/action_engine/test_scoping.py; do
  [ -e "$f" ] && FILES="$FILES $f"
done
python3 -u -m pytest -o addopts= -p no:cacheprovider -rA --tb=no -q -W ignore::DeprecationWarning \
  --continue-on-collection-errors $FILES
