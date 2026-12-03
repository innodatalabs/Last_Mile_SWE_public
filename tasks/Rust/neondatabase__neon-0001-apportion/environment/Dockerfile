# Harbor environment for neondatabase__neon-0001-apportion.
# Self-contained: Harbor builds this file, there is no prebuilt-image pin.
#
# `task.toml` deliberately carries NO `docker_image`. A pin naming a tag only
# the authoring host ever had makes a trial die ~7 s in with a bare RuntimeError
# (`pull access denied`) before the agent starts, and in harbor 0.23.0 a pin
# WINS over this file, so a stale pin is fatal rather than merely redundant.
#
# The graded crate is `remote_storage`, which pulls the AWS, Azure and GCS SDKs:
# ~300 MB of crates and ~2 GB of build output. That is all warmed here, so a
# trial only ever recompiles `remote_storage` itself and its two test binaries.
FROM rust:1.88-bookworm

# The repository pins 1.88.0 in rust-toolchain.toml; the base image already is
# that toolchain, so rustup resolves the pin without reaching for the network.
ARG BASE_COMMIT=fa504217c61bbcaf5c512d75830564541f917f8f

# nodejs, npm, procps and curl are for the claude-code agent, whose setup step
# apt-installs them INSIDE the task container. Under a restricted network that
# cannot reach deb.debian.org and every trial dies in setup with
# `E: Unable to locate package nodejs` before the agent starts. Pre-installed,
# apt resolves them from the dpkg status file instead.
# A PARTIAL `apt-get update` is the dangerous failure on a flaky link: apt exits
# 0 when an index file fails to download, and the half-updated index then
# resolves mismatched versions, with an error that blames the package list
# rather than the download. So: retry the update until no source failed, and
# fail the build loudly if one still has.
RUN set -eu; \
    printf 'Acquire::Retries "8";\nAcquire::http::Timeout "60";\nAcquire::https::Timeout "60";\n' \
      > /etc/apt/apt.conf.d/99-retries; \
    for i in 1 2 3 4 5; do \
      apt-get update 2>&1 | tee /tmp/apt-update.log; \
      grep -q '^W: Failed to fetch' /tmp/apt-update.log || break; \
      echo "apt index incomplete (attempt $i of 5); retrying"; sleep 20; \
    done; \
    if grep -q '^W: Failed to fetch' /tmp/apt-update.log; then \
      echo "FATAL: apt index still incomplete after 5 attempts"; exit 1; \
    fi; \
    rm -f /tmp/apt-update.log
RUN apt-get install -y --no-install-recommends \
      git ca-certificates pkg-config build-essential libssl-dev \
      curl nodejs npm procps python3 \
 && rm -rf /var/lib/apt/lists/*

ENV CARGO_PROFILE_DEV_DEBUG=0
ENV CARGO_PROFILE_TEST_DEBUG=0
ENV CARGO_BUILD_JOBS=2
ENV CARGO_NET_GIT_FETCH_WITH_CLI=true
ENV CARGO_NET_RETRY=10
ENV CARGO_TERM_COLOR=never

# Fetch only the base commit: no history, no other refs, so nothing later than
# the base state is reachable from inside the image. GitHub serves fetch-by-sha,
# so this keeps the no-future-commit guarantee without shipping a bundle.
# `--no-recurse-submodules` matters here: neon carries the PostgreSQL forks as
# submodules and nothing in the graded crate needs them.
RUN git init -q /app \
 && git -C /app remote add origin https://github.com/neondatabase/neon.git \
 && git -C /app config http.version HTTP/1.1 \
 && git -C /app config http.postBuffer 524288000 \
 && git -C /app config http.lowSpeedLimit 1000 \
 && git -C /app config http.lowSpeedTime 60 \
 && for attempt in 1 2 3 4 5 6 7 8; do \
      git -C /app fetch --depth 1 --no-tags --no-recurse-submodules \
        origin ${BASE_COMMIT} && break; \
      echo "fetch attempt ${attempt} failed; retrying"; sleep 20; \
    done \
 && git -C /app checkout -q --detach FETCH_HEAD \
 && test "$(git -C /app rev-parse HEAD)" = "${BASE_COMMIT}" \
 && git -C /app remote remove origin \
 && git config --system --add safe.directory /app

# Download the dependency graph in its own layer: a build that dies partway then
# does not re-download it on the retry.
WORKDIR /app
RUN for attempt in 1 2 3 4 5 6; do \
      cargo fetch --locked && break; \
      echo "cargo fetch attempt ${attempt} failed; retrying"; sleep 20; \
    done \
 && cargo fetch --locked

# Warm the graded crate. `--lib` is the pass-to-pass suite; compiling it here is
# also the proof that the environment builds, since a build that succeeds cannot
# hide a broken toolchain or a missing system library.
RUN cargo test --offline --no-run -p remote_storage --lib 2>&1 | tail -5

WORKDIR /app
CMD ["/bin/bash"]
