#!/bin/bash
# Runs the graded test package and prints machine-readable results to stdout.
# Executed with cwd=/app by tests/grade.py.
#
# -count=1 defeats the test cache: a cached pass from the image build would score an attempt
# that never compiled. GOFLAGS/GOWORK match the image so a module resolution cannot reach for
# the network that the graded run does not have.
cd /app
export GOFLAGS=-mod=mod GOWORK=off GOTOOLCHAIN=local CGO_ENABLED=0

# One invocation, and the graded scope is exactly the package under test. This row is
# grounded: the held-out mute tally tests and the marker regression tests live in the SAME
# package, so a missing feature makes that package fail to build and NEITHER set can run.
# Grading a second package alongside it would let unrelated regression tests pass while
# marker does not compile, which reads as a partial regression rather than the honest
# build failure it is.
go test -v -count=1 -timeout 900s ./marker/ 2>&1
