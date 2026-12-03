# Environment

python env for `taskiq-python/taskiq` @ `f08a54ab3a8e4e16045c84379cf26eb4fa83d4b2`. The image is built from
`Dockerfile` in this folder (`docker-compose.yaml` makes Harbor build it rather than pull it,
for `linux/amd64`). Dependencies are the repo's own `uv.lock` (dev group and all extras),
exported for Python 3.11; taskiq is installed in editable mode at `/app`.
