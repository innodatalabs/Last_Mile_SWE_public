# Harbor environment for risingwavelabs/risingwave.
# Self-contained: Harbor builds this file, task.toml pins no docker_image.
FROM rust:1-bookworm

ARG BASE_COMMIT=204e26366a72c199153b6164df4313892d5632fe

# nodejs, npm, procps and curl are for the claude-code agent, whose setup step installs
# them inside the task container; pre-installed, apt resolves them from the dpkg status file.
# lld: the repository's .cargo/config.toml links with -fuse-ld=lld on Linux.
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
      git ca-certificates pkg-config build-essential libssl-dev cmake protobuf-compiler lld clang libclang-dev \
      curl nodejs npm procps python3 jq \
 && rm -rf /var/lib/apt/lists/*

# A login shell re-reads /etc/profile and drops the cargo directory the base image puts on PATH.
RUN printf 'export PATH=/usr/local/cargo/bin:$PATH\n' > /etc/profile.d/rust.sh

# RUSTFLAGS is deliberately NOT set: it would replace the target rustflags the repository's
# .cargo/config.toml needs (lld, avx2, --cfg tokio_unstable, -Zhigher-ranked-assumptions).
ENV CARGO_PROFILE_DEV_DEBUG=0
ENV CARGO_PROFILE_TEST_DEBUG=0
ENV CARGO_BUILD_JOBS=2
ENV CARGO_NET_GIT_FETCH_WITH_CLI=true
ENV CARGO_NET_RETRY=10
ENV CARGO_TERM_COLOR=never

# Only the base commit, by SHA, at depth 1: nothing later than the base state is reachable.
RUN git init -q /app \
 && git -C /app remote add origin https://github.com/risingwavelabs/risingwave.git \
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
# The toolchain the repository pins in rust-toolchain (a nightly), with rustfmt, as the default.
RUN for a in 1 2 3 4 5; do rustup toolchain install --profile minimal && break; echo "toolchain retry $a"; sleep 20; done \
 && rustup component add rustfmt \
 && rustup default "$(sed -n 's/^channel = "\(.*\)"/\1/p' rust-toolchain)" \
 && rustc -V && cargo -V

# Warm the crates under test (this image serves several rows): resolving the workspace fetches its
# git dependencies, then each crate's pass-to-pass suite compiling and passing here proves the
# environment builds. Everything they need is then in CARGO_HOME, so every later build runs --offline.
# The build fails if the warm-up fails; only the tail of its log is kept in the build output.
RUN ( for a in 1 2 3 4; do cargo test --locked -p risingwave_common_metrics -p rw_resource_util -p risingwave_sqlparser --lib --no-run && break; echo "warm retry $a"; sleep 20; done \
      && cargo test --offline -p risingwave_common_metrics --lib \
      && cargo test --offline -p rw_resource_util --lib \
      && cargo test --offline -p risingwave_sqlparser --lib ) > /tmp/warm.log 2>&1; s=$?; grep 'test result' /tmp/warm.log; tail -n 5 /tmp/warm.log; rm -f /tmp/warm.log; exit $s

CMD ["/bin/bash"]
