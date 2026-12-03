#!/bin/bash
# Runs the held-out test files plus the repo's own tests for the retry
# subsystem the feature touches (smart and simple retry middlewares, retried
# tasks, the receiver that calls the middleware hooks, the kicker that sends
# retries, brokers, worker CLI arguments and logging, and the error templates
# the retry credit errors are built on), and prints pytest's -rA summary for
# parser.py. Executed with cwd=/app by tests/grade.py.
#
# --continue-on-collection-errors: if a held-out file fails to import, pytest
# must still run the pass-to-pass files instead of aborting the whole session.
#
# Only existing files are passed: the held-out test files are created by the
# test patch, and pytest treats a missing path argument as a usage error (exit 4,
# nothing collected), which would zero every pass-to-pass test on a tree where
# the patch is not applied.
cd /app
FILES=()
for f in \
  tests/middlewares/test_retry_credit.py \
  tests/middlewares/test_retry_credit_middleware.py \
  tests/abc/test_broker.py \
  tests/api/test_receiver_task.py \
  tests/brokers/test_inmemory.py \
  tests/brokers/test_shared.py \
  tests/cli/test_utils.py \
  tests/cli/worker/test_args.py \
  tests/cli/worker/test_log_collector.py \
  tests/cli/worker/test_parameters_parsing.py \
  tests/cli/worker/test_worker_logging.py \
  tests/middlewares/test_simple_retry.py \
  tests/middlewares/test_task_retry.py \
  tests/receiver/test_params_parser.py \
  tests/receiver/test_receiver.py \
  tests/test_acks.py \
  tests/test_error.py \
  tests/test_exceptions_flow.py \
  tests/test_funcs.py \
  tests/test_kicker.py \
  tests/test_requeue.py \
  tests/test_result.py \
  tests/test_retry_task.py \
  tests/test_state.py \
  tests/test_task.py \
  tests/test_utils.py \
  ; do
  [ -e "$f" ] && FILES+=("$f")
done
python3 -m pytest "${FILES[@]}" \
  -rA --tb=short -p no:cacheprovider -p no:randomly --color=no --continue-on-collection-errors 2>&1
