FROM python:3.11-slim-bookworm

ARG BASE_COMMIT=f08a54ab3a8e4e16045c84379cf26eb4fa83d4b2
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        git curl ca-certificates bash procps build-essential \
        nodejs npm \
    && rm -rf /var/lib/apt/lists/*

RUN git init -q /app && cd /app \
    && git remote add origin https://github.com/taskiq-python/taskiq.git \
    && git fetch -q --depth 1 origin ${BASE_COMMIT} \
    && git checkout -q FETCH_HEAD \
    && git config --global user.email "task@example.invalid" \
    && git config --global user.name "task" \
    && git config --global --add safe.directory '*'

WORKDIR /app
# Dependencies come from the repo's own uv.lock (frozen, exported for Python 3.11).
# The shallow clone has no tags, so versioningit cannot resolve a version: pin it for
# the editable install only, then restore pyproject.toml so the tree is clean at base.
RUN pip install uv==0.9.5 \
    && uv export --frozen --all-extras --group dev --no-emit-project --no-hashes \
         --python 3.11 -o /tmp/requirements.lock.txt \
    && pip install -r /tmp/requirements.lock.txt \
    && sed -i 's/^dynamic = \["version"\]/version = "0.0.0"/' pyproject.toml \
    && pip install --no-deps -e . \
    && git checkout -- pyproject.toml \
    && test -z "$(git status --porcelain)"

ENV BASE_COMMIT=${BASE_COMMIT}
CMD ["bash"]
