#!/bin/bash
set -e
# OracleAgent reference solution: applies the gold source patch.
cd /app
git apply -v /solution/patch.diff || git apply -v --3way /solution/patch.diff
echo "gold patch applied"
