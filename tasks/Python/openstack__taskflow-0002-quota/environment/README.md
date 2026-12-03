# Environment

python env for `openstack/taskflow` @ `571351cd04545ec10001ad268e7c3097244c549c`, built by Harbor from
this folder's `Dockerfile` (self-contained: `FROM python:3.12.14-slim-bookworm`, no prebuilt image).

- tools: git curl ca-certificates bash procps nodejs npm build-essential
- `/app`: openstack/taskflow fetched at the base commit (detached HEAD = base commit, clean tree)
- taskflow installed editable from `/app` with the extras `zookeeper,redis,etcd,workers,eventlet,database`
  and `test-requirements.txt` plus pytest, as in the image the task was measured on; the constraints inlined
  in the Dockerfile pin every distribution to the version in that image (its `pip freeze --exclude-editable`,
  82 pins). `PBR_VERSION=6.1.0` is set for the editable install because the shallow checkout has no tags.

**License: Apache-2.0.**
