# Evaluation environment for phpDocumentor__guides-1001 (Harbor task).
#
# Self-contained: built from this file alone, no build context and no local image. It uses only
# classic-builder syntax (no heredocs, no RUN --mount), so plain `docker build` and BuildKit both work.
#
#   docker build -t eval-guides-1001:local -f Dockerfile .
#
# Repository: phpDocumentor/guides at base commit 898c28889c339be23d048cf596b25d8aa3c00e38,
# dependencies from the repository's own composer.lock.
FROM php:8.4-cli

ENV DEBIAN_FRONTEND=noninteractive

# git/unzip/libzip-dev: composer + the zip extension. python3: the Harbor verifier (tests/grade.py,
# tests/parser.py) is Python and php:8.4-cli ships none. procps/curl/ca-certificates: agent tooling
# (ps, downloads) that Harbor's claude-code agent setup otherwise installs during every rollout.
RUN apt-get update \
 && apt-get install -y --no-install-recommends git unzip libzip-dev python3 procps curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN docker-php-ext-install -j"$(nproc)" zip pcntl

COPY --from=composer:2 /usr/bin/composer /usr/bin/composer

ARG REPO=https://github.com/phpDocumentor/guides.git
ARG BASE_COMMIT=898c28889c339be23d048cf596b25d8aa3c00e38

RUN git config --system --add safe.directory '*'

WORKDIR /app

RUN git init -q . \
 && git config core.eol lf \
 && git config core.autocrlf false \
 && git remote add origin "$REPO" \
 && git fetch -q --depth 1 origin "$BASE_COMMIT" \
 && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "$BASE_COMMIT"

# phpdocumentor/dev-server (the live-reload "serve" command, a path package of this monorepo)
# requires ext-inotify; nothing in the test suite uses it.
RUN composer install --no-interaction --no-progress --no-scripts --ignore-platform-req=ext-inotify \
 && test -x vendor/bin/phpunit

CMD ["/bin/bash"]
