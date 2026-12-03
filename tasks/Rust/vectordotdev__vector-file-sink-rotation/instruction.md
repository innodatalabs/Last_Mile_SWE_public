## Role

You are a senior rust engineer working in the `vectordotdev/vector` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

The `file` sink appends to its output files forever. Operators who cannot run an external `logrotate` — in
containers, on Windows, with read-only images, or with many templated output paths — have no way to bound the disk
space the sink uses.

Add optional rotation to the `file` sink: a new `rotation` table that, when present, closes and renames an output
file once it would grow too large or has become too old, keeps a bounded set of rotated files (optionally compressed)
and deletes the rest. Writing continues in a fresh file. When `rotation` is absent, the sink behaves exactly as it
does today.

## Requirements (observable behavior)

## Configuration

`rotation` is an optional table of the `file` sink:

| key | type | default | meaning |
|---|---|---|---|
| `max_bytes` | integer | none | size limit of the active output file (see *Size*) |
| `max_age_secs` | integer | none | age limit of the active output file (see *Age*) |
| `naming` | `"index"`, `"timestamp"` | `"index"` | how rotated files are named (see *Names*) |
| `timestamp_format` | string | `"%Y%m%dT%H%M%S"` | `timestamp` naming only: `strftime` format of the rotation time, in UTC |
| `max_files` | integer | `5` | number of rotated files kept per output path |
| `max_total_bytes` | integer | none | limit on the total on-disk size of the rotated files of one output path |
| `delete_after_secs` | integer | none | rotated files last modified longer ago than this are deleted |
| `compress` | `"none"`, `"gzip"`, `"zstd"` | `"none"` | compression applied to a file when it is rotated |

Unknown keys and unknown enum values are configuration errors. The sink fails to build when:
- `rotation` has neither `max_bytes` nor `max_age_secs`;
- any of `max_bytes`, `max_age_secs`, `max_files`, `max_total_bytes`, `delete_after_secs` is 0;
- `rotation.compress` is not `none` while the sink's own `compression` is not `none` (the data would be compressed
  twice);
- `timestamp_format` is set while `naming` is `index`;
- with `naming = "timestamp"`, the format does not produce a non-empty name without `/` that can be read back as a
  date or a date and time (for example `"%Y/%m/%d"` or `"static"` are rejected; `"%Y-%m-%d"` is accepted).

Rotation applies to each *output path* — each distinct rendered value of `path` — independently, with its own size,
age and rotated files. In the rules below `P` is one output path and "rotated files of `P`" are the files described
in *Names*.

## Size

The size of the active file `P` is the number of bytes the sink has written to it for events, as produced by the
encoder (including framing such as the newline delimiter), **before** the sink's own `compression`. When the sink
opens `P` and the file already exists (after a restart, or when it reopens a file that was closed for idleness), the
file's current length on disk counts as already written.

Before an encoded event of `n` bytes is written to an active file of size `s`: if `s > 0` and `s + n > max_bytes`,
`P` is rotated first and the event is written to the new, empty file. Reaching exactly `max_bytes` does not rotate.
An event larger than `max_bytes` is written on its own to an empty file; the next event then rotates it.

## Age

The age of the active file is measured from when the sink opened it. With `max_age_secs`, an active file older than
`max_age_secs` is rotated before the next event is written to it, and an open active file that becomes older than
`max_age_secs` is rotated within one more second even if no event arrives (the new active file is created by the next
event). Closing a file for idleness or at shutdown never rotates it.

## Names

- `index` naming: the rotated files of `P` are `P.N`, `P.N.gz` and `P.N.zst`, where `N` is a positive decimal integer
  without leading zeros. `P.1` is the most recently rotated file.
- `timestamp` naming: the rotated files of `P` are `P.T`, `P.T.K` and their `.gz`/`.zst` forms, where `T` reads back
  with `timestamp_format` and `K` is a positive decimal integer without leading zeros. Newer `T` is newer; for equal
  `T`, a larger `K` is newer, and `P.T` is older than every `P.T.K`.

Any other file — `P.bak`, `P.01`, `P.0`, `P.1.bz2`, a different `P` — is never renamed or deleted.

## Rotation

To rotate `P`:
1. flush and close the active file (finishing any `compression` stream);
2. `index` naming: rename every rotated file `P.N[.gz|.zst]` to `P.(N+1)[.gz|.zst]` (highest `N` first; gaps are kept,
   e.g. `P.1` and `P.3` become `P.2` and `P.4`), then rename `P` to `P.1`;
   `timestamp` naming: rename `P` to `P.T` with `T` the current UTC time in `timestamp_format`; if `P.T`, `P.T.gz` or
   `P.T.zst` already exists, use `P.T.K` with the smallest `K ≥ 1` for which none of `P.T.K`, `P.T.K.gz`, `P.T.K.zst`
   exists;
3. with `compress`, compress the renamed file to `<name>.gz` or `<name>.zst` and remove the uncompressed file;
4. apply retention (below);
5. the next event for `P` creates a new, empty `P`.

## Retention

After each rotation of `P`, in this order:
1. `index` naming: delete rotated files with `N > max_files`. `timestamp` naming: keep the `max_files` newest rotated
   files and delete the others;
2. with `delete_after_secs`: delete rotated files whose last modification is longer ago than `delete_after_secs`;
3. with `max_total_bytes`: while the total on-disk size of the remaining rotated files exceeds `max_total_bytes`,
   delete the oldest one.

Rules 2 and 3 never delete the most recently rotated file.

## Failures

If `P` cannot be renamed, the event that triggered the rotation is not written (status `Errored`), an error is
reported, and the next event for `P` tries to rotate again. Failures to shift, compress or delete other files are
reported but do not stop the rotation or the writing.

## Observability

Each rotation increments the counter `file_rotations_total` with tag `reason` = `size` or `age`. Each rotated file
deleted by retention increments `file_rotated_files_deleted_total`. Rotation failures are reported as component
errors (`component_errors_total`, `error_code` = `failed_rotating_file`).

## Compatibility

Without `rotation`, the sink's configuration, behaviour and output files are unchanged.

## Interface

Configuration interface (the only public surface used by callers and tests):

```toml
[sinks.out]
type = "file"
inputs = ["in"]
path = "/var/log/vector/app-{{ service }}.log"
encoding.codec = "text"

[sinks.out.rotation]
max_bytes = 104857600          # rotate before a write would exceed this (encoded bytes, before compression)
max_age_secs = 3600            # rotate files older than this
naming = "index"               # "index" (P.1, P.2, ...) | "timestamp" (P.<UTC time>)
# timestamp_format = "%Y%m%dT%H%M%S"   # timestamp naming only
max_files = 5                  # rotated files kept per output path
max_total_bytes = 1073741824   # total size of rotated files per output path
delete_after_secs = 604800     # delete rotated files older than this
compress = "gzip"              # "none" | "gzip" | "zstd"
```

Internal metrics added: counters `file_rotations_total` (tag `reason`) and `file_rotated_files_deleted_total`.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
