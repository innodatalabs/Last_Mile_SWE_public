# Environment - dcm4che-forward-tracker

Base: `dcm4che/dcm4che` at `acbbb85eee1a2fcc441eb2d8e65023fece2b40ec`, built on
`maven:3.9.9-eclipse-temurin-17` (the source level is Java 8, as in the repository's poms).

The `Dockerfile` clones the repository from `dcm4che-base.bundle`, which ships beside it, so
the build needs no network access to GitHub. The bundle carries the full upstream history
up to the base commit, and the container checks out that exact SHA, so `git log` and
`git blame` work.

Maven's local repository is warmed at build time. The build installs `dcm4che-net` and the
modules it needs, runs the module's tests once online (fetching the surefire JUnit 4
provider), and then runs them once offline. The graded run (`mvn -o -pl dcm4che-net test`)
needs no network. `core.autocrlf` is pinned off inside the image, so a patch generated on
Windows applies byte-for-byte.

`docker-compose.yaml` attaches a build section to the `main` service. This makes compose
build the task image from the `Dockerfile` in this folder,
instead of pulling it from a registry.

Graded scope: one offline Maven invocation over `dcm4che-net`. It covers the held-out
`ForwardTrackerTest` and the module's own three regression tests, which live in the same
module.
