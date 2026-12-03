# Provenance

Each Last Mile SWE task is built on top of an upstream open-source project listed below. The feature each
task asks for was written for this benchmark; it is not taken from the upstream project.

**Scope of the Last Mile SWE license.** GPL-3.0-or-later (see [`LICENSE`](LICENSE)) applies only to our
original, independent benchmark materials explicitly identified as such below. Task implementations and
associated tests use the applicable upstream licensing terms. Upstream code and third-party material
retain their licenses wherever reproduced, including in patches and trajectories. **This repository does
not relicense the upstream projects listed below.** Downstream users must comply with both this
repository's license and the applicable upstream license.

## What is under which license

| Material | Where | License |
|---|---|---|
| Original benchmark materials | `README.md`, `PROVENANCE.md`; in each task: `instruction.md`, `task.toml`, the files in `environment/` other than source bundles and archives, and the files in `tests/` other than `test_patch.diff`; the run records in `trajectory/` | GPL-3.0-or-later |
| Task implementations and associated tests | `solution/patch.diff` and `tests/test_patch.diff` in each task | The upstream license of that task, in the table below |
| Upstream source code | The bundles and archives in each task's `environment/` folder, and the code a task's Dockerfile fetches | The upstream project's own license |
| Upstream code and third-party material reproduced elsewhere | Any excerpt in a patch, a run record, a trajectory or a log | The license of the material reproduced |

The run records in `trajectory/` contain output from the evaluated models and excerpts of upstream source
that the agents read or wrote. GPL-3.0-or-later applies to those records only to the extent that they are
our original material; it does not change the terms of anything reproduced in them.

Where an upstream project offers a choice of licenses, that choice is passed on unchanged.

Not all upstream licenses are permissive. Several are copyleft or share-alike (GPL, AGPL, LGPL, MPL),
and their obligations apply to anyone who redistributes the corresponding code.

## Tasks

| Task ID | Upstream project | Upstream license |
|---|---|---|
| `alertmanager-mutetally` | [prometheus/alertmanager](https://github.com/prometheus/alertmanager) | Apache-2.0 |
| `cberner__redb-copy-on-write-table-clones` | [cberner/redb](https://github.com/cberner/redb) | MIT OR Apache-2.0 |
| `cylc__cylc-flow-0001-xtrigbook` | [cylc/cylc-flow](https://github.com/cylc/cylc-flow) | GPL-3.0-or-later |
| `dcm4che-bulkdata-prefetch` | [dcm4che/dcm4che](https://github.com/dcm4che/dcm4che) | MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later |
| `dcm4che-forward-tracker` | [dcm4che/dcm4che](https://github.com/dcm4che/dcm4che) | MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later |
| `dcm4che-net-conformance-survey` | [dcm4che/dcm4che](https://github.com/dcm4che/dcm4che) | MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later |
| `dcm4che-soundex-rekey` | [dcm4che/dcm4che](https://github.com/dcm4che/dcm4che) | MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later |
| `dnsproxy-refresher` | [AdguardTeam/dnsproxy](https://github.com/AdguardTeam/dnsproxy) | Apache-2.0 |
| `fluss-tier-admit` | [apache/fluss](https://github.com/apache/fluss) | Apache-2.0 |
| `gh-labelmatrix` | [cli/cli](https://github.com/cli/cli) | MIT |
| `gitblit-mirror-fetch` | [gitblit-org/gitblit](https://github.com/gitblit-org/gitblit) | Apache-2.0 |
| `ironcalc__IronCalc-claims` | [ironcalc/IronCalc](https://github.com/ironcalc/IronCalc) | MIT OR Apache-2.0 |
| `jelmer__dulwich-0001-remote-management` | [jelmer/dulwich](https://github.com/jelmer/dulwich) | Apache-2.0 OR GPL-2.0-or-later |
| `memos-hashtagboard` | [usememos/memos](https://github.com/usememos/memos) | MIT |
| `monicahq__monica-1001` | [monicahq/monica](https://github.com/monicahq/monica) | AGPL-3.0-or-later |
| `neondatabase__neon-0001-apportion` | [neondatabase/neon](https://github.com/neondatabase/neon) | Apache-2.0 |
| `openstack__taskflow-0002-quota` | [openstack/taskflow](https://github.com/openstack/taskflow) | Apache-2.0 |
| `pallets__click-0058-parley` | [pallets/click](https://github.com/pallets/click) | BSD-3-Clause |
| `parseablehq__parseable-alert-backtest` | [parseablehq/parseable](https://github.com/parseablehq/parseable) | AGPL-3.0-or-later |
| `phpDocumentor__guides-1001` | [phpDocumentor/guides](https://github.com/phpDocumentor/guides) | MIT |
| `phpmyadmin__sql-parser-semantic-resolution-vA` | [phpmyadmin/sql-parser](https://github.com/phpmyadmin/sql-parser) | GPL-2.0-or-later |
| `pytransitions__transitions-0068-visits` | [pytransitions/transitions](https://github.com/pytransitions/transitions) | MIT |
| `quickwit__es-async-search` | [quickwit-oss/quickwit](https://github.com/quickwit-oss/quickwit) | Apache-2.0 |
| `risingwavelabs__risingwave-alerts` | [risingwavelabs/risingwave](https://github.com/risingwavelabs/risingwave) | Apache-2.0 |
| `roundcube__roundcubemail-1002` | [roundcube/roundcubemail](https://github.com/roundcube/roundcubemail) | GPL-3.0-or-later |
| `sqlmesh__sqlmesh-0010-grantbook` | [SQLMesh/sqlmesh](https://github.com/SQLMesh/sqlmesh) | Apache-2.0 |
| `sqlmesh__sqlmesh-0016-modulebook` | [SQLMesh/sqlmesh](https://github.com/SQLMesh/sqlmesh) | Apache-2.0 |
| `taskiq-python__taskiq-0055-credit` | [taskiq-python/taskiq](https://github.com/taskiq-python/taskiq) | MIT |
| `vectordotdev__vector-file-sink-rotation` | [vectordotdev/vector](https://github.com/vectordotdev/vector) | MPL-2.0 |

Upstream licenses are those in force at each task's base commit, which is recorded in the task's
`task.toml`.
