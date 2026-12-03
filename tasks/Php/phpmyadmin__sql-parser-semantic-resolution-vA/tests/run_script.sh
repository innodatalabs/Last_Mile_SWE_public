#!/bin/bash
set -u
mkdir -p /logs/verifier/reports
rm -f /logs/verifier/reports/*.xml
cd "${TASK_WORKDIR:-/app}"
./vendor/bin/phpunit --no-coverage --log-junit /logs/verifier/reports/$(date +%s%N).xml || true
