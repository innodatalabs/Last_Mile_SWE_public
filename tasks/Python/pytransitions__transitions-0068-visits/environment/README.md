# Environment

Built from `python:3.12-slim-bookworm` plus a full clone of `pytransitions/transitions` checked out at
base commit `bd42b38f3627e6bca7274fb4d9af2e105f75da7c` (a build ARG, visible in `docker history`).

`pip install --no-cache-dir -e . six pytest==8.3.5 mock dill`

`docker-compose.yaml` gives Harbor's main service this folder as its build context, so
`harbor run` builds `swe68:pytransitions__transitions-0068-visits` itself; nothing has to be pulled.
