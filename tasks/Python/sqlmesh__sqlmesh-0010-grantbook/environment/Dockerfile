FROM python:3.12-bookworm

ARG BASE_COMMIT=f180e03f817ff2bfa05ef082150eb57afb3a21c1

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl bash git nodejs npm procps ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/SQLMesh/sqlmesh.git /app \
 && cd /app \
 && git checkout ${BASE_COMMIT} \
 && git config --global --add safe.directory '*'

WORKDIR /app

# Every dependency pinned to the version the task was measured with.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# SQLMesh itself, editable, with the bigquery extra (the sushi example project declares a
# bigquery gateway) and the example custom materializations the sushi fixtures need.
RUN SETUPTOOLS_SCM_PRETEND_VERSION=0.236.4 pip install --no-cache-dir --no-deps -e ".[bigquery]" \
 && pip install --no-cache-dir --no-deps ./examples/custom_materializations \
 && pip check

# Claude Code for the agent, pinned to the version the task was measured with. Installed from the
# npm registry so the agent's setup does not need downloads.claude.ai (Harbor skips its own
# install when `claude` is already on PATH). Not used by the task or its tests.
RUN npm install -g @anthropic-ai/claude-code@2.1.302 && claude --version

ENV PYTHONDONTWRITEBYTECODE=1
CMD ["sleep", "infinity"]
