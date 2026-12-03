# Harbor environment, self-contained: built from this directory (no prebuilt/local image needed).
# parseablehq/parseable at 0f35674f2b9d106dd7aea40df4eedc77623f910b: parseable-base.bundle next to this file holds
# branch bench-base = that commit with its complete history (verified below by commit id). The build script downloads
# the web console once at image build time and caches it in the target directory (checksum-verified), and all crates
# are fetched and the test targets pre-built, so trials run offline.
FROM rust:1.96-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends git python3 ca-certificates pkg-config \
        libssl-dev protobuf-compiler build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY parseable-base.bundle /tmp/parseable-base.bundle
RUN git clone --quiet --no-checkout /tmp/parseable-base.bundle /app \
    && git -C /app checkout --quiet 0f35674f2b9d106dd7aea40df4eedc77623f910b \
    && test "$(git -C /app rev-parse HEAD)" = "0f35674f2b9d106dd7aea40df4eedc77623f910b" \
    && rm -f /tmp/parseable-base.bundle
WORKDIR /app
RUN git config --global user.email bench@localhost \
    && git config --global user.name bench \
    && git config --global --add safe.directory '*'

ENV CARGO_BUILD_JOBS=2
# The base commit's Cargo.lock is slightly out of date for its own manifest, so --locked refuses; resolving it
# (crates.io, image build time only) updates Cargo.lock in the working tree, without a commit
RUN cargo fetch --locked || cargo fetch
RUN bash -c 'set -o pipefail; cargo test --no-run 2>&1 | tail -3'

# Keep the downloaded web console and point the build script at it, so that every build profile (not only the
# pre-built test profile) builds offline.
RUN ui="$(ls -d target/debug/build/parseable-*/out/ui | head -1)" && test -d "$ui/dist" && cp -r "$ui/dist" /opt/parseable-ui
ENV LOCAL_ASSETS_PATH=/opt/parseable-ui

# /etc/profile resets PATH for login shells; keep cargo on it (tests/run_script.sh also guards this).
RUN printf '%s\n' 'export PATH="/usr/local/cargo/bin:$PATH"' > /etc/profile.d/10-rust.sh

ENV CARGO_NET_OFFLINE=true
CMD ["/bin/bash"]
