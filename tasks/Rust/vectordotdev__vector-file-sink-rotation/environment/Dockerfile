# Harbor environment, self-contained: built by Harbor from this directory (no prebuilt/local image needed).
# Recipe = the task 6 image recipe (dockerfiles/vecbuild.Dockerfile + dockerfiles/task_env.Dockerfile), merged:
# vectordotdev/vector at 5ea3b63dad291d4f912755245c8f52db2c2d02f8 (base snapshot = vector-base.bundle next to this file,
# commit 1f041a3 "base 5ea3b63dad", tree = upstream 5ea3b63's tree, LF line endings), toolchain 1.96.1 (pinned by the
# repo's rust-toolchain.toml), all crates fetched, warm lib-test build. Network is used at build time only; the task
# runs offline.
# LICENSE NOTE: vectordotdev/vector is MPL-2.0 (copyleft). This feature is authored for benchmarking on a public copyleft repo; it is NOT a 'private' feature in the derivative-work sense.

FROM rust:1.96.1-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends protobuf-compiler cmake clang libclang-dev libssl-dev pkg-config libsasl2-dev && rm -rf /var/lib/apt/lists/*
ENV CARGO_TARGET_DIR=/target CARGO_INCREMENTAL=1
RUN rustup toolchain install 1.95 --profile minimal --component clippy,rustfmt

ENV CARGO_BUILD_JOBS=2
COPY vector-base.bundle /tmp/vector-base.bundle
RUN git clone --quiet --no-checkout /tmp/vector-base.bundle /tmp/src \
 && mkdir -p /app && git -C /tmp/src -c core.autocrlf=false archive master | tar -x -C /app \
 && rm -rf /tmp/src /tmp/vector-base.bundle
WORKDIR /app
RUN git config --global user.email bench@localhost \
 && git config --global user.name bench \
 && git config --global --add safe.directory /app \
 && git init -q && git add -A && git commit -qm "base 5ea3b63dad" \
 && git log --oneline -1

# All crates are fetched at image build time: the agent and verifier phases need no network.
RUN cargo fetch --locked

# Warm build of the lib unit-test target for the task's feature set, so the first build in a trial is incremental.
RUN bash -c 'set -o pipefail; cargo test --lib --no-default-features --features sinks-file --no-run 2>&1 | tail -3'

ENV CARGO_NET_OFFLINE=true
CMD ["/bin/bash"]
