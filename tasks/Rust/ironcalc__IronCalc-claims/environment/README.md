# Environment

One Dockerfile, built by Harbor (task.toml pins no image). It checks out `ironcalc/IronCalc` at the
base commit by SHA at depth 1, installs the agent's own runtime dependencies, fetches the locked
dependency graph (the repository ships its own `Cargo.lock`), and warms the `ironcalc_base` crate's
unit-test build.

LICENCE NOTE: the repository is dual-licensed MIT OR Apache-2.0, both permissive; the image carries
the repository's licence files at `/app/LICENSE-MIT` and `/app/LICENSE-Apache-2.0`.
