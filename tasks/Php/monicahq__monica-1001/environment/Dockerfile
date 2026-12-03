# Evaluation image for monicahq__monica-1001 (merging duplicate contacts, and reverting a merge).
#
#   docker build -t eval-monica-c42:local -f Dockerfile .
#
# monica's test suite runs on SQLite (the `testing` connection, database/database-test.sqlite), so the
# image needs no database server and no network at test time.
FROM php:8.4-cli-bookworm

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        git unzip libicu-dev libzip-dev libgmp-dev libsqlite3-dev python3 procps \
    && docker-php-ext-install -j"$(nproc)" intl zip gmp bcmath pcntl \
    && rm -rf /var/lib/apt/lists/*

RUN echo 'memory_limit=-1' > /usr/local/etc/php/conf.d/zz-monica.ini \
    && echo 'date.timezone=UTC' >> /usr/local/etc/php/conf.d/zz-monica.ini

COPY --from=composer:2 /usr/bin/composer /usr/bin/composer

ARG REPO=https://github.com/monicahq/monica.git
ARG BASE_COMMIT=6e6ec217457e946e330ba7cd3b28107f4332c7b1

WORKDIR /app

RUN git config --system --add safe.directory '*' \
 && git init -q . \
 && git config core.eol lf \
 && git config core.autocrlf false \
 && git remote add origin "$REPO" \
 && git fetch -q --depth 1 origin "$BASE_COMMIT" \
 && git checkout -q FETCH_HEAD

# .env and the SQLite test database are git-ignored, so neither shows up in a solver's diff.
RUN composer install --no-interaction --no-progress --no-scripts \
 && cp .env.example .env \
 && touch database/database-test.sqlite \
 && php artisan migrate --database=testing --env=testing --force -q \
 && test -x vendor/bin/phpunit

CMD ["bash", "-c", "cd /app && vendor/bin/phpunit --no-coverage"]
