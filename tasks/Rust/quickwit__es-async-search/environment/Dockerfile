# Self-contained. Harbor builds this only when [environment] docker_image is unset.
FROM rust:1.96-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
        git pkg-config libssl-dev cmake protobuf-compiler ca-certificates \
        clang llvm curl bash procps \
    && rm -rf /var/lib/apt/lists/*

ARG REPO_URL=https://github.com/quickwit-oss/quickwit.git
ARG BASE_COMMIT=d140cfc4bbcc37b73354a9d0e4f4b1a44639bb04
RUN git clone "$REPO_URL" /app \
    && git -C /app checkout --detach "$BASE_COMMIT" \
    && git config --global --add safe.directory /app
WORKDIR /app

# The held-out suite starts a real Quickwit cluster in-process, so the test binaries are part of
# the environment rather than an optional extra. Built here so the grading run does not pay for
# it. The cargo workspace is one level below the repository root.
RUN cd quickwit && cargo test --no-run -p quickwit-integration-tests -p quickwit-serve

ENV CARGO_NET_OFFLINE=true
CMD ["/bin/bash"]
