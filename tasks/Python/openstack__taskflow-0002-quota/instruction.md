## Role

You are a senior python engineer working in the `openstack/taskflow` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Shared retry quotas for retry controllers

TaskFlow's retry controllers decide, one flow at a time, whether a failed subflow should be
reverted and tried again. A `Times(5)` controller retries five times in every flow that uses it,
and it starts over whenever an engine is created again for the same flow. When a downstream
service is unavailable, every flow that depends on it retries at once, with no pause between
attempts, and a process that crashes and restarts in a loop hands each of its flows a fresh set of
retries every time it comes back up.

Operators want to bound this across flows and across restarts:

- group retry controllers (by name) into pools that share a limit;
- give each streak of retries an allowance, after which the controller stops retrying, and make
  that allowance whole again once the flow succeeds;
- make each retry wait a little longer than the previous one, up to a ceiling;
- cap how much retrying a pool may do within a window of time, where the controllers of a pool
  may cost different amounts, so one expensive retry takes as much room as several cheap ones;
- write the whole state down and pick it up again after a restart, possibly with a changed
  configuration, without granting anyone retries they already used;
- see where each pool stands.

The decisions must be deterministic and testable without sleeping: the bookkeeping takes the
current instant as an argument, and the action engines supply the clock when a quota is given to
them as an engine option. Engines that are not given a quota, and controllers that no pool
governs, must behave exactly as before.

## Requirements (observable behavior)

# Requirements

All names used below are defined in the interface document. Instants (`now`, `eligible_at`,
`started_at`) are plain numbers of seconds that the caller passes in; the quota does not consult
the system time. Stage values, tally keys and report keys are the strings given in the interface
document. Flows and retries are strings; an entry is identified by the pair `(flow, retry)`.

## R1. Pools

1. A pool has a `name`, the names of the `retries` (retry controllers) it governs, five limits,
   `max_retries` (default 3), `capacity` (default 10), `window` (default 60), `delay` (default 1)
   and `max_delay` (default 60), and the `costs` of its retries. `window`, `delay` and
   `max_delay` are seconds and may be integers or floats.
2. Creating a pool raises `ValueError` when `name` is not a non-empty string; when `retries` is a
   string, is empty, contains something that is not a non-empty string, or names a retry twice;
   when `max_retries` is not an integer or is below 0; when `capacity` is not an integer or is
   below 1; when `window` is not a number above 0; when `delay` is not a number of at least 0;
   when `max_delay` is not a number or is smaller than `delay`; when `costs` is neither `None` nor
   a mapping; or when `costs` gives a cost to a name the pool does not govern, or a cost that is
   not an integer from 1 to `capacity`. Booleans are not integers or numbers here.
3. A retry's cost is the value `costs` gives it, or 1 when `costs` is `None` or does not name it.
   The `costs` attribute is a new dict, on every access, mapping every retry of the pool to its
   cost. `cost_of()` returns the cost of one retry of the pool and raises `KeyError` for a name the
   pool does not govern.
4. A pool keeps its retries as a tuple, in the order given. A pool is immutable: assigning to one
   of its attributes raises `AttributeError`. Two pools with the same name, retries, limits and
   costs are equal and have the same hash.
5. The delay before the n-th retry of a streak (n counted from 1) is `min(max_delay, delay * n)`.
   Asking for it with an n that is not an integer of at least 1 raises `ValueError`.
6. Capacity is counted in windows. Window k of a pool covers the instants from `k * window`,
   included, to `(k + 1) * window`, excluded, so the window that contains an instant `now` is
   `floor(now / window)`.

## R2. The quota

1. A quota is created from an iterable of pools, by default none. Creating a quota raises
   `ValueError` when an element is not a `QuotaPool`, when two pools have the same name, or when a
   retry belongs to more than one pool.
2. A quota's pools are fixed for its lifetime. `pools` lists them in the order given, as a tuple.
   A pool is looked up by name with `pool()`, and the pool that governs a retry with `pool_for()`;
   both return `None` when there is none. A quota governs a retry when one of its pools names it.

## R3. Entries

1. A quota keeps at most one entry per pair. An entry is either open or closed. Its stage is one
   of `waiting` and `running`, which are open, or `cleared` and `exhausted`, which are closed.
2. A pair gets an entry the first time a failure is recorded for it. The quota's order is the
   order in which pairs got their entries. Forgetting a pair removes its entry; if the pair gets an
   entry again later, it takes the last place in that order.
3. Recording a failure for a retry the quota does not govern raises `KeyError`.
4. Every other operation that names a pair the quota has no entry for raises `KeyError`, except
   clearing, which then does nothing and returns `None`, and taking a view, which returns `None`.

## R4. Streaks and the allowance

1. Every retry uses one of the retries the entry's pool allows.
2. The retries an entry may use make up its allowance for a streak. A streak begins when a
   failure is recorded for a pair that has no entry or a cleared one, and it ends when the entry is
   cleared or exhausted.
3. Because a streak closes whenever its flow succeeds, the retries an entry has used are the cost
   of the streak in progress rather than a lifetime total, and a closed streak returns the entry to
   the full allowance.
4. A failed retry leaves its retry used. Once a streak has used every retry its pool allows, the
   quota stops retrying: the entry is exhausted. Each entry exhausted counts one in the `exhausted`
   tally.
5. The retries left to an open or cleared entry are its pool's `max_retries` minus the retries it
   has used. An exhausted entry, and an entry whose retry no pool of the quota governs, have none
   left.

## R5. Failures

1. Recording a failure gives the pair and the instant of the failure, and returns a view of the
   entry as it stands after the failure. Recording a failure for an entry that is waiting or
   exhausted raises `ValueError`. Each failure recorded counts one in the `failed` tally.
2. When the pair has no entry, or a cleared one, a streak begins: the entry has used no retry.
3. When the entry is running, its retry has failed.
4. In both cases the entry takes the pool that governs its retry, and an entry that is still open
   after the failure is waiting, eligible from the instant of the failure plus the delay before its
   next retry, that is, the delay before retry number `used + 1`, where `used` is the number of
   retries the entry has used, a failed retry included.

## R6. Starting retries

1. Starting gives the pair and an instant. When a retry may start for the entry at that instant,
   it starts and the call returns `True`; otherwise nothing changes and the call returns `False`.
2. A retry may start for an entry when all of these hold:
   1. the entry is waiting;
   2. it is eligible as at that instant, meaning its `eligible_at` is not later than the instant;
   3. the capacity left to its pool in the window that contains that instant is at least the
      cost of the entry's retry.
3. Starting a retry uses one retry, makes the entry running from that instant (its
   `started_at`), uses the cost of the retry from its pool's capacity in that window, and counts
   one in the `started` tally. Starting the last retry a streak allows leaves the entry running,
   like any other start.
4. The capacity left to a pool at an instant is its `capacity` minus the costs of the retries
   started for entries of that pool in the window that contains the instant. Retries started in
   other windows do not count. Entries of every flow share their pool's capacity. Asking for the
   capacity left to a pool the quota does not have raises `KeyError`.
5. The due list at an instant is the list of the pairs for which a retry may start at that
   instant, in the quota's order, where each pair listed counts as started, its cost taken from
   its pool's capacity left, before the next pair is considered. Taking it changes nothing.

## R7. Clearing, releases and forgetting

1. Clearing gives the pair and an instant, and records that the entry's flow succeeded. For an
   entry that is exhausted it raises `ValueError`. Otherwise the streak closes: the entry is
   cleared, has used no retry, is eligible from that instant, and has no `started_at`; the call
   returns a view of it. Clearing an entry that was open counts one in the `cleared` tally.
2. Releasing a running entry hands back the retry it is running: it ended with neither a success
   nor a failure. The entry has used one retry fewer, and is waiting, eligible from the instant of
   the release. The pool capacity the retry used stays used. Each release counts one in the
   `released` tally, and the call returns a view of the entry. Releasing an entry that is not
   running raises `ValueError`.
3. Forgetting a pair removes its entry, whatever its stage.
4. Forgetting a flow removes the entry of every pair of that flow, whatever its stage, and returns
   how many entries were removed.
5. Pruning removes every cleared entry and returns how many entries were removed.

## R8. Inspecting the quota

1. A view reports an entry's flow, retry, pool (the pool's name, or `None` when no pool of the
   quota governs the retry), stage, retries used, `eligible_at`, and `started_at`, which is the
   instant its retry started while it is running and `None` otherwise, and whether the entry is
   open or closed. A view does not change after it was taken, and assigning to one of its
   attributes raises `AttributeError`.
2. Listing entries returns the pairs, as tuples, in the quota's order, as a new list. The views of
   a flow are views of that flow's entries, in the quota's order, as a new list.
3. The next eligible instant is the earliest `eligible_at` among waiting entries, or `None` when no
   entry is waiting.
4. The summary maps each stage value to the number of entries at that stage. It has exactly those
   four keys.
5. The tallies map `started`, `failed`, `cleared`, `released` and `exhausted` to counts, and have
   exactly those five keys. A new quota has every tally at zero. The tallies returned are a copy.
6. The length of a quota is its number of entries, and a pair is in a quota when the quota has an
   entry for it.
7. A quota may be used from several threads at once; each operation takes effect as a whole.
8. The report at an instant maps the name of each pool, in pool order, to a dict with exactly the
   keys `waiting`, `running`, `cleared` and `exhausted`, the number of the pool's entries at each
   stage, `used`, the retries used by the pool's open entries added together, and
   `capacity_left`, the capacity left to the pool at that instant. An entry belongs to the pool
   whose name its view reports; entries whose retry no pool governs are in no row.

## R9. Writing the quota down and picking it up

1. Writing a quota down produces bytes. Reading those bytes back, with pools and an instant,
   produces a new quota made from the pools given to the read; the pools the written quota had are
   not used.
2. A picked-up quota has the same entries in the same order. An entry that was closed comes back
   closed at the same stage. A waiting entry keeps its `eligible_at`. Each entry whose retry is
   governed by a pool given to the read takes that pool.
3. What a streak has used, it has used. The retries an entry used before the quota was written
   are carried across unchanged, and no entry is handed back a retry it had already used.
4. Nothing is running in a picked-up quota. A retry that was running when the quota was written
   was never answered by a success or a failure: its entry goes back to waiting, eligible from the
   instant of the read.
5. An entry whose retry no pool given to the read governs comes back closed.
6. The capacity a pool had used in a window is carried across when the instant of the read falls
   in that same window and a pool given to the read has the same name and the same `window`. In
   every other case a picked-up pool has used none of its capacity.
7. A picked-up quota starts its tallies at zero.
8. Reading raises `taskflow.exceptions.InvalidFormat` for anything that is not exactly what
   writing produced, whether it is not bytes, unrelated, truncated, extended, or has any byte
   altered.

## R10. Engines

1. The action engines accept a `retry_quota` option (for example
   `taskflow.engines.load(flow, retry_quota=quota)`). An engine keeps it in its `retry_quota`
   property, which is `None` when the option was not given. Creating an engine raises `TypeError`
   when the option is given and is neither `None` nor a `RetryQuota`.
2. A retry controller is governed when the engine running it has a quota and that quota governs
   the controller's name. A controller that is not governed behaves exactly as it does today, and
   an engine without a quota behaves exactly as it does today.
3. The flow of a governed controller is the uuid of the engine's flow detail
   (`engine.storage.flow_uuid`). The instants the engine gives the quota are read from
   `time.time()`.
4. Every time the engine is about to execute a governed controller, the first time included, it
   looks at the controller's entry:
   1. when there is no entry, or the entry is cleared or running, the controller executes;
   2. when the entry is exhausted, the controller does not execute: its execution fails with
      `RetryQuotaExhausted` with reason `"exhausted"`;
   3. when the entry is waiting, the engine waits until its `eligible_at` and then starts a
      retry at the current instant; when the retry does not start, the controller does not
      execute: its execution fails with `RetryQuotaExhausted` with reason `"no_capacity"`.
   A failed execution of a controller is handled as the engine handles it today, so a flow whose
   controller is refused ends reverted and running the engine raises the `RetryQuotaExhausted`.
5. When the engine asks a governed controller what to do about a failure in its subflow:
   1. when the controller decides `RETRY` and its entry is waiting, the failure is not recorded
      again and the decision stays `RETRY`;
   2. when the controller decides `RETRY` and its entry is exhausted, the decision becomes
      `REVERT`;
   3. when the controller decides `RETRY` otherwise, a failure is recorded; when the entry is
      still open after it, the decision stays `RETRY`, otherwise it becomes `REVERT`;
   4. when the controller decides anything else, its decision stands, and its entry is released
      if it is running.
6. When a run of the engine ends with the flow in the `SUCCESS` state, every governed controller
   of the flow whose entry is open is cleared. When a run ends in any other state, every governed
   controller of the flow whose entry is running is released.
7. `RetryQuotaExhausted` is a `taskflow.exceptions.ExecutionFailure` and carries the `retry` (the
   controller's name), the `flow` and the `reason`.
8. One quota may be given to several engines, and used by any number of flows at the same time.

## Interface

# Interface

## Module `taskflow.types.quota`

The module's `__all__` is exactly `QuotaPool`, `QuotaStage`, `QuotaView` and `RetryQuota`.

### `QuotaStage`

```python
class QuotaStage(str, enum.Enum):
    WAITING = "waiting"
    RUNNING = "running"
    CLEARED = "cleared"
    EXHAUSTED = "exhausted"
```

### `QuotaPool`

```python
class QuotaPool:
    def __init__(
        self,
        name: str,
        retries: Iterable[str],
        max_retries: int = 3,
        capacity: int = 10,
        window: int | float = 60,
        delay: int | float = 1,
        max_delay: int | float = 60,
        costs: Mapping[str, int] | None = None,
    ) -> None: ...

    name: str                      # read-only
    retries: tuple[str, ...]       # read-only
    max_retries: int               # read-only
    capacity: int                  # read-only
    window: int | float            # read-only
    delay: int | float             # read-only
    max_delay: int | float         # read-only
    costs: dict[str, int]          # read-only; a new dict on every access

    def cost_of(self, retry: str) -> int: ...
    def delay_before(self, retry: int) -> int | float: ...
    def window_of(self, now: int | float) -> int: ...
    def __eq__(self, other: object) -> bool: ...
    def __hash__(self) -> int: ...
```

### `QuotaView`

```python
class QuotaView:
    flow: str
    retry: str
    pool: str | None
    stage: QuotaStage
    used: int
    eligible_at: int | float
    started_at: int | float | None

    @property
    def is_open(self) -> bool: ...
    @property
    def is_closed(self) -> bool: ...
```

### `RetryQuota`

```python
class RetryQuota:
    def __init__(self, pools: Iterable[QuotaPool] = ()) -> None: ...

    @property
    def pools(self) -> tuple[QuotaPool, ...]: ...
    def pool(self, name: str) -> QuotaPool | None: ...
    def pool_for(self, retry: str) -> QuotaPool | None: ...
    def governs(self, retry: str) -> bool: ...

    def fail(self, flow: str, retry: str, now: int | float) -> QuotaView: ...
    def start(self, flow: str, retry: str, now: int | float) -> bool: ...
    def clear(self, flow: str, retry: str, now: int | float) -> QuotaView | None: ...
    def release(self, flow: str, retry: str, now: int | float) -> QuotaView: ...
    def forget(self, flow: str, retry: str) -> None: ...
    def forget_flow(self, flow: str) -> int: ...
    def prune(self) -> int: ...

    def view(self, flow: str, retry: str) -> QuotaView | None: ...
    def views(self, flow: str) -> list[QuotaView]: ...
    def retries_left(self, flow: str, retry: str) -> int: ...
    def capacity_left(self, pool: str, now: int | float) -> int: ...
    def entries(self) -> list[tuple[str, str]]: ...
    def due(self, now: int | float) -> list[tuple[str, str]]: ...
    def next_eligible(self) -> int | float | None: ...
    def summary(self) -> dict[str, int]: ...
    def tallies(self) -> dict[str, int]: ...
    def report(self, now: int | float) -> dict[str, dict[str, int]]: ...
    def __len__(self) -> int: ...
    def __contains__(self, pair: object) -> bool: ...

    def write(self) -> bytes: ...
    @classmethod
    def read(
        cls, data: bytes, pools: Iterable[QuotaPool], now: int | float
    ) -> "RetryQuota": ...
```

- `summary()` keys: `"waiting"`, `"running"`, `"cleared"`, `"exhausted"`.
- `tallies()` keys: `"started"`, `"failed"`, `"cleared"`, `"released"`, `"exhausted"`.
- `report(now)` row keys: `"waiting"`, `"running"`, `"cleared"`, `"exhausted"`, `"used"`,
  `"capacity_left"`.
- `pair` in `__contains__` is a `(flow, retry)` tuple.

## Module `taskflow.exceptions`

```python
class RetryQuotaExhausted(ExecutionFailure):
    def __init__(
        self, retry: str, flow: str, reason: str, cause: Exception | None = None
    ) -> None: ...

    retry: str
    flow: str
    reason: str      # "exhausted" or "no_capacity"
```

## Engines

- Engine option `retry_quota`: `RetryQuota | None`, default `None`, accepted by the action
  engines (`"serial"`, `"parallel"`), for example through
  `taskflow.engines.load(flow, retry_quota=quota)`.
- `ActionEngine.retry_quota` (property) `-> RetryQuota | None`.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
