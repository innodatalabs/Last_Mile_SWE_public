# Environment

python env for `SQLMesh/sqlmesh` (formerly `TobikoData/sqlmesh`) @ `f180e03f817ff2bfa05ef082150eb57afb3a21c1`.
Image: `sqlmesh-modulebook:sqlmesh__sqlmesh-0016-modulebook`, built from `Dockerfile` in this folder
(`docker-compose.yaml` makes Harbor build it rather than pull it). The Dockerfile is self-contained
(`FROM python:3.12-bookworm`, full clone of SQLMesh at the base commit, every dependency pinned in
`requirements.txt` to the version the task was measured with, SQLMesh installed editable with the
`bigquery` extra and the example `custom_materializations` package the sushi test fixtures need).
`SETUPTOOLS_SCM_PRETEND_VERSION=0.236.4` is set for the editable install because the base commit sits
after the v0.236.3 tag.

**License: Apache 2.0.**
