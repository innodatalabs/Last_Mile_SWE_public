# Self-contained Harbor environment for the dulwich `git remote` management task.
# Clones jelmer/dulwich @ 8cc592d29692cb607dbcd74d59e1db75a9846b0a (the feature is absent here),
# installs it in editable mode (pure-Python path; the optional Rust extension is skipped) and
# removes every upstream ref so later commits are not reachable from the image (the verifier
# needs only the .git directory at the base commit to apply the held-out test patch).
FROM python:3.12-slim
ENV DEBIAN_FRONTEND=noninteractive PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git \
    && rm -rf /var/lib/apt/lists/*
# Clone and pin to the base commit. Deliberately no `|| true` here: a failed clone or checkout must fail the build.
RUN git clone https://github.com/jelmer/dulwich.git /app \
    && git -C /app checkout --detach 8cc592d29692cb607dbcd74d59e1db75a9846b0a
# Drop every ref (branches, tags, remote-tracking refs) and all unreachable objects, so the future
# history of the project cannot be read from inside the image. HEAD stays detached at the base commit.
RUN cd /app \
    && git remote remove origin \
    && git for-each-ref --format='%(refname)' | xargs -r -n1 git update-ref -d \
    && git reflog expire --expire=now --all \
    && git gc --prune=now \
    && test "$(git rev-parse HEAD)" = "8cc592d29692cb607dbcd74d59e1db75a9846b0a"
WORKDIR /app
RUN pip install --no-cache-dir "urllib3==2.8.0" -e /app
# /logs is where the verifier writes reward.json (the container runs as root).
RUN mkdir -p /logs
CMD ["/bin/bash"]
