## Role

You are a senior Rust engineer working in the `cberner/redb` repository, checked out at `/app` and pinned to its base
commit `9ac19280d3544b8e029dadcf47d80401ae987d25`. Implement the feature described below in the source. Your edited working tree at `/app` is what gets
graded. Work autonomously; nobody will answer questions.

## Environment

- The Rust toolchain pinned by `rust-toolchain` (1.90) and every crate dependency are installed, and the test targets
  are pre-built. There is no network: cargo runs offline (`CARGO_NET_OFFLINE=true`), so do not add new dependencies.
- Run the test suite with `cargo test -p redb@4.4.0` (the plain package name `redb` is ambiguous in this workspace
  because of the `redb2_6` dev-dependency). Add a test target or a filter to run a subset, e.g.
  `cargo test -p redb@4.4.0 --test basic_tests`.
- When you are done, the code must compile and the existing tests must still pass. Your work is graded with hidden
  tests, added after you finish as a new integration-test target; they use only the public API described below.

## Task

# Copy-on-write table clones

redb stores every table as a copy-on-write B-tree. Applications regularly need a second, independent copy of a table:
to snapshot a table before a risky batch update, to fork a dataset for an experiment, or to keep a "staging" and a
"live" version of the same data. Today the only way is to iterate the source and insert every entry into a new table,
which costs time and disk space proportional to the size of the table, inside a single write transaction.

Add the ability to clone a table (and a multimap table) inside a write transaction. A clone is a new table with the
same key type, value type and contents as its source at the moment of cloning. Cloning must be cheap: it must not copy
the table's pages. Both tables share their pages until one of them is modified, and a modification copies only the
pages it touches. After the clone, the two tables are fully independent: no change to one is ever visible through the
other.

Because pages can now be referenced by more than one table, every part of the storage engine that frees, moves,
restores, checks or rebuilds pages must keep working: deleting either table, savepoints, compaction, integrity checks,
crash recovery and reopening the database. A page may only be reclaimed once nothing references it any more.

Databases that contain clones use a new file format version (4) so that older versions of redb refuse to open them
instead of misreading them. Databases that never contained a clone keep their current format.

## Requirements

# Requirements

`S` is the source table and `D` the destination created by a successful `clone_table(S, D)` /
`clone_multimap_table(S, D)` in write transaction `T`. "Page" means a database page as counted by
`WriteTransaction::stats().allocated_pages()`.

## Cloning
- C1. Immediately after the call, `D` exists with the same kind (normal or multimap), key type, value type, length and
  entries as `S` has at that moment in `T` — including entries written to `S` earlier in `T` and not yet committed.
- C2. `D` is visible to later operations of `T` and, after `T` commits, to every later transaction. If `T` aborts (or
  is dropped without committing), `D` never existed. Read transactions that began before `T` committed never see `D`.
- C3. `D` may itself be cloned; clones of clones follow the same rules. Cloning an empty table is allowed.
- C4. Cloning does not modify `S` (its entries, length and readers are unaffected).
- C5. `list_tables()` / `list_multimap_tables()` (of write and read transactions) list `D` like any other table, and
  list nothing that the user did not create: any bookkeeping the implementation keeps is not visible as a table.

## Independence
- I1. After the clone, every write to `S` (insert, update, remove, retain, extract, `pop_first`/`pop_last`, and for
  multimap tables inserting/removing individual values or whole keys) is never visible through `D`, and vice versa —
  in `T`, in later transactions, after reopening the database, and after `compact()`.
- I2. This holds for multimap keys whose value collections are large enough to be stored as nested trees.
- I3. Deleting `S` (or `D`) with `delete_table`/`delete_multimap_table` leaves the other table fully readable and
  writable. Renaming either table leaves the other unaffected.

## Space
- P1. A clone must not copy the source's pages: within `T`, `allocated_pages()` immediately after a successful clone
  exceeds the value immediately before it by at most 16, regardless of the size of `S`.
- P2. After a clone, modifying one entry of either table copies only the pages on the path to that entry: a single
  insert, update or remove grows `allocated_pages()` by at most 64, regardless of the size of the table.
- P3. A page is reclaimed only when no table, no savepoint and no live read transaction can still reach it. Pages are
  never reclaimed while reachable, and never reclaimed twice.
- P4. No leaks: if, starting from a database state `X`, tables are created, cloned (any number of times) and modified,
  and finally every table created since `X` is deleted, then after the deleting transaction and two further empty
  write transactions have committed (with no read transactions or savepoints alive; redb reclaims the pages a commit
  frees during the commits that follow it), `allocated_pages()` is at most its value in state `X` plus 2.

## Savepoints
- V1. Restoring an ephemeral or persistent savepoint taken before the clone removes `D` and restores `S` to its
  savepoint state; nothing allocated after the savepoint stays reachable (P3/P4 hold afterwards).
- V2. Restoring a savepoint taken after the clone restores both `S` and `D` to their (independent) savepoint states.
- V3. Persistent savepoints keep these properties across reopening the database.

## Compaction, integrity, recovery and persistence
- K1. `Database::compact()` works on databases containing clones: afterwards every table has exactly its previous
  contents, tables still share their unmodified pages (compaction never duplicates a shared page), and P1–P4 still
  hold for later operations.
- K2. `Database::check_integrity()` returns `Ok(true)` for any database produced by any sequence of the operations in
  this document (including clones, deletions, savepoints, restores and compaction).
- K3. Clones and the sharing between them persist across closing and reopening the database, including reopening after
  an unclean shutdown that requires repair; after repair the database satisfies all requirements above.
- K4. Corruption detection is not weakened: a page that is reachable from more places than the cloning history
  explains (for example a corrupted root that points into another table) is still reported as corruption.

## File format
- F1. A database file in which no clone was ever committed keeps file format version 3: nothing about it changes, so
  older redb versions treat it exactly as they treat files written by this version without this feature.
- F2. Committing a transaction in which a clone succeeded upgrades the file to format version 4. Aborting does not. A
  version-4 file stays version 4, even if all clones are later deleted.
- F3. This version of redb opens version-3 and version-4 files. Older redb versions, which accept file format versions
  up to 3 only (for example redb 2.6), refuse to open a version-4 file with an error instead of reading it.
- F4. Savepoints taken while the file was version 3 remain restorable after the upgrade to version 4; restoring one does
  not downgrade the file.

## Compatibility
- All existing behaviour, APIs and tests are unchanged.

## Interface

# Interface

Two new public methods on `redb::WriteTransaction`. No other public API changes are required. Every other name in
your implementation (types, modules, internal functions, on-disk structures) is yours to choose.

```rust
impl WriteTransaction {
    /// Creates `destination` as a copy-on-write clone of the (non-multimap) table `source`.
    pub fn clone_table(
        &self,
        source: impl TableHandle,
        destination: impl TableHandle,
    ) -> Result<(), TableError>;

    /// Creates `destination` as a copy-on-write clone of the multimap table `source`.
    pub fn clone_multimap_table(
        &self,
        source: impl MultimapTableHandle,
        destination: impl MultimapTableHandle,
    ) -> Result<(), TableError>;
}
```

Like `rename_table`, both methods take any table handle (a `TableDefinition`/`MultimapTableDefinition`, an untyped
handle, or an open `Table`/`MultimapTable` of the source, which is consumed). Only the names of the handles are used;
the destination's key and value types are the source's.

Errors use the existing `redb::TableError` variants:

| condition | error |
|---|---|
| `source` or `destination` is currently open in this transaction (other than through the handles passed in, which are closed first) | `TableError::TableAlreadyOpen(name, ..)` |
| `source` does not exist | `TableError::TableDoesNotExist(source name)` |
| `clone_table` on a multimap source | `TableError::TableIsMultimap(source name)` |
| `clone_multimap_table` on a non-multimap source | `TableError::TableIsNotMultimap(source name)` |
| a table (of either kind) named `destination` already exists, or `destination` == `source` | `TableError::TableExists(destination name)` |
| an I/O or storage failure | `TableError::Storage(..)` |

When several conditions hold, the first row of the table that applies is reported. A failed call changes nothing.

The graded test suite is run with `cargo test -p redb@4.4.0` (the plain package name `redb` is ambiguous in this
workspace because of the `redb2_6` dev-dependency).

## What is graded

The existing test suite must still pass, and the hidden tests must pass. The task is resolved when every hidden test
and every pre-existing test passes.
