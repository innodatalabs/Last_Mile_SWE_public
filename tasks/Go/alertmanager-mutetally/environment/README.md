# Environment

Image built from `environment/Dockerfile` with the row's own git bundle
(`am-base.bundle`) as the only build context input, so the build needs no access to
GitHub. The repository is checked out at `c2b235d8b40ef1756d8e68ccd770629cb9232f22` and the Go module and
build caches are warmed for `./marker/...`, because the graded run has
no network of its own.

`python3`, `curl`, `bash`, `nodejs`, `npm` and `procps` are installed and
the agent CLI is pre-installed, so the agent's setup step finds everything it
probes for instead of trying to fetch itself.
