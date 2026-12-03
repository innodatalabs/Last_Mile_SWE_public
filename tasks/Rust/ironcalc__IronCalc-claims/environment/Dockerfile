# Harbor environment for ironcalc__IronCalc-claims.
# Self-contained: Harbor builds this file, task.toml pins no docker_image.
FROM rust:1-bookworm

ARG BASE_COMMIT=77237187c8fe1c78503a6a8da35854be5a761691

# nodejs, npm, procps and curl are for the claude-code agent, whose setup step installs
# them inside the task container; pre-installed, apt resolves them from the dpkg status file.
# apt-get update exits 0 on a partial index, so retry until no source failed.
RUN set -eu; \
    printf 'Acquire::Retries "8";\nAcquire::http::Timeout "60";\nAcquire::https::Timeout "60";\n' \
      > /etc/apt/apt.conf.d/99-retries; \
    for i in 1 2 3 4 5; do \
      apt-get update 2>&1 | tee /tmp/apt-update.log; \
      grep -q '^W: Failed to fetch' /tmp/apt-update.log || break; \
      echo "apt index incomplete (attempt $i of 5); retrying"; sleep 20; \
    done; \
    if grep -q '^W: Failed to fetch' /tmp/apt-update.log; then echo "FATAL: apt index incomplete"; exit 1; fi; \
    rm -f /tmp/apt-update.log
RUN apt-get install -y --no-install-recommends \
      git ca-certificates pkg-config build-essential libssl-dev cmake  \
      curl nodejs npm procps python3 jq \
 && rm -rf /var/lib/apt/lists/*

# A login shell re-reads /etc/profile and drops the cargo directory the base image puts on PATH.
RUN printf 'export PATH=/usr/local/cargo/bin:$PATH\n' > /etc/profile.d/rust.sh

ENV CARGO_PROFILE_DEV_DEBUG=0
ENV CARGO_PROFILE_TEST_DEBUG=0
ENV CARGO_BUILD_JOBS=2
ENV CARGO_NET_GIT_FETCH_WITH_CLI=true
ENV CARGO_NET_RETRY=10
ENV CARGO_TERM_COLOR=never

# Only the base commit, by SHA, at depth 1: nothing later than the base state is reachable.
RUN git init -q /app \
 && git -C /app remote add origin https://github.com/ironcalc/IronCalc.git \
 && git -C /app config http.version HTTP/1.1 \
 && for attempt in 1 2 3 4 5 6 7 8; do \
      git -C /app fetch --depth 1 --no-tags --no-recurse-submodules origin ${BASE_COMMIT} && break; \
      echo "fetch attempt ${attempt} failed; retrying"; sleep 20; \
    done \
 && git -C /app checkout -q --detach FETCH_HEAD \
 && test "$(git -C /app rev-parse HEAD)" = "${BASE_COMMIT}" \
 && git -C /app remote remove origin \
 && git config --system --add safe.directory /app \
 && git config --system user.email "env@example.invalid" && git config --system user.name "env"

WORKDIR /app
# The repository ships no Cargo.lock: resolve the graph once, here, and commit it to the base
# state so every trial and the verifier build exactly the same versions offline.
RUN if [ ! -f Cargo.lock ]; then \
      for a in 1 2 3 4 5; do cargo generate-lockfile && break; sleep 20; done; \
      git add -f Cargo.lock && git commit -q -m "environment: pin the dependency graph (Cargo.lock)"; \
    fi \
 && for a in 1 2 3 4 5 6; do cargo fetch --locked && break; echo "fetch retry $a"; sleep 20; done \
 && cargo fetch --locked

# Warm the crate under test: the pass-to-pass suite compiling here proves the environment builds.
RUN cargo test --offline -p ironcalc_base --lib --no-run 2>&1 | tail -5

CMD ["/bin/bash"]
