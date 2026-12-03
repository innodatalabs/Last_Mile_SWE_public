# Environment for parseablehq__parseable-alert-backtest

`Dockerfile` builds a self-contained image: parseablehq/parseable at `0f35674f2b9d106dd7aea40df4eedc77623f910b` restored at `/app` from
`parseable-base.bundle` (branch `bench-base`, complete history, HEAD verified by commit id), Rust 1.96, all crates
fetched and the test targets pre-built. The base `Cargo.lock` is resolved at image build time (it is out of date for
its manifest). The web console that the build script downloads is fetched once (checksum-verified) and served to every
build profile through `LOCAL_ASSETS_PATH`, so builds work offline (side effect: `/about` reports the UI version as
`development`). The image build uses the network; trials run offline.
Resources: 4 CPUs, 8 GiB.
