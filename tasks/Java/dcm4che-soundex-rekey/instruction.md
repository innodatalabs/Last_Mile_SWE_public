## Role

You are a senior Java engineer working in the `dcm4che/dcm4che` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in the source.
Your edited working tree at `/app` is what gets graded.

Do not add or modify any file under a `src/test` directory: the graded tests are held out
and are applied over your working tree at grading time. The module builds offline with
`mvn -o -pl dcm4che-soundex ...` from `/app`.

Held-out tests will grade observable behaviour against the specification below.

## Task

## Re-keying stored person names after a phonetic algorithm change

Archives built on dcm4che let users find patients by how a name sounds rather than how it is
spelled. The `dcm4che-soundex` module supplies the phonetic algorithms (`Soundex`,
`ESoundex`, `Metaphone`, `KPhonetik`, `Phonem`), all behind the `FuzzyStr` interface, and the
archive keeps a fuzzy key next to every stored name so that `Smyth^Jon` turns up in a search
for `Smith^John`. Those keys are only valid for the algorithm that produced them. When a site
moves from one algorithm to another, every stored key is stale and must be computed again.

On a large archive that means millions of names, spread over database partitions and worked
through by a pool of background workers. Today each site scripts this by hand. Nobody turns a
person name into a key the same way twice: some feed the whole PN value to `toFuzzy`, others
split on `^` only and trip over ideographic groups or punctuation. Workers that crash leave
names half done, names that keep failing are retried forever, a partition with bad data keeps
eating worker time, and when the coordinating service restarts the bookkeeping starts again
from zero.

Two additions to `org.dcm4che3.soundex` address this. `FuzzyStr` gains a default method,
`toFuzzyKey`, that defines once how a person name becomes a key. `FuzzyRekeyJob` tracks one
re-keying run for one target algorithm. Each stored name is a record in a shard. Workers claim
records in batches, within a global limit and a per-shard limit, compute the key, and report
it; the job compares the reported key with its own computation before accepting it. A worker
may also report a failure worth retrying, a name that cannot be keyed at all, or that it never
started on a claim. Records retry after a delay and have a bounded number of attempts; a shard
whose record ran out of attempts is quarantined until an operator lifts it. Operators can also
freeze shards, withdraw, rename, move or expedite records, and drop finished ones. Rekeyed
records can be searched by sound. A snapshot lets a restarted coordinator continue where the
previous one stopped.

The job reads no clock and opens no connection: callers supply the time on every call and do
the actual database work, so the same calls always give the same result. The details follow.

---

## Requirements

Everything new lives in package `org.dcm4che3.soundex` of module `dcm4che-soundex`, which
compiles for Java 8. Times are `java.time.Instant` values and delays `java.time.Duration`
values; the job never obtains either by itself.

### Turning a person name into a key

`FuzzyStr` receives `default String toFuzzyKey(String personName)`:

- Only the text before the first `=` counts (the alphabetic group of a DICOM PN value); with
  no `=` the whole string counts.
- That text is cut into maximal runs of characters for which `Character.isLetter` holds.
  Everything else (`^`, spaces, digits, commas, hyphens, apostrophes, dots) only separates.
- Each run goes through `toFuzzy`. A run whose result is `null` or empty contributes nothing.
- The remaining results are joined in their original order with one space between them.
- `null`, an empty string and a name without letters give `""`.

With `Soundex`, `Miller^Anna-Lena` gives `M460 A500 L500`; with `ESoundex`, `O'Brien^Mary`
gives `165 56` because `toFuzzy("O")` is empty there.

### Limits

`RekeySettings(attempts, retryDelay, batchSize, inFlightLimit, perShardLimit)` is an immutable
value:

- `attempts`: the total number of claims one record may receive;
- `retryDelay`: how long a record waits after a failed claim;
- `batchSize`: the most ids a single claim call returns;
- `inFlightLimit`: the most records that may be `CLAIMED` at once over the whole job;
- `perShardLimit`: the most records of one shard that may be `CLAIMED` at once.

There is a getter of the same name for each value, and `withAttempts`, `withRetryDelay`,
`withBatchSize`, `withInFlightLimit` and `withPerShardLimit` return a copy with one value
replaced. Settings with equal values are `equals` and share a `hashCode`. `validate()` throws
a `RekeyException` of kind `INVALID_SETTINGS` unless `attempts`, `batchSize`, `inFlightLimit`
and `perShardLimit` are all at least 1 and `retryDelay` is present and not negative (zero is
allowed).

### Creating a job

`new FuzzyRekeyJob(settings, fuzzy)` validates the settings first (`null` settings count as
invalid, kind `INVALID_SETTINGS`), then rejects a `null` algorithm with
`IllegalArgumentException`. `settings()` and `fuzzy()` return the arguments. `algorithm()` is
the fully qualified class name of `fuzzy`, e.g. `org.dcm4che3.soundex.Metaphone`.

### Restarting

`snapshot()` returns bytes holding the algorithm name, the quarantined and the frozen shards,
and for each record: id, name, shard, state, stored key, the four times (added, ready, rekeyed,
last failure) and both counters (attempts used, failures).

`FuzzyRekeyJob.restore(bytes, settings, fuzzy)` builds a job from such bytes. It checks its
arguments in the order settings, algorithm, bytes. Bytes that are not exactly a snapshot
(`null`, empty, cut short, extended, or with any byte changed) are refused with kind
`CORRUPT`. When the
class name of `fuzzy` differs from the algorithm name in the snapshot, the restore fails with
kind `ALGORITHM_MISMATCH`. The settings passed in govern the restored job, even where they
differ from the ones the snapshot was taken under.

The restored job holds the same records with the same values and the same quarantined and
frozen shards. No worker is left to answer a claim that was still outstanding at snapshot time;
after the restore that record is back to pending, and its ready time is what it was. Attempt
counts are carried over unchanged, so a record's spent attempts remain spent.

### Records

`addRecord(id, name, shard, now)` registers one stored name. The id and the shard must be
non-null and contain something besides whitespace; the name must be non-null but may be
empty; `now` must be non-null. Any of these broken gives `IllegalArgumentException`. An id the
job already holds, whatever its state, gives kind `DUPLICATE_RECORD`. A new record is
`PENDING`, was added at `now`, is ready at `now`, and has used no attempts.

`RecordState` has five constants. `PENDING` and `CLAIMED` are open; `REKEYED`, `GIVEN_UP` and
`EXCLUDED` are finished, and a finished record never changes state again. `isOpen()` and
`isFinished()` say which; `label()` is the constant's name in lower case with `_` replaced by
`-` (so `given-up`).

### Handing out work

`claim(now)` returns the ids it hands out, in the order they were handed out; the list may be
empty and is never `null`. A record can be handed out when all of these hold:

- it is `PENDING`;
- its ready time is not after `now`;
- its shard is not frozen;
- its shard is not quarantined.

Such records are taken earliest ready time first, equal ready times by id. While going down
that order the call stops once it holds `batchSize` ids or once `inFlightLimit` records are
`CLAIMED` in total; a record whose shard already has `perShardLimit` records `CLAIMED` is
passed over, and the next record is looked at. Every record handed out becomes `CLAIMED` and
spends one attempt.

`claimFrom(shard, now)` works the same way but only looks at records of that shard; records of
other shards still count toward `inFlightLimit`. `claimable(now)` returns how many ids
`claim(now)` would return, and changes nothing.

### Worker answers

Every answer names a record that must currently be `CLAIMED` (otherwise kind `NOT_CLAIMED`) and
ends that claim.

- `rekeyed(id, key, now)` → the record's new state. The expected key is
  `fuzzy.toFuzzyKey(...)` of the record's current name. If `key` equals it, the record is
  `REKEYED`, the key is stored with it and its rekeyed time is `now`. Any other `key`, `null`
  included, is handled exactly like `failed(id, now)`.
- `failed(id, now)` → the record's new state. The record's failure count goes up by one and
  `now` becomes its last failure time. A record that has used every attempt the settings allow
  is given up: it becomes `GIVEN_UP`, and its shard is quarantined. Any other record becomes
  `PENDING` again, ready at `now` plus `retryDelay`.
- `rejected(id)` means the name cannot be keyed at all. The record becomes `GIVEN_UP`; neither
  its failure count nor its shard is touched.
- `returned(id)` means the worker never started. The record becomes `PENDING`, keeps its ready
  time and failure count, and gets the attempt back (one less attempt used).

### Looking at one record

`state`, `shardOf`, `nameOf`, `addedAt`, `readyAt`, `attemptsUsed` and `failures` return what
their names say. `expectedKey(id)` is `fuzzy.toFuzzyKey(nameOf(id))`. `keyOf`, `rekeyedAt` and
`lastFailureAt` return `Optional`s that stay empty until the record is rekeyed or fails.
`attemptsLeft(id)` is the number of claims the settings in force still allow the record; it
is never negative. `view(id)` returns a `RecordView` holding id, shard, state, attempts used,
attempts left, failures, ready time and the stored key (an `Optional`). Views of the same
record in the same condition are `equals` with the same `hashCode`.

`RecordView.toString()` looks like

    rec-7 in shard-a: claimed, tries 1 of 3, failures 0, next 2026-08-07T08:00:00Z

namely the id, ` in `, the shard, `: `, the state label, `, tries ` used ` of ` (used plus
left), `, failures ` and the count, `, next ` and the ready time as `Instant.toString()`. A
record with a stored key ends with `, key ` and the key.

### Looking at the whole job

- `records()`, `inState(state)`, `inShard(shard)` and `claimed()` list ids in ascending order.
- `shards()` lists, ascending, every shard that holds at least one record;
  `quarantinedShards()` and `frozenShards()` list those shards ascending, and
  `isQuarantined(shard)` and `isFrozen(shard)` test one.
- `nextReady()` is the earliest ready time among `PENDING` records whose shard is neither
  frozen nor quarantined, or empty.
- `matches(personName)` lists, ascending, the ids of `REKEYED` records whose stored key equals
  `fuzzy.toFuzzyKey(personName)`.
- `keyIndex()` maps each stored key of a `REKEYED` record to the ascending ids carrying it;
  iterating the map visits the keys in ascending order.
- `render()` joins the `toString()` of every record's view, ordered by id, with `\n`; there is
  no final line break, and a job without records renders as `""`.

`progress()` returns a `RekeyProgress` with `records()`, `count(state)`, `pending()`,
`claimed()`, `rekeyed()`, `givenUp()`, `excluded()`, `open()` and `finished()`. Two progress
values with the same counts are `equals` and hash the same. Its `toString()` is

    records=6 pending=0 claimed=3 rekeyed=2 given-up=1 excluded=0

`shardReports()` returns one `ShardReport` per entry of `shards()`, in that order, with
`shard()`, `rekeyed()`, `givenUp()`, `excluded()`, `open()` (records still open), `frozen()` and
`quarantined()`. Its `toString()` appends `, frozen` and then `, quarantined` when they apply:

    east: 1 rekeyed, 1 given up, 0 excluded, 1 open, quarantined

### Operator actions

- `freeze(shard)` stops new claims from that shard until `thaw(shard)`; claims already made
  stay valid. `freeze` rejects a blank shard name with `IllegalArgumentException`. Both return
  `true` exactly when they changed something.
- `lift(shard)` removes a quarantine and returns whether there was one. Records that were given
  up stay given up.
- `exclude(id)` makes a `PENDING` record `EXCLUDED`; `excludeShard(shard)` does that to every
  `PENDING` record of the shard and returns how many there were.
- `rename(id, name)` replaces the name of a `PENDING` record (a `null` name is an
  `IllegalArgumentException`). Its expected key follows the new name; attempts, failures and
  ready time are kept.
- `moveToShard(id, shard)` puts a `PENDING` record into another shard, keeping its counters
  and ready time; a blank shard is an `IllegalArgumentException`.
- `expedite(id, now)` makes a `PENDING` record ready from `now` on, without touching its
  attempts; `expediteShard(shard, now)` does so for every `PENDING` record of the shard and
  returns the number.
- `forget(id)` deletes a finished record, after which its id may be added again; for an open
  record it throws kind `UNFINISHED`.

`exclude`, `rename`, `moveToShard` and `expedite` throw kind `CLAIMED` for a `CLAIMED` record
and kind `FINISHED` for a finished one.

### Error kinds

Besides the `IllegalArgumentException` cases above, every failure is a `RekeyException` (an
`IllegalStateException`) whose `kind()` is one of:

| kind | thrown by |
|---|---|
| `ALGORITHM_MISMATCH` | `restore`, when the snapshot was taken with another algorithm class |
| `CLAIMED` | `exclude`, `rename`, `moveToShard`, `expedite` on a `CLAIMED` record |
| `CORRUPT` | `restore`, for bytes that are not an intact snapshot |
| `DUPLICATE_RECORD` | `addRecord` with an id already present |
| `FINISHED` | `exclude`, `rename`, `moveToShard`, `expedite` on a finished record |
| `INVALID_SETTINGS` | `validate`, the constructor and `restore`, for unusable or missing settings |
| `NOT_CLAIMED` | a worker answer for a record that is not `CLAIMED` |
| `UNFINISHED` | `forget` on an open record |
| `UNKNOWN_RECORD` | any call naming an id the job does not hold |

---

## Interface

Package `org.dcm4che3.soundex`, module `dcm4che-soundex`, Java 8. `FuzzyStr` exists already and
gains one default method; the other types below are new. Non-public helpers may be added
freely. Imports used: `java.time.Instant`, `java.time.Duration`, `java.util.List`,
`java.util.Map`, `java.util.Optional`.

### Changed type

| type | new member |
|---|---|
| `FuzzyStr` (interface) | `default String toFuzzyKey(String personName)` |

### `FuzzyRekeyJob` (public final class)

Creation and restart:

    FuzzyRekeyJob(RekeySettings settings, FuzzyStr fuzzy)
    static FuzzyRekeyJob restore(byte[] snapshot, RekeySettings settings, FuzzyStr fuzzy)
    byte[] snapshot()
    RekeySettings settings()
    FuzzyStr fuzzy()
    String algorithm()

Records, claims and answers:

    void addRecord(String id, String name, String shard, Instant now)
    List<String> claim(Instant now)
    List<String> claimFrom(String shard, Instant now)
    int claimable(Instant now)
    RecordState rekeyed(String id, String key, Instant now)
    RecordState failed(String id, Instant now)
    void rejected(String id)
    void returned(String id)

Operator actions:

    boolean freeze(String shard)
    boolean thaw(String shard)
    boolean lift(String shard)
    void exclude(String id)
    int excludeShard(String shard)
    void rename(String id, String name)
    void moveToShard(String id, String shard)
    void expedite(String id, Instant now)
    int expediteShard(String shard, Instant now)
    void forget(String id)

One record:

    RecordView view(String id)
    RecordState state(String id)
    String shardOf(String id)
    String nameOf(String id)
    String expectedKey(String id)
    Optional<String> keyOf(String id)
    int attemptsUsed(String id)
    int attemptsLeft(String id)
    int failures(String id)
    Instant readyAt(String id)
    Instant addedAt(String id)
    Optional<Instant> rekeyedAt(String id)
    Optional<Instant> lastFailureAt(String id)

The whole job:

    List<String> records()
    List<String> inState(RecordState state)
    List<String> inShard(String shard)
    List<String> claimed()
    List<String> shards()
    List<String> quarantinedShards()
    List<String> frozenShards()
    boolean isQuarantined(String shard)
    boolean isFrozen(String shard)
    Optional<Instant> nextReady()
    List<String> matches(String personName)
    Map<String, List<String>> keyIndex()
    RekeyProgress progress()
    List<ShardReport> shardReports()
    String render()

All members above are `public`.

### Value and support types

| type | public members |
|---|---|
| `RekeySettings` (final class) | constructor `(int attempts, Duration retryDelay, int batchSize, int inFlightLimit, int perShardLimit)`; getters `attempts()`, `retryDelay()`, `batchSize()`, `inFlightLimit()`, `perShardLimit()`; copies `withAttempts(int)`, `withRetryDelay(Duration)`, `withBatchSize(int)`, `withInFlightLimit(int)`, `withPerShardLimit(int)`; `void validate()`; `equals`, `hashCode`, `toString` |
| `RecordState` (enum) | `PENDING`, `CLAIMED`, `REKEYED`, `GIVEN_UP`, `EXCLUDED`; `boolean isOpen()`, `boolean isFinished()`, `String label()` |
| `RecordView` (final class) | `String id()`, `String shard()`, `RecordState state()`, `int attemptsUsed()`, `int attemptsLeft()`, `int failures()`, `Instant readyAt()`, `Optional<String> key()`; `equals`, `hashCode`, `toString` |
| `RekeyProgress` (final class) | `int records()`, `int count(RecordState)`, `int pending()`, `int claimed()`, `int rekeyed()`, `int givenUp()`, `int excluded()`, `int open()`, `int finished()`; `equals`, `hashCode`, `toString` |
| `ShardReport` (final class) | `String shard()`, `int rekeyed()`, `int givenUp()`, `int excluded()`, `int open()`, `boolean frozen()`, `boolean quarantined()`; `toString` |
| `RekeyException` (class, extends `IllegalStateException`) | constructor `(RekeyException.Kind kind, String detail)`; `Kind kind()` |
| `RekeyException.Kind` (nested enum) | `ALGORITHM_MISMATCH`, `CLAIMED`, `CORRUPT`, `DUPLICATE_RECORD`, `FINISHED`, `INVALID_SETTINGS`, `NOT_CLAIMED`, `UNFINISHED`, `UNKNOWN_RECORD` |

`RecordView`, `RekeyProgress` and `ShardReport` are only obtained from a job; their
constructors need not be public.
