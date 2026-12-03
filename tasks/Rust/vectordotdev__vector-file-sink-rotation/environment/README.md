# Environment

rust env for `vectordotdev/vector` @ `5ea3b63dad291d4f912755245c8f52db2c2d02f8`.

**License: MPL-2.0.**

## The image

Harbor builds the environment from this directory: `Dockerfile` + `vector-base.bundle` (the base snapshot: one commit,
`base 5ea3b63dad`, whose tree is upstream `5ea3b63` with LF line endings), from public images; no prebuilt or local
image is needed, so `task.toml` sets no `docker_image`. `build_timeout_sec = 5400` covers the warm Rust build
(~30 min on the reference laptop).

| | |
|---|---|
| base | `rust:1.96.1-bookworm` + protobuf/cmake/clang/libssl/libsasl2 (`1.96.1` is the toolchain pinned by the repo's `rust-toolchain.toml`; `1.95` is also installed) |
| checkout | `/app`, the base snapshot as a single git commit; `/app` is the Harbor workdir |
| dependencies | `cargo fetch --locked` at build time; `CARGO_NET_OFFLINE=true` |
| warm build | `cargo test --lib --no-default-features --features sinks-file --no-run` into `CARGO_TARGET_DIR=/target` |

## Runtime conditions

| | value |
|---|---|
| network | `task.toml` `network_mode = "none"` |
| CPU / memory | `task.toml` `cpus = 2`, `memory_mb = 8192` |
| `/tmp` | `environment/docker-compose.yaml` tmpfs `/tmp:rw,exec,size=1g` (the hidden tests write their files under `/tmp`) |

`cargo` is on `PATH` through `ENV PATH`, which a login shell (`bash -lc`) drops; `tests/run_script.sh` restores it.
