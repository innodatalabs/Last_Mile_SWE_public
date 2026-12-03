# Harbor environment, self-contained: built from this directory (no prebuilt/local image needed).
# cberner/redb at 9ac19280d3544b8e029dadcf47d80401ae987d25: redb-base.bundle next to this file holds branch bench-base = that commit with its complete
# history (verified below by commit id). The toolchain is the one the repository pins (rust-toolchain: 1.90). All crates
# are fetched and the test targets pre-built at image build time, so trials run offline.
FROM rust:1.90-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends git python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY redb-base.bundle /tmp/redb-base.bundle
RUN git clone --quiet --no-checkout /tmp/redb-base.bundle /app \
    && git -C /app checkout --quiet 9ac19280d3544b8e029dadcf47d80401ae987d25 \
    && test "$(git -C /app rev-parse HEAD)" = "9ac19280d3544b8e029dadcf47d80401ae987d25" \
    && rm -f /tmp/redb-base.bundle
WORKDIR /app
RUN git config --global user.email bench@localhost \
    && git config --global user.name bench \
    && git config --global --add safe.directory '*'

ENV CARGO_BUILD_JOBS=2
# The base commit's Cargo.lock is slightly out of date for its own workspace, so --locked refuses; resolving it
# (crates.io, image build time only) updates Cargo.lock in the working tree, without a commit
RUN cargo fetch --locked || cargo fetch
RUN bash -c 'set -o pipefail; cargo test -p redb@4.4.0 --no-run 2>&1 | tail -3'

# /etc/profile resets PATH for login shells; keep cargo on it (tests/run_script.sh also guards this).
RUN printf '%s\n' 'export PATH="/usr/local/cargo/bin:$PATH"' > /etc/profile.d/10-rust.sh

ENV CARGO_NET_OFFLINE=true
CMD ["/bin/bash"]
