# Environment

Self-contained build of the eval image `cy1-xtrig:cylc__cylc-flow-0001-xtrigbook`: python:3.12.14-slim-bookworm, cylc/cylc-flow
cloned at base commit `e9162533c2dc85426dadf294f44eb4177883da7c` (tag 8.7.0) into `/app`, dependencies pinned in
`requirements.lock` (pip freeze of a `pip install -e .[tests]` build), cylc-flow installed
editable without deps. `docker-compose.yaml` gives the main service this build context, so
`harbor run` builds the image itself.
