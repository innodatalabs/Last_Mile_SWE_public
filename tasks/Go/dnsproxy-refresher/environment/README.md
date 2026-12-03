# Environment - dnsproxy-refresher

Base: `AdguardTeam/dnsproxy` at `2cee26e061b92126c0a349c87c8fde9b4ddabec4`,
built on `golang:1.27`.

`Dockerfile` clones the repository from `dnsproxy-base.bundle`, which ships beside it, so the
build needs no network access to GitHub. The Go module cache and build cache are warmed
at build time because the graded run executes offline. `core.autocrlf` is pinned off
inside the image so a patch generated on Windows applies byte-for-byte.

`docker-compose.yaml` attaches a build section to the `main` service so that
the task image is built from the `Dockerfile` in this folder, instead of
being pulled from a registry.

Graded scope: `./upstream/` - one `go test` invocation covering both the held-out
bootstrap address renewer tests and the upstream package's own regression tests, which live in the same package.
