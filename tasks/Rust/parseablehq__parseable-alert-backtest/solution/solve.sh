#!/bin/bash
# Oracle: apply the gold patch (production code only) so the verifier scores reward 1.0.
set -e
git -C /app apply --whitespace=nowarn "$(dirname "$0")/patch.diff"
echo "gold applied to /app; run tests/test.sh (expect reward 1.0)."
