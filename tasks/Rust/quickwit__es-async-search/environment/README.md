# Environment

`rust:1.96-bookworm`, matching the repository's `rust-toolchain.toml`.

The image clones `quickwit-oss/quickwit` at the base commit and pre-builds the test binaries for
`quickwit-integration-tests` and `quickwit-serve`. The held-out suite starts a real Quickwit
cluster in-process through `ClusterSandbox` and drives it over HTTP, so those binaries are part
of the environment.

No external services are required: the sandbox uses the file-backed metastore and local storage,
so the suite runs with `network_mode = "no-network"`.

`protobuf-compiler` and `cmake` are needed by the build (tonic/prost codegen and native
dependencies); `clang`/`llvm` are needed by the storage layer's bindings.
