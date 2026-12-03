FROM python:3.12-slim-bookworm

ARG BASE_COMMIT=bd42b38f3627e6bca7274fb4d9af2e105f75da7c

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl bash git nodejs npm procps ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/pytransitions/transitions.git /app \
 && cd /app \
 && git checkout ${BASE_COMMIT} \
 && git config --global --add safe.directory '*'

WORKDIR /app

RUN pip install --no-cache-dir -e . six pytest==8.3.5 mock dill

ENV PYTHONDONTWRITEBYTECODE=1
CMD ["sleep", "infinity"]
