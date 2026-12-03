#!/bin/bash
# Harbor run_script for phpDocumentor__guides-1001 (numbered sections, figures, tables, code
# blocks and equations).
#
# Invoked by grade.py as: bash run_script.sh  with cwd = /app.
# Writes a JUnit log which parser.py reads.

set -uo pipefail

cd /app || exit 1

if [ ! -x vendor/bin/phpunit ]; then
    echo "run_script: vendor/bin/phpunit missing, attempting composer install" >&2
    composer install --no-interaction --no-progress --no-scripts --ignore-platform-req=ext-inotify >&2 || \
        echo "run_script: composer install failed; continuing so the parser reports the truth" >&2
fi

# A solver may have added classes outside the PSR-4 roots composer already maps; regenerating the
# autoloader is harmless otherwise.
composer dump-autoload -q >&2 || true

JUNIT=/tmp/junit.xml
rm -f "$JUNIT"

# The WHOLE suite runs: pass_to_pass covers identifiers spread across the repository, so a narrowed
# run would report every untouched P2P test as missing. The order is pinned and the result cache
# switched off so that a graded run is repeatable.
php -d memory_limit=2G vendor/bin/phpunit --no-coverage \
    --order-by=default --do-not-cache-result --log-junit "$JUNIT"
status=$?

echo "run_script: phpunit exited ${status}" >&2

if [ ! -s "$JUNIT" ]; then
    echo "run_script: no JUnit log was produced at ${JUNIT}" >&2
fi

exit 0
