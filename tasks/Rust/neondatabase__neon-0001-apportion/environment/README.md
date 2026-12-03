# Environment

One Dockerfile, built by Harbor. It checks out `neondatabase/neon` at the base commit,
installs the agent's own runtime dependencies, and warms the dependency graph and the
`remote_storage` crate's unit-test binary so that a trial only recompiles the crate under
test.

LICENCE NOTE: the repository is Apache-2.0, which is permissive; the image carries the
repository's own LICENSE file at `/app/LICENSE`.
