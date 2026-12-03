#!/bin/bash
# Harbor run_script for monicahq__monica-1001 (merging duplicate contacts, and reverting a merge).
#
# Invoked by grade.py as: bash run_script.sh  with cwd = /app.
# Rebuilds the SQLite test database from the current migrations (a solution may add its own), then runs
# the repository's whole PHPUnit suite and writes the JUnit log to /tmp/junit.xml for parser.py.

set -uo pipefail

cd /app || exit 1

if [ ! -x vendor/bin/phpunit ]; then
    echo "run_script: vendor/bin/phpunit missing, attempting composer install" >&2
    composer install --no-interaction --no-progress --no-scripts >&2 || \
        echo "run_script: composer install failed; continuing so the parser reports the truth" >&2
fi

# A solution may have added classes; regenerating the autoloader is harmless otherwise.
composer dump-autoload -q >&2 || true

[ -f .env ] || cp .env.example .env

# The tests use DatabaseTransactions against a migrated SQLite file: start from an empty file so the
# schema is exactly what the current migrations produce.
rm -f database/database-test.sqlite
touch database/database-test.sqlite
if ! php artisan migrate --database=testing --env=testing --force -q >&2; then
    echo "run_script: migrations failed" >&2
fi

php artisan config:clear -q >&2 || true
php artisan route:clear -q >&2 || true

rm -f /tmp/junit.xml

php -d memory_limit=-1 vendor/bin/phpunit --no-coverage --do-not-cache-result --log-junit /tmp/junit.xml
status=$?

echo "run_script: phpunit exited ${status}" >&2

if [ ! -s /tmp/junit.xml ]; then
    echo "run_script: no JUnit log was produced at /tmp/junit.xml" >&2
fi

exit 0
