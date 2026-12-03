#!/bin/bash
# Reference solution: applies the gold patch to /app.
set -euo pipefail
git -C /app apply --whitespace=nowarn "$(dirname "$0")/patch.diff"
