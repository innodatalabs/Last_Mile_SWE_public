# Environment for cberner__redb-copy-on-write-table-clones

`Dockerfile` builds a self-contained image: cberner/redb at `9ac19280d3544b8e029dadcf47d80401ae987d25` restored at `/app` from `redb-base.bundle` (branch
`bench-base`, complete history, HEAD verified by commit id), Rust 1.90 (pinned by the repository), all crates fetched
and the test targets pre-built. The image build uses the network; trials run offline. Resources: 4 CPUs, 8 GiB.
