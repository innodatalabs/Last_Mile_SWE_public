# Task environment for roundcube__roundcubemail-1002 (remove attachments from stored messages).
#
#   docker build -t eval-roundcube-c44-agent:local -f Dockerfile .
#
# Roundcube's unit suite (tests/phpunit.xml) runs against an SQLite database file. The attachment
# removal tests also need an IMAP server: Dovecot is installed and configured here (127.0.0.1:143,
# any user name, password "pass", 2 MB quota per user); the tests start it when it is not running.
FROM php:8.4-cli-bookworm

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        git unzip locales libicu-dev libzip-dev libpng-dev libjpeg-dev libfreetype6-dev libsqlite3-dev python3 procps \
        dovecot-imapd \
    && docker-php-ext-configure gd --with-jpeg --with-freetype \
    && docker-php-ext-install -j"$(nproc)" intl zip gd exif \
    && rm -rf /var/lib/apt/lists/* \
    && printf 'en_US.UTF-8 UTF-8\nen_US ISO-8859-1\n' > /etc/locale.gen && locale-gen

RUN echo 'memory_limit=-1' > /usr/local/etc/php/conf.d/zz-roundcube.ini \
    && echo 'date.timezone=UTC' >> /usr/local/etc/php/conf.d/zz-roundcube.ini

# Dovecot: mailboxes in /var/mail/<user>, owned by vmail
RUN (getent passwd vmail || useradd -r -U -d /var/mail vmail) && mkdir -p /var/mail && chown vmail:vmail /var/mail
COPY dovecot.conf /etc/dovecot/dovecot.conf

COPY --from=composer:2 /usr/bin/composer /usr/bin/composer

ARG REPO=https://github.com/roundcube/roundcubemail.git
ARG BASE_COMMIT=2659b57f85a8c9a77a7db5d17e89c57bea64f0e8

WORKDIR /app

RUN git config --system --add safe.directory '*' \
 && git init -q . \
 && git config core.eol lf \
 && git config core.autocrlf false \
 && git remote add origin "$REPO" \
 && git fetch -q --depth 1 origin "$BASE_COMMIT" \
 && git checkout -q FETCH_HEAD

# config/* is git-ignored, so the test configuration does not show up in a solver's diff.
RUN composer install --no-interaction --no-progress \
 && cp .ci/config-test.inc.php config/config-test.inc.php \
 && test -x vendor/bin/phpunit

CMD ["bash", "-c", "cd /app && vendor/bin/phpunit -c tests/phpunit.xml --no-coverage"]
