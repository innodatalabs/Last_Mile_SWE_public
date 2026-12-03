#!/bin/bash
# Harbor run_script for roundcube__roundcubemail-1002 (remove attachments from stored messages).
#
# Invoked by grade.py as: bash run_script.sh  with cwd = /app.
# Runs Roundcube's whole unit suite (tests/phpunit.xml) and writes the JUnit log to /tmp/junit.xml.

set -uo pipefail

cd /app || exit 1

[ -f config/config-test.inc.php ] || cp .ci/config-test.inc.php config/config-test.inc.php

# The attachment removal tests use the image's Dovecot server. Whatever happened to it during the
# attempt, grade against the shipped configuration and empty mailboxes.
if command -v doveadm >/dev/null 2>&1; then
    doveadm stop >/dev/null 2>&1 || true
fi
pkill -x dovecot >/dev/null 2>&1 || true
sleep 1
cp "$(dirname "$0")/dovecot.conf" /etc/dovecot/dovecot.conf
rm -rf /var/mail/* /var/run/dovecot/master.pid 2>/dev/null
mkdir -p /var/mail && chown vmail:vmail /var/mail
dovecot > /tmp/dovecot-start.log 2>&1 < /dev/null || cat /tmp/dovecot-start.log >&2

# A solution may have added classes; the tests directory is autoloaded through a classmap.
composer dump-autoload -q >&2 || true

# The unit tests (re)create their SQLite database; start from a clean file.
rm -f /tmp/roundcube-test-sqlite.db

rm -f /tmp/junit.xml

php -d memory_limit=-1 vendor/bin/phpunit -c tests/phpunit.xml --no-coverage --do-not-cache-result --log-junit /tmp/junit.xml
status=$?

echo "run_script: phpunit exited ${status}" >&2

if [ ! -s /tmp/junit.xml ]; then
    echo "run_script: no JUnit log was produced at /tmp/junit.xml" >&2
fi

exit 0
