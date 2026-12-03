# Harbor environment for pallets__click-0058-parley.
#
# Harbor builds this file itself -- task.toml names no docker_image -- so the
# task needs no prebuilt local image. pallets/click has no runtime
# dependencies and only pytest to test with, so the build is a clone and one
# pip install.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# curl/bash/node/npm/procps are required for the coding agent to install itself.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
         git curl ca-certificates bash procps nodejs npm \
    && rm -rf /var/lib/apt/lists/*

ARG BASE_COMMIT=2247b35ea1c47c727d7a06e51fa280e12a863ff6

RUN git clone --quiet https://github.com/pallets/click.git /app \
    && git -C /app checkout --quiet --detach "$BASE_COMMIT" \
    && test "$(git -C /app rev-parse HEAD)" = "$BASE_COMMIT" \
    && rm -rf /app/.git \
    && git -C /app init --quiet \
    && git -C /app config user.email bench@local \
    && git -C /app config user.name bench \
    && git -C /app config core.autocrlf false \
    && git -C /app add -A \
    && git -C /app commit --quiet -m "base state" \
    && git config --global --add safe.directory /app

WORKDIR /app

RUN pip install -e . "pytest>=8" \
    && python -c "import click; print('import check ok')"

# The graded tests import the checkout rather than an installed copy.
ENV PYTHONPATH=/app/src

CMD ["/bin/bash"]
