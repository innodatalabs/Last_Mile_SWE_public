## Role

You are working in the `apache/fluss` repository, checked out at `/app` at its base commit.
Implement the feature described below in the source tree. The edited working tree at `/app` is
what gets graded; held-out tests will grade observable behaviour against the specification.

## Working in this repository

Fluss is a multi-module Maven build at Java source and target level 11. This change touches the
`fluss-common` and `fluss-server` modules, so build and test with `-pl fluss-server -am`. The
environment has no network; every dependency is already in the local Maven repository, so pass
`-o`. Spotless, checkstyle and rat are bound to the `validate` phase in this repository and are
switched off in the graded run, as in this example:

```
mvn -o -B -pl fluss-server -am test -Dtest=SomeTest \
    -Dspotless.check.skip=true -Dcheckstyle.skip=true -Drat.skip=true \
    -DfailIfNoTests=false -Dsurefire.failIfNoSpecifiedTests=false
```

Existing tests of the repository must keep passing.

## Task

## Keeping lake tiering within what the cluster can afford

A Fluss table with the data lake enabled is copied into the lake, round after round, by tiering
services: Flink jobs that ask the coordinator for a table, read what has been written to it since
the last round, and commit a lake snapshot. The coordinator already works out *when* each table is
due. Every table carries a freshness, and once that much time has passed since its last committed
round the table is queued for the next tiering service that asks.

That is the only question the coordinator answers today, and it is not enough for a cluster that
runs many lake tables.

Nothing limits how much tiering work is handed out at once. A table with two hundred buckets costs
a tiering service roughly fifty times what a table with four does: fifty times the log to read,
fifty times the files to write, fifty times the commit to make. Yet every due table is handed out as
soon as it is asked for, so when a batch of large tables falls due in the same minute, the tiering
jobs, the tablet servers serving their reads and the lake catalog are all hit at once. Operators
want to divide tiering capacity into groups and give each group a budget: so many buckets may start
tiering per window, and only so many rounds may be in progress at once.

Nothing ever gives up on a table either. A round can fail because the tiering service reports a
failure, or because it stops sending heartbeats and is presumed dead. Either way the table goes
straight back into the queue and is handed out again. A table whose lake schema has drifted, whose
catalog permissions were revoked, or whose data trips a bug in the lake writer will fail every
round, forever, and take a slot from a table that could have succeeded. Operators want such a table
to be retried a bounded number of times, backing off further between tries, and then set aside
(quarantined) until someone has looked at it. A table that does commit a round has proved it can
make progress. Its earlier failures should stop counting against it.

And none of this survives the coordinator. When the coordinator fails over, the new leader rebuilds
its view of every lake table from scratch: a table that was three failures into its allowance gets
its whole allowance back, and a table that had been quarantined is handed out again. Whatever the
coordinator knows about tiering admission has to be written down and picked back up by the next
leader, which reads its limits from its own configuration.

This change adds a tiering admission component to the coordinator that answers these questions:
which due tables may be handed to a tiering service right now, what each group has spent in the
current window, how a round's outcome changes a table's standing, when a table is quarantined, and
what carries across a coordinator failover. It is wired into the coordinator's existing lake table
tiering manager, and its limits are read from the cluster configuration.

The component is a pure decision core. It reads no clock of its own (every operation that depends on
time is handed the instant to use), opens no connection, touches no file and starts no thread. The
same calls in the same order always give the same answers.

## Requirements

Everything below is contractual. How it is achieved is not: any file layout, private names or
internal data structures are fine as long as the behaviour matches. The exact public surface is in
the interface section.

### R1. Determinism

The component reads no clock, opens no connection, touches no file, starts no thread and uses no
randomness. Every operation that depends on time takes the current instant, in milliseconds, as an
explicit `now` argument. Callers pass instants that never decrease from one call to the next. No
answer depends on hash iteration order. The same calls in the same order always produce the same
answers. The component is not thread safe; the caller serialises access.

### R2. The policy and its groups

A tiering group has a name, a number of buckets it may start tiering in one window
(`bucketsPerWindow`) and a number of rounds of its tables that may be in progress at once
(`maxRounds`). The name must be non-null and non-empty, and both numbers must be at least 1;
anything else is refused with `IllegalArgumentException`. Two groups are equal when their name and
both numbers are equal.

A policy has a window length in milliseconds (`windowMs`, at least 1), the number of attempts a
series may use (`attemptsPerSeries`, at least 1), a retry backoff in milliseconds (`retryBackoffMs`,
at least 0), a heartbeat timeout in milliseconds (`heartbeatTimeoutMs`, at least 1) and a non-empty
list of groups with distinct names. Anything else, including a null or empty list, a null group in
the list, or two groups with the same name, is refused with `IllegalArgumentException`. The policy
keeps its own copy of the list. `groups()` returns the groups in the order they were given and
cannot be modified. `group(name)` returns the group with that name, or `null` if there is none.
Two policies are equal when all five components are equal.

### R3. Configuration

The coordinator builds its policy from the cluster configuration. The policy has exactly one group,
named `default`. These options are read:

| key | type | default | becomes |
|---|---|---|---|
| `lake.tiering.admission.window` | Duration | 1 min | `windowMs` |
| `lake.tiering.admission.buckets-per-window` | Integer | 1024 | the group's `bucketsPerWindow` |
| `lake.tiering.admission.max-concurrent-rounds` | Integer | 16 | the group's `maxRounds` |
| `lake.tiering.admission.attempts-per-series` | Integer | 5 | `attemptsPerSeries` |
| `lake.tiering.admission.retry-backoff` | Duration | 30 s | `retryBackoffMs` |
| `lake.tiering.admission.heartbeat-timeout` | Duration | 2 min | `heartbeatTimeoutMs` |

Durations become whole milliseconds. A configured value that the policy or group would refuse is
refused the same way, with `IllegalArgumentException`.

### R4. Tables

A table is registered with its table id, its path, the name of its group, its number of buckets,
its freshness in milliseconds and the instant its data was last tiered. Registering an id that is
already registered, a null path, a group the policy does not have (or null), fewer than one bucket,
or a negative freshness is refused with `IllegalArgumentException`. A registered table is waiting,
has epoch 0, has used no attempts, and is eligible from its last tiered instant plus its freshness.

Dropping a table forgets it entirely. A dropped table is unknown to every operation afterwards, and
its id may be registered again as a new table. Buckets it has already been charged stay charged
(R5). Dropping returns whether the table was known.

Changing a table's freshness to a negative value is refused with `IllegalArgumentException`,
whether or not the table is known. Otherwise the call returns whether the table was known, and a
known table takes the new freshness. A waiting table whose eligibility was set by its freshness (at
registration, or by a `TIERED` outcome) becomes eligible from its last tiered instant plus the new
freshness. Every other table keeps the eligibility it has, and the new freshness applies from its
next `TIERED` outcome.

### R5. Windows and spending

Time is divided into windows of `windowMs`, aligned to instant zero: the window an instant falls in
is `floorDiv(instant, windowMs)`. A group spends buckets by starting rounds. Starting a round of a
table charges the table's bucket count to its group in the window that contains the start instant.
Nothing is ever refunded. A round that fails, a table that is dropped and a round that ends early
all leave their buckets spent. Nothing is banked either: in a new window every group has spent
nothing, however little it spent in the last.

The spending of a group in the window containing an instant is the sum of the bucket counts of the
rounds its tables started in that window; it is 0 for a window in which nothing started and for a
name the policy has no group for.

### R6. The series

Every table has a series of attempts in progress. A series opens when the table is registered and
closes when a round of the table commits (a `TIERED` or `FORCE_FINISHED` outcome); the next series
opens at once. Every round the table starts uses one attempt of its series. Once a series has used
every attempt the policy allows, admission stops trying: the table is quarantined.

Because a series closes whenever a round commits, the attempts it has used are the cost of the
series in progress rather than a lifetime total, and a committed round returns the table to a full
allowance.

The attempts left to a table are `attemptsPerSeries` minus the attempts its series has used, never
below 0. A quarantined table has 0 attempts left.

### R7. Starting rounds

`admit(now)` starts every round that may start at `now` and returns the ids of the tables it
started, in the order they were started.

A table may start a round when all of these hold:

1. it is waiting;
2. it is eligible at `now`: its eligibility instant is at or before `now`;
3. its group can pay for it in the window containing `now`: the buckets the group has already
   spent in that window plus the table's bucket count do not exceed the group's
   `bucketsPerWindow`, or the group has spent nothing in that window;
4. its group has fewer rounds in progress than its `maxRounds`.

Tables are considered in ascending order of eligibility instant, ties broken by ascending table id,
and each is decided against what the tables before it have already spent and started. A table that
cannot start does not stop a later table from starting.

Starting a round moves the table to tiering, adds one to its epoch (the round carries the new
epoch), uses one attempt of its series, charges its bucket count to its group (R5), and counts as
the round's first heartbeat.

### R8. Heartbeats and expiry

A heartbeat names a table and an epoch. When that table has a round in progress carrying that
epoch, the heartbeat is recorded at `now` and the call returns true. Otherwise it returns false
and changes nothing; this includes unknown tables.

`expire(now)` ends every round in progress whose most recent heartbeat is `heartbeatTimeoutMs` or
more before `now`. Each such round ends exactly as if it had been reported `FAILED` at `now`. The
call returns the ids of the tables whose rounds it ended, in ascending order.

### R9. Ending a round

A report names a table, an epoch, an outcome and an instant. A null outcome is refused with
`IllegalArgumentException`. When the table has no round in progress carrying that epoch (an
unknown table, a table that is not tiering, or a different epoch), the report returns false and
changes nothing. Otherwise the round ends, the report returns true, and the round no longer counts
against its group's `maxRounds`:

- `TIERED`: the round committed. The series closes (R6), the table's last tiered instant becomes
  `now`, and the table waits, eligible from `now` plus its freshness.
- `FORCE_FINISHED`: the round committed but was cut short. The series closes, the table's last
  tiered instant becomes `now`, and the table waits, eligible from `now`.
- `FAILED`: the round committed nothing. The attempt it used stays used and the last tiered instant
  is unchanged. If the table is still open, it waits, eligible from `now` plus `retryBackoffMs`
  multiplied by the number of attempts its series has used.

### R10. Quarantine and release

A quarantined table is closed: it does not start rounds, takes no heartbeats and accepts no
reports. It stays quarantined until it is released. Releasing a quarantined table opens a fresh
series (no attempts used) and makes it wait, eligible from the instant of the release; its epoch and
last tiered instant are kept. Release returns true when it did that. It returns false and changes
nothing if the table is unknown, is not quarantined, or belongs to a group the policy does not
have.

A table is open in every stage except quarantined.

### R11. Questions

- A view of a table reports its id, path, group, bucket count, freshness, stage, epoch, the attempts
  its series has used, its eligibility instant, and its last tiered instant, as they stood when the
  view was taken. The eligibility instant is reported only for a waiting table; for a table in any
  other stage it is `-1`. Asking for the view of an unknown table returns `null`.
- Asking for the attempts left (R6) of an unknown table is refused with `IllegalArgumentException`.
- The tables in a stage are listed in ascending order of id; a null stage is refused with
  `IllegalArgumentException`.
- The rounds in progress of a group are counted from the tables of that group that are tiering;
  for a name the policy has no group for, the count is 0.

### R12. Writing the state down and picking it up

`snapshot()` writes down every table the component tracks. `restore(data, policy, now)` picks that
up under `policy` at instant `now`, typically in a newly elected coordinator.

What a series has used, it has used. The attempts a table's series had used when it was written
down are carried across unchanged, and no series is given back an attempt it had already used.

A round that was in progress when the state was written down is not in progress after it is picked
up. Its table waits, eligible from `now`, and keeps its epoch, so a late report or heartbeat from
that round is refused. A table whose group is not in the policy given to `restore` is quarantined. A
quarantined table stays quarantined. Every other carried property — path, group, bucket count,
freshness, epoch, last tiered instant, the eligibility of a waiting table, and whether that
eligibility was set by the table's freshness — is carried across unchanged.

Spending is not carried. Every group starts out having spent nothing, including in the window that
contains `now`.

`restore` refuses null data, a null policy, and data that `snapshot()` did not produce, with
`IllegalArgumentException`. Data cut short, data with bytes added after the end, and data that is
not a snapshot at all are always refused. Data with a byte changed is either refused with
`IllegalArgumentException` or restored. It never produces any other exception.

### R13. The coordinator

The coordinator's lake table tiering manager keeps an admission component for its lake tables when
it is created with a policy, and none when it is created without one. The coordinator server creates
its manager with the policy built from the cluster configuration (R3). When the manager has an
admission component:

- every lake table the manager registers, whether newly created or found when the coordinator
  starts, is registered in the `default` group with its table id, path, bucket count, data lake
  freshness, and the last tiered instant the manager was given. For a newly created table that is
  the moment it was added;
- a table the manager registers again under an id it already tracks replaces the earlier
  registration as a new table;
- a table the manager removes is dropped;
- a freshness change the manager applies is applied to the table's admission state as well.

The manager's existing behaviour is otherwise unchanged.

## Interface

Package `org.apache.fluss.server.coordinator.tiering`, in the `fluss-server` Maven module
(directory `fluss-server/src/main/java/org/apache/fluss/server/coordinator/tiering/`). Fluss
compiles at Java source and target level 11: no records, no sealed types, no switch patterns.

Everything listed here is `public`. Anything not listed may have any visibility and any name.
Every exception named below is `java.lang.IllegalArgumentException` unless stated otherwise; no
method declares a checked exception. `TablePath` is the existing
`org.apache.fluss.metadata.TablePath`; `Configuration` and `ConfigOptions` are the existing
`org.apache.fluss.config.Configuration` and `org.apache.fluss.config.ConfigOptions`.

### `public enum TableStage`

```java
WAITING, TIERING, QUARANTINED          // declared in this order
```

### `public enum RoundOutcome`

```java
TIERED, FORCE_FINISHED, FAILED         // declared in this order
```

### `public final class TieringGroup`

```java
public TieringGroup(String name, int bucketsPerWindow, int maxRounds)
public String name()
public int bucketsPerWindow()
public int maxRounds()
public boolean equals(Object o)        // all three components
public int hashCode()                  // consistent with equals
```

### `public final class TieringAdmissionPolicy`

```java
public static final String DEFAULT_GROUP = "default";

public TieringAdmissionPolicy(
        long windowMs,
        int attemptsPerSeries,
        long retryBackoffMs,
        long heartbeatTimeoutMs,
        List<TieringGroup> groups)                       // java.util.List

public static TieringAdmissionPolicy fromConfiguration(Configuration conf)

public long windowMs()
public int attemptsPerSeries()
public long retryBackoffMs()
public long heartbeatTimeoutMs()
public List<TieringGroup> groups()      // in the order given; unmodifiable; never null
public TieringGroup group(String name)  // null when the policy has no group with that name
public boolean equals(Object o)         // all five components
public int hashCode()                   // consistent with equals
```

### `public final class TieringTableView`

A value captured when it was produced; it does not change afterwards. It has no public
constructor.

```java
public long tableId()
public TablePath path()
public String group()
public int buckets()
public long freshnessMs()
public TableStage stage()
public long epoch()
public int attemptsUsed()       // attempts used by the series in progress
public long eligibleAt()        // -1 unless stage() == WAITING
public long lastTieredAt()
public boolean isOpen()         // stage() != QUARANTINED
public boolean isClosed()       // stage() == QUARANTINED
```

### `public final class TieringAdmission`

```java
public TieringAdmission(TieringAdmissionPolicy policy)       // null policy: exception
public TieringAdmissionPolicy policy()

public void register(long tableId, TablePath path, String group, int buckets,
                     long freshnessMs, long lastTieredAt)
public boolean drop(long tableId)
public boolean updateFreshness(long tableId, long freshnessMs)

public List<Long> admit(long now)                 // ids started, in start order; never null
public boolean heartbeat(long tableId, long epoch, long now)
public boolean report(long tableId, long epoch, RoundOutcome outcome, long now)
public List<Long> expire(long now)                // ids, ascending; never null
public boolean release(long tableId, long now)

public TieringTableView view(long tableId)        // null for an unknown table
public int attemptsLeft(long tableId)             // unknown table: exception
public List<Long> tables(TableStage stage)        // ids, ascending; never null; null stage: exception
public long spent(String group, long now)         // buckets, in the window containing now
public int inFlight(String group)                 // rounds of the group in progress

public byte[] snapshot()
public static TieringAdmission restore(byte[] data, TieringAdmissionPolicy policy, long now)
```

Every `List` returned is a `java.util.List`. Callers do not modify it, and the component does not
change it after returning it.

### `org.apache.fluss.config.ConfigOptions` (existing class, `fluss-common` module)

Six new `public static final` fields:

```java
ConfigOption<Duration> LAKE_TIERING_ADMISSION_WINDOW                  // "lake.tiering.admission.window", 1 min
ConfigOption<Integer>  LAKE_TIERING_ADMISSION_BUCKETS_PER_WINDOW      // "lake.tiering.admission.buckets-per-window", 1024
ConfigOption<Integer>  LAKE_TIERING_ADMISSION_MAX_CONCURRENT_ROUNDS   // "lake.tiering.admission.max-concurrent-rounds", 16
ConfigOption<Integer>  LAKE_TIERING_ADMISSION_ATTEMPTS_PER_SERIES     // "lake.tiering.admission.attempts-per-series", 5
ConfigOption<Duration> LAKE_TIERING_ADMISSION_RETRY_BACKOFF           // "lake.tiering.admission.retry-backoff", 30 s
ConfigOption<Duration> LAKE_TIERING_ADMISSION_HEARTBEAT_TIMEOUT       // "lake.tiering.admission.heartbeat-timeout", 2 min
```

`Duration` is `java.time.Duration`.

### `org.apache.fluss.server.coordinator.LakeTableTieringManager` (existing class)

New members; every existing constructor and method keeps its signature and behaviour.

```java
public LakeTableTieringManager(LakeTieringMetricGroup lakeTieringMetricGroup,
                               @Nullable TieringAdmissionPolicy tieringAdmissionPolicy)

@Nullable
public TieringAdmission getTieringAdmission()   // null when created without a policy
```

The existing one-argument public constructor creates a manager without a policy.
`LakeTieringMetricGroup` is the existing
`org.apache.fluss.server.metrics.group.LakeTieringMetricGroup`.
