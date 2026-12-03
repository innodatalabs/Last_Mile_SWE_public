#!/bin/bash
cd /app
export GOFLAGS=-mod=mod GOWORK=off GOTOOLCHAIN=local CGO_ENABLED=0

# One invocation for the whole graded scope. This row is grounded: the held-out bootstrap address renewer
# tests and the upstream package's own regression tests live in the SAME package, so a
# missing feature makes the package fail to build and neither set can run.
go test -v -count=1 -timeout 900s ./upstream/ 2>&1
