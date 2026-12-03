FROM python:3.12.14-slim-bookworm

ARG BASE_COMMIT=e9162533c2dc85426dadf294f44eb4177883da7c

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl bash git nodejs npm procps ca-certificates sqlite3 \
 && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/cylc/cylc-flow.git /app \
 && cd /app \
 && git checkout ${BASE_COMMIT} \
 && git config --global --add safe.directory '*'

WORKDIR /app

COPY requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock \
 && pip install --no-cache-dir --no-deps -e . \
 && git status --short

ENV PYTHONDONTWRITEBYTECODE=1
CMD ["sleep", "infinity"]
