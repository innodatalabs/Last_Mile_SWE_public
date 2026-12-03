# Environment

`Dockerfile` builds the complete evaluation environment from public sources: php:8.4-cli-bookworm,
the PHP extensions Roundcube needs, Dovecot (configured by `dovecot.conf`: 127.0.0.1:143, any user
name, password `pass`, 2 MB quota per user), and roundcube/roundcubemail checked out at
2659b57f85a8c9a77a7db5d17e89c57bea64f0e8 with its composer dependencies in `/app`.

    docker build -t eval-roundcube-c44-agent:local -f Dockerfile .

`task.toml` names that tag. `docker-compose.yaml` makes Harbor build this Dockerfile when the tag is
not present locally, and makes GitHub unreachable from inside the task container.

**License: GPL-3.0-or-later** (roundcube/roundcubemail).
