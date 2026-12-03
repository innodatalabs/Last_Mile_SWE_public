#!/bin/bash
# Runs the held-out tests of the `git remote` task, then the regression tests that sit next to the
# changed code (config, refs, reflog, porcelain remote/clone/branch, CLI remote, source checks).
#
# Two separate unittest processes, each with its own timeout: a candidate implementation that hangs
# in one of the new tests must not hide the regression results, and vice versa.
# `-v` output is what tests/parser.py reads.

set -u
cd /app

NEW_MODULES=(
  tests.porcelain.test_remote
)

REGRESSION_TESTS=(
  tests.porcelain.RemoteAddTests
  tests.porcelain.RemoteRemoveTests
  tests.porcelain.CloneTests
  tests.porcelain.BranchTrackingTests
  tests.porcelain.BranchRemoteListTests
  tests.porcelain.SymbolicRefTests
  tests.porcelain.ReflogTest
  tests.cli.test_cli.RemoteCommandTest
  tests.test_config.ApplyInsteadOfTests
  tests.test_config.ConfigDictTests
  tests.test_config.ConfigFileSetTests
  tests.test_config.StackedConfigTests
  tests.test_config.CaseInsensitiveConfigTests
  tests.test_refs.CheckRefFormatTests
  tests.test_refs.DiskRefsContainerTests
  tests.test_refs.ParseSymrefValueTests
  tests.test_reflog
  tests.test_source
)

run_tests() {
  # $1 is the time limit in seconds; -k 30: SIGKILL 30 s after SIGTERM if the process ignores it.
  # The new module takes about 2.5 minutes on an idle machine and more than twice that on a busy
  # one; the limits (1200 + 300 s) stay inside the 1800 s the verifier is allowed in task.toml.
  limit=$1
  shift
  timeout -k 30 "$limit" python -m unittest -v "$@"
}

rc=0
run_tests 1200 "${NEW_MODULES[@]}" || rc=1
# A killed process can leave a result line without its end; keep the next process off it.
echo >&2
run_tests 300 "${REGRESSION_TESTS[@]}" || rc=1
exit "$rc"
