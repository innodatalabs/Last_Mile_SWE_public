# Environment

PHP 8.4 (`php:8.4-cli` + zip, pcntl; no intl) for `phpDocumentor/guides` at
`898c28889c339be23d048cf596b25d8aa3c00e38`, dependencies from the repository's committed
`composer.lock` (`--ignore-platform-req=ext-inotify`: only the unused dev-server package needs it).
Also installed: python3 (the verifier), procps, curl, git, and a system-wide `safe.directory '*'`.

- `Dockerfile` - the whole recipe; classic builder and BuildKit both build it with no context.
- `docker-compose.yaml` - gives Harbor's `main` service a `build:` section so a machine without the
  `eval-guides-1001:local` tag builds it instead of trying to pull it.
