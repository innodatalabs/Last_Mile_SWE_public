# Environment - memos-hashtagboard

Base: `usememos/memos` at `2b2192d4e153bd04f1d325b60fd880cf00d68b01`,
built on `golang:1.25`.

`Dockerfile` clones the repository from `memos-base.bundle`, which ships beside it, so the
build needs no network access to GitHub. The Go module cache and build cache are warmed
at build time because the graded run executes offline. `core.autocrlf` is pinned off
inside the image so a patch generated on Windows applies byte-for-byte.

`docker-compose.yaml` attaches a build section to the `main` service so that
the task image is built from the `Dockerfile` in this folder, instead of
being pulled from a registry.

Graded scope: `./markdown/` - one `go test` invocation covering both the held-out
shed book tests and api's own regression tests, which live in the same package.
