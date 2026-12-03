# Environment

One Dockerfile, built by Harbor (task.toml pins no image). It checks out
`risingwavelabs/risingwave` at the base commit by SHA at depth 1, installs the agent's own runtime
dependencies plus `lld` (the repository's `.cargo/config.toml` links with `-fuse-ld=lld`), `clang`,
`cmake` and `protobuf-compiler`, installs the nightly toolchain the repository pins in
`rust-toolchain` (with `rustfmt`), and warms the unit-test builds of `risingwave_common_metrics`,
`rw_resource_util` and `risingwave_sqlparser` (the same image serves several tasks; this one is graded
on `risingwave_common_metrics`). Resolving the workspace during the warm-up fetches its git dependencies and every crate
those need, so every trial and the verifier build `--offline`.

`RUSTFLAGS` is deliberately left unset: setting it would replace the target rustflags in
`.cargo/config.toml` (`lld`, `+avx2`, `--cfg tokio_unstable`, `-Zhigher-ranked-assumptions`).

Licence: the repository is Apache-2.0; the image carries its `LICENSE` at `/app/LICENSE`.
