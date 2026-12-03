# Environment - gh-labelmatrix

Base: `cli/cli` at `fc4b137cdef0a6bd28fd461b7cf9c84a5812a8cd`,
built on `golang:1.25`.

`Dockerfile` clones the repository from `gh-base.bundle`, which ships beside it, so the
build needs no network access to GitHub. The Go module cache and build cache are warmed
at build time because the graded run executes offline. `core.autocrlf` is pinned off
inside the image so a patch generated on Windows applies byte-for-byte.

`docker-compose.yaml` attaches a build section to the `main` service so that
the task image is built from the `Dockerfile` in this folder, instead of
being pulled from a registry.

Graded scope: `./api/` - one `go test` invocation covering both the held-out
label matrix tests and the api package's own regression tests, which live in the same package.
