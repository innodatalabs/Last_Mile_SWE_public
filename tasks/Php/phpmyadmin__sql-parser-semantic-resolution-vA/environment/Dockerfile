# Harbor environment for php task on phpmyadmin/sql-parser @ 75397801ef687ef6b850e907a40c60b9d6b755db.
# Tests/solution are copied in by Harbor at run time; not baked here.
FROM php:8.3-cli-bookworm

ENV COMPOSER_ALLOW_SUPERUSER=1 COMPOSER_NO_INTERACTION=1 DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates python3 python-is-python3 patch && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y --no-install-recommends unzip zip libzip-dev libicu-dev libonig-dev libxml2-dev libsqlite3-dev libpng-dev libjpeg-dev libfreetype6-dev && docker-php-ext-install -j"$(nproc)" intl zip pdo_sqlite mbstring bcmath && rm -rf /var/lib/apt/lists/*
RUN printf 'memory_limit=-1\n' > /usr/local/etc/php/conf.d/zz-harbor.ini
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer

# Self-contained: source materialized from the shipped git bundle.
WORKDIR /app
RUN git init -q /app
COPY base_repo.bundle /tmp/repo.bundle
RUN ref=$(git bundle list-heads /tmp/repo.bundle | awk '{print $2; exit}') \
 && git -C /app fetch -q /tmp/repo.bundle "$ref":base \
 && (git -C /app checkout -q 75397801ef687ef6b850e907a40c60b9d6b755db 2>/dev/null || git -C /app checkout -q base) \
 && rm /tmp/repo.bundle

WORKDIR /app
RUN composer install --no-interaction --no-progress --prefer-dist 2>/dev/null || composer update --no-interaction --no-progress 2>/dev/null || true

WORKDIR /app
CMD ["/bin/bash"]
