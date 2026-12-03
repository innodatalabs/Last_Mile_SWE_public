# Environment - dcm4che-soundex-rekey

Base: `dcm4che/dcm4che` at `f4f543fdb5192fb5e4b7c0a5b3a39149de644c7c`, which is release tag
`5.35.0`. The image is built on `maven:3.9.9-eclipse-temurin-17`; the source level is Java 8,
as in the repository's poms.

The `Dockerfile` clones the repository from `dcm4che-base.bundle`, which ships beside it, so
the build needs no network access to GitHub. The bundle carries the full upstream history up
to the base commit, and the container checks out that exact SHA.

Maven's local repository is warmed at build time. The build installs `dcm4che-soundex` and
the modules it needs, runs the module's tests once online to
fetch the surefire JUnit 4 provider, and then runs them once offline. The graded run
(`mvn -o -pl dcm4che-soundex test`) therefore needs no network.

`core.autocrlf` is pinned off inside the image, so a patch generated on Windows applies
byte-for-byte.

`docker-compose.yaml` attaches a build section to the `main` service. Compose then builds
the task image from the `Dockerfile` in this folder, instead of
trying to pull it from a registry.

Graded scope: one offline Maven invocation over `dcm4che-soundex`. It covers the held-out
`FuzzyRekeyJobTest` and the module's own 54 regression tests.
