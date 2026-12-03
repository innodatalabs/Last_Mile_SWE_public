## Role

You are a senior python engineer working in the `SQLMesh/sqlmesh` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Paced, bounded grant syncing for model tables and views

Models can declare `grants` -- which privileges each role or user should hold on the table or
view a model produces. Whenever SQLMesh creates, migrates or promotes such an object, the
snapshot evaluator compares the declared grants with what the warehouse reports and issues the
`GRANT` and `REVOKE` statements that close the gap.

That works while every grantee exists and the warehouse's access-control service answers. It
goes wrong for teams that manage roles separately from their data, or whose permissions service
is slow or rate-limited:

- One failed sync -- a role that has not been created yet, a permission service that times
  out, a grantee that was renamed -- fails the whole table creation or promotion. The data is
  in place, but the plan or run that built it is reported as failed, and the next run fails
  the same way.
- A grant that can never succeed is attempted again on every run, forever, and nobody is
  told that it has stopped working.
- Every object built in a run is synced at once. On warehouses that bill or throttle access
  control statements, a large deployment cannot control how much grant work one run issues,
  nor spread it over time.

The project needs a grant ledger: an optional, configurable memory of the grant syncs of the
objects SQLMesh builds, consulted by the snapshot evaluator. Instead of failing a creation or
promotion, a sync that fails is recorded and tried again later. Each target gets a limited
number of tries, waits longer after each failure, and is given up on -- with a warning -- when
it keeps failing, until an operator revives it. A target whose grants were applied is checked again only when it is due, or when it is
created, migrated or promoted again. Models are grouped into lanes by name pattern, each with its own
limits, including how much grant work a lane may start per window, measured by the number of
privilege and grantee pairs a sync applies; a project can also cap the syncs of a single round.

The ledger is kept in a file between runs, so each run carries on where the previous one left
off. Operators can inspect the ledger, run a round of syncs, revive a target, or forget it from
the command line.

The decision logic must be deterministic: it never reads the clock itself, so its behaviour can
be tested without waiting.

## Requirements (observable behavior)

# Requirements

All names used below are defined in the interface document. Instants (`now`,
`eligible_at`, `started_at`, `recheck_at`) and durations (`retry_after`, `recheck_after`,
`window`) are integers in milliseconds; the ledger never reads a clock.

## R1. Lanes

1. A grant lane has a name and five limits: `tries` (default 3), `retry_after` (default
   300000), `recheck_after` (default 86400000), `allowance` (default 100) and `window`
   (default 3600000).
2. Creating a lane raises `ValueError` when the name is not a non-empty string, when a
   limit is not an integer (`bool` is not accepted), when `tries`, `allowance` or `window`
   is below 1, or when `retry_after` or `recheck_after` is negative. No other relation
   between the limits is required.
3. A lane is immutable: assigning to one of its fields raises `AttributeError`. Two lanes
   with the same name and limits are equal.
4. `delay(used)` is the wait a lane imposes after a failed sync, for a series that has used
   `used` tries: `retry_after` multiplied by 2 raised to the power `used - 1`, but never
   more than `recheck_after`. It raises `ValueError` when `used` is not an integer of at
   least 1 (`bool` is not accepted).
5. A lane's windows are the spans of `window` milliseconds that start at the multiples of
   `window`: the window that contains an instant `t` runs from `t - t % window` (Python's
   `%`) up to, but not including, that instant plus `window`.

## R2. Rules

1. Grant rules hold a sequence of lanes and a sequence of routes. A route is a pair
   `(pattern, lane name)`; any sequence of exactly two items other than a string is
   accepted as a route.
2. Creating rules raises `ValueError` when an item of the lanes is not a `GrantLane`, when
   two lanes have the same name, when a route is not a pair, when a route's pattern is not
   a non-empty string, or when a route names a lane that is not one of the lanes.
3. `lanes` returns the lanes in the order given, and `routes` returns the routes in the
   order given, each as a tuple `(pattern, lane name)`.
4. `lane(name)` returns the lane with that name and raises `KeyError` when there is none.
5. The lane of a model is the lane named by the first route whose pattern matches the
   model's name, where matching is `fnmatch.fnmatchcase(name, pattern)`. When no route
   matches, the model has no lane and is not covered by the rules. `lane_for` returns the
   lane of a model, or `None`.
6. Rules with the same lanes in the same order and the same routes in the same order are
   equal. Rules created with no arguments have no lanes and cover no model.

## R3. Entries

1. A ledger keeps entries. An entry belongs to one target -- the table or view grants are
   synced onto -- named by a non-empty string. The ledger keeps at most one entry per
   target. An entry carries the name of the model it was enlisted for, the grants the
   target should hold (a dict mapping each privilege to a list of grantees, all non-empty
   strings, in the order given), a kind (a non-empty string) and a gateway (a string, or
   `None`).
2. The weight of an entry is the number of privilege and grantee pairs in its grants (the
   sum of the lengths of its lists of grantees), and 1 when that number is 0.
3. An entry's stage is `current`, `pending` or `syncing`, which are open, or `abandoned`,
   which is closed. A pending or syncing entry has a series in progress (R4); a current
   entry has none.
4. A ledger created without rules uses
   `GrantRules((GrantLane("default"),), (("*", "default"),))`. Creating a ledger with
   anything other than `GrantRules` or `None` raises `ValueError`.
5. The lane of an entry is the lane of its model under the ledger's rules.
6. The ledger's order is ascending by target name.
7. `view` and `tries_left` raise `KeyError` for a target the ledger has no entry for. Every
   operation given an instant that is not an integer (`bool` is not accepted) raises
   `ValueError`. Arguments are checked before entries are looked up or changed: an
   operation given an argument it refuses raises `ValueError` whether or not the ledger has
   an entry for the target, and changes nothing.

## R4. Series and tries

1. A series starts when a target needs its grants synced: when its entry is created (R5),
   when a current entry is enlisted again (R5.4) or is due again (R6.2), and when an
   abandoned entry is revived (R9). It ends when a sync is applied.
2. Every sync the ledger starts uses one of the tries its lane allows (`tries`). The tries
   a target has used belong to its series.
3. Because a series ends whenever a sync is applied, the tries it has used are the cost of
   the series in progress rather than a lifetime total, and an applied sync returns the
   target to its lane's full allowance of tries.
4. A failed sync leaves its try used. Once a series has used every try its lane allows,
   the ledger stops syncing the target: it is abandoned. A target picked for the sync that
   uses its last try is syncing until that sync is settled (R8).
5. An abandoned entry stays abandoned until it is revived or forgotten. Being abandoned
   does not remove its grants.
6. `tries_left(target)` returns, for a current entry, its lane's `tries`; for a pending or
   syncing entry, its lane's `tries` minus the tries its series has used; for an abandoned
   entry, 0.

## R5. Enlisting

1. `enlist(target, model, grants, now, kind="table", gateway=None)` reports that the grants
   of the model should be in place on the target as at `now`. It raises `ValueError` when
   the target or the model is not a non-empty string, when the grants are not a mapping
   whose keys are non-empty strings and whose values are sequences (other than strings) of
   non-empty strings, when the kind is not a non-empty string, or when the gateway is
   neither `None` nor a string. A mapping with no privileges, and a privilege with no
   grantees, are accepted.
2. For a target the ledger has no entry for, whose model the rules do not cover, the ledger
   keeps no entry: `enlist` returns `None` and creates and counts nothing.
3. For a target the ledger has no entry for, whose model the rules cover, the ledger
   creates an entry for that model with a copy of the grants (each list of grantees as a
   list, in the order given), the kind and the gateway, and no try used, pending, eligible
   from `now`, and counts one enlisted.
4. For a target that already has an entry, the entry's grants (a copy, as in R5.3), kind
   and gateway are replaced by the ones given; its model stays the one it was enlisted
   for, and nothing is counted as enlisted. A current entry then becomes pending, eligible
   from `now`, with no try used, and one requested is counted. A pending, syncing or
   abandoned entry changes in no other way.
5. `enlist` returns a view of the entry as it stands afterwards.

## R6. Selecting the syncs that start

1. `select(now, limit=None)` returns the names of the targets whose syncs start at `now`,
   in ascending order. It raises `ValueError` when `limit` is neither `None` nor an integer
   of at least 0 (`bool` is not accepted).
2. First, every current entry whose `recheck_at` is not later than `now` is due again: it
   becomes pending, eligible from its `recheck_at`, with no try used.
3. Then the pending entries eligible as at `now` (their `eligible_at` is not later than
   `now`) are considered one at a time in ascending order of target name. The sync of a
   target starts when all of these hold:
   1. its entry is pending;
   2. it is eligible as at that instant;
   3. its lane has room for its weight in the window that contains the instant: the weight
      its lane has started in that window plus the entry's weight is not more than the
      lane's `allowance`, or its lane has started nothing in that window (R7);
   4. when `limit` is not `None`, fewer than `limit` syncs have started in this call.
4. Starting a sync uses one try, moves the entry to `syncing`, sets its `started_at` to the
   instant, counts the entry's weight against its lane in the window that contains the
   instant, counts one started, and lists the target.
5. A considered entry whose sync does not start counts one deferred and changes in no other
   way. Current, syncing and abandoned entries, and pending entries not yet eligible, are
   not listed, and nothing is counted for them.

## R7. Weight per window

1. The weight of the syncs a lane has started in a window counts against its `allowance`
   for that window. A window starts with nothing counted: what a lane did not use in one
   window is not carried into the next. A start once counted stays counted to its window,
   with the weight the entry had when the sync started, whatever later happens to the
   entry, including when it is settled, enlisted again, revived or forgotten.
2. `allowance_left(lane, now)` returns the lane's `allowance` minus the weight it has
   started in the window that contains `now`, and never below 0. It raises `KeyError` for
   a name that is not one of the lanes.

## R8. Outcomes

1. `settle(target, outcome, now)` reports how the sync of the target ended at `now`. It
   raises `ValueError` when the target is not a non-empty string or the outcome is not a
   `GrantOutcome`. It then raises `KeyError` when the ledger has no entry for the target,
   and `ValueError` when its entry is not syncing.
2. `APPLIED`: the grants are in place. The series ends: the entry is current, has no try
   used, its `recheck_at` is `now` plus its lane's `recheck_after`, and one applied is
   counted.
3. `FAILED`: the sync failed. One failed is counted and the try stays used. If the series
   has now used every try its lane allows, the entry is abandoned (R4.4) and one abandoned
   is counted. Otherwise the entry is pending, eligible from `now` plus its lane's `delay`
   of the tries its series has used.
4. `SKIPPED`: the sync did not take place. The try it took is given back, the entry is
   pending, eligible from `now`, and one skipped is counted.
5. `settle` returns a view of the entry as it stands afterwards.

## R9. Reviving and forgetting

1. `revive(target, now)` gives an abandoned entry a new series: no try used, pending,
   eligible from `now`, keeping its grants. It counts one revived and returns `True`. For an
   entry at any other stage, or a target the ledger has no entry for, it returns `False` and
   changes and counts nothing.
2. `forget(target)` removes the target's entry, whatever its stage, and returns `True`.
   Forgetting a target the ledger has no entry for returns `False`. Forgetting counts
   nothing. A sync in progress whose entry was forgotten can no longer be settled.
3. `revive` and `forget` raise `ValueError` when the target is not a string.

## R10. Inspecting the ledger

1. A view reports an entry's target, its model, the name of its lane, its stage, the tries
   its series has used, its weight, its `eligible_at`, its `started_at`, its `recheck_at`,
   its grants, its kind, its gateway, and whether it is open or closed. A pending entry has
   an `eligible_at` only, a syncing entry a `started_at` only, a current entry a
   `recheck_at` only, and an abandoned entry none of the three (each missing one is
   `None`). The tries reported for an abandoned entry are the ones its series had used when
   it was abandoned. A view is immutable: assigning to one of its fields raises
   `AttributeError`. A view does not change when the ledger does, and its grants are a
   copy: changing them does not change the ledger. Two views with the same fields are
   equal.
2. `views()` returns a view of every entry in the ledger's order; `abandoned()` returns the
   views of the abandoned entries only, in the ledger's order. Both return new lists.
3. The next due instant is the earliest of the `eligible_at` of the pending entries and the
   `recheck_at` of the current entries, or `None` when there is no pending or current
   entry. Syncing and abandoned entries do not take part.
4. The summary maps each stage value (`"current"`, `"pending"`, `"syncing"`,
   `"abandoned"`) to the number of entries at that stage. It has exactly those four keys.
5. The tallies map `"enlisted"`, `"requested"`, `"started"`, `"deferred"`, `"applied"`,
   `"failed"`, `"skipped"`, `"abandoned"` and `"revived"` to counts, and have exactly those
   nine keys. A new ledger has every tally at zero. The tallies returned are a copy.
6. The length of the ledger is its number of entries. A target is in the ledger when the
   ledger has an entry for it; anything else is not in the ledger.

## R11. Writing the ledger down and picking it up

1. Writing a ledger down produces bytes and does not change the ledger. Reading those bytes
   back, with rules and an instant, produces a new ledger that uses the rules given to the
   read (its `rules` is that same object); whatever rules the written ledger had are not
   used. Reading raises `ValueError` when the rules are not `GrantRules` or the instant is
   not an integer (`bool` is not accepted). Writing the same ledger always produces the same
   bytes.
2. A picked-up ledger has the same entries, each with its model, its grants in their order,
   its kind and its gateway.
3. What a series has used, it has used. The tries a target's series had used before the
   ledger was written down are carried across unchanged, and no series is given back a try
   it had already used.
4. Nothing is in flight once a ledger has been written down: an entry that was syncing is no
   longer syncing, and is eligible again from the instant of the read.
5. Pending entries keep the instant they are eligible from. Current entries stay current
   with the instant they are due again, and abandoned entries stay abandoned, whatever the
   lanes given to the read allow.
6. The entries whose models the rules given to the read do not cover are dropped. An entry
   whose model those rules route to another lane than before belongs to that lane now.
7. A picked-up ledger starts its tallies at zero, and nothing is counted against its lanes
   in any window; picking up counts nothing.
8. Reading raises `ValueError` for any data that is not exactly what writing produced,
   whether it is unrelated, truncated, extended, or has any byte altered.

## R12. The grant store

1. `GrantStore(rules, path=None, clock=clock)` keeps a ledger, in memory when `path` is
   `None` and in the file at `path` otherwise. It exposes `rules`, `path` (a
   `pathlib.Path`, or `None`) and `clock` (a callable returning the current instant) as
   attributes. Creating a store with rules that are not `GrantRules` raises `ValueError`.
   Creating a store reads nothing.
2. `ledger` is the store's ledger. The first time it is used, a store without a path
   creates a new ledger with the store's rules. A store with a path reads its clock once and
   picks up the ledger from the file (R11) with the store's rules at that instant; when the
   file does not exist, or `GrantLedger.read` raises `ValueError` for its content, it is a
   new ledger with the store's rules. Either way the ledger's `rules` is the store's `rules`
   object. Afterwards `ledger` is that same object.
3. `save()` replaces the file's content with what writing the store's ledger produces,
   creating missing parent directories. For a store without a path it does nothing.
4. `views()` returns the views of the store's ledger, without writing anything.
5. `revive(target)` revives the target (R9.1) at the instant its clock returns; when that
   returns `True` it saves and returns `True`, otherwise it returns `False` and writes
   nothing. `forget(target)` forgets the target (R9.2), saves and returns `True` when the
   ledger had an entry for it; otherwise it returns `False` and writes nothing.
6. `clock()` returns the current time as integer milliseconds since the epoch, and is the
   default clock of a store.

## R13. Configuration

1. The project configuration `Config` has a field `grant_sync`, a `GrantSyncConfig` or
   `None` (the default). A `GrantSyncConfig` has the fields `path` (default `None`), `lanes`
   (default empty), `routes` (default empty) and `max_syncs` (default `None`). `lanes` maps
   a lane name to a `GrantLaneConfig`, whose fields `tries`, `retry_after`,
   `recheck_after`, `allowance` and `window` have the defaults of R1.1; `None` instead of a
   lane's mapping is read as a `GrantLaneConfig` with every limit at its default. `routes`
   maps a pattern to a lane name. `max_syncs` is `None` or an integer; a negative
   `max_syncs` is refused when the configuration is created.
2. `GrantRules.from_config(config)` builds rules from a `GrantSyncConfig`: one lane per
   entry of `lanes`, with that entry's limits, and one route per entry of `routes`, both in
   the configuration's order. When `lanes` and `routes` are both empty it returns the
   default rules of R3.4. It raises `ValueError` when the argument is not a
   `GrantSyncConfig`, and whenever the lanes or rules cannot be created (R1.2, R2.2).

## R14. Syncing grants in the snapshot evaluator

1. `SnapshotEvaluator` accepts the keyword arguments `grant_store`, a `GrantStore` or `None`
   (the default), and `max_syncs`, `None` (the default) or an integer of at least 0 (`bool`
   is not accepted); anything else raises `ValueError`. It exposes both, as given, as the
   attributes `grant_store` and `max_syncs`. The evaluator returned by `set_correlation_id`
   has the same `grant_store` object and the same `max_syncs`.
2. Without a store, grants are synced exactly as today.
3. With a store, whenever the evaluator would sync a model's grants onto a table or view --
   in exactly the cases it does today -- it enlists instead, with an instant from the
   store's clock: the target is the name of the table or view the grants would be synced
   onto, as the evaluator names it today (for a physical table, the snapshot's
   `table_name()`; for a view of an environment, that view's qualified name); the model is
   the model's `name`; the grants are the model's grants; the kind is the value of the
   `DataObjectType` the grants would be synced with (for example `"table"` or `"view"`);
   and the gateway is the key under which the evaluator's `adapters` hold the adapter that
   would sync them. When `enlist` returns `None`, the grants are synced as today. Otherwise
   `sync_grants()` is called, and the outcome of a grant sync no longer fails the creation,
   migration or promotion.
4. `sync_grants()` returns an empty list, and syncs nothing, when the evaluator has no
   store. Otherwise every instant it gives the ledger is what the store's clock returns at
   that moment, and, in this order:
   1. the store is saved, `select` is called with `max_syncs` as its `limit`, and the store
      is saved again before any sync;
   2. each listed target is synced, in the order listed: the adapter `get_adapter` returns
      for the entry's gateway (for a gateway of `None` or `""`, the evaluator's default
      adapter) is asked to `sync_grants_config` with
      `exp.to_table(target, dialect=<that adapter's dialect>)`, the entry's grants and
      `DataObjectType(<the entry's kind>)`; the target is then settled `APPLIED` when that
      returned, and `FAILED` when any `Exception` was raised on the way, including when the
      gateway is a non-empty name that is not one of the evaluator's or the kind is not a `DataObjectType` value (in
      which cases no adapter is asked);
   3. the store is saved;
   4. for every target that a settlement in this call abandoned, the console's
      `log_warning` (`sqlmesh.core.console.get_console()`) is called with the message
      `Grants on '<target>' were abandoned after <used> tries.`, where `<used>` is the tries
      its series has used.

   It returns the listed targets, in the order listed.

## R15. The project and the command line

1. `Context.grant_store` is `None` when the project's `grant_sync` is `None`. Otherwise it
   is a store with the rules `GrantRules.from_config` builds from that configuration and the
   default clock, at its `path` when that is given -- a relative path is relative to the
   project directory, `Context.path` -- and otherwise at the file `grant_ledger` in
   `Context.cache_dir`. Every access returns the same store. The property can be assigned a
   `GrantStore` or `None`, after which it returns what was assigned; assigning anything else
   raises `ValueError`.
2. The context's snapshot evaluator is created, on first use, with the context's
   `grant_store` at that time as `grant_store`, and the configuration's `max_syncs` as `max_syncs` (`None` when the
   project's `grant_sync` is `None`).
3. `Context.grant_views()` returns the views of the store, or an empty list when the context
   has no store. `Context.revive_grants(target)` and `Context.forget_grants(target)` pass
   the target to the store's `revive` and `forget` and return what they return, or `False`
   when the context has no store. `Context.sync_grants()` returns what the snapshot
   evaluator's `sync_grants()` returns, or an empty list when the context has no store.
4. The command `sqlmesh grants` does not load the project's models. Without a store it
   prints `The project has no grant ledger.` With `--revive TARGET` it prints
   `Grant syncs of 'TARGET' will resume.` when `Context.revive_grants` returns `True` and
   `'TARGET' is not abandoned.` otherwise; with `--forget TARGET` it prints
   `Forgot 'TARGET'.` when `Context.forget_grants` returns `True` and
   `'TARGET' has no grant ledger entry.` otherwise; with `--sync` it prints
   `Started <n> grant syncs.`, where `<n>` is the number of targets `Context.sync_grants`
   returned. With none of the three options it prints one line per view, in the ledger's
   order, `<target>: <stage value> (<used> of <tries> tries used, lane <lane>)`, where
   `<tries>` is the `tries` of the entry's lane, or `No grant ledger entries.` when there
   are none.

## Interface

# Interface

## New module `sqlmesh/core/snapshot/grant_ledger.py`

```python
from enum import Enum
import typing as t
from pathlib import Path


class GrantStage(Enum):
    CURRENT = "current"
    PENDING = "pending"
    SYNCING = "syncing"
    ABANDONED = "abandoned"

    @property
    def is_open(self) -> bool: ...          # every stage but ABANDONED


class GrantOutcome(Enum):
    APPLIED = "applied"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class GrantLane:
    name: str
    tries: int = 3
    retry_after: int = 300000
    recheck_after: int = 86400000
    allowance: int = 100
    window: int = 3600000

    def delay(self, used: int) -> int: ...


class GrantRules:
    def __init__(
        self,
        lanes: t.Iterable[GrantLane] = (),
        routes: t.Iterable[t.Sequence[str]] = (),
    ): ...

    @property
    def lanes(self) -> t.Tuple[GrantLane, ...]: ...
    @property
    def routes(self) -> t.Tuple[t.Tuple[str, str], ...]: ...
    def lane(self, name: str) -> GrantLane: ...
    def lane_for(self, model: str) -> t.Optional[GrantLane]: ...
    def __eq__(self, other: object) -> bool: ...

    @classmethod
    def from_config(cls, config: "GrantSyncConfig") -> "GrantRules": ...


@dataclass(frozen=True)
class GrantView:
    target: str
    model: str
    lane: str                                # the name of the entry's lane
    stage: GrantStage
    used: int                                # tries its series has used (R10.1)
    weight: int                              # R3.2
    eligible_at: t.Optional[int]
    started_at: t.Optional[int]
    recheck_at: t.Optional[int]
    grants: t.Dict[str, t.List[str]]
    kind: str
    gateway: t.Optional[str]

    @property
    def is_open(self) -> bool: ...
    @property
    def is_closed(self) -> bool: ...


class GrantLedger:
    def __init__(self, rules: t.Optional[GrantRules] = None): ...

    @property
    def rules(self) -> GrantRules: ...

    def enlist(
        self,
        target: str,
        model: str,
        grants: t.Mapping[str, t.Sequence[str]],
        now: int,
        kind: str = "table",
        gateway: t.Optional[str] = None,
    ) -> t.Optional[GrantView]: ...
    def select(self, now: int, limit: t.Optional[int] = None) -> t.List[str]: ...
    def settle(self, target: str, outcome: GrantOutcome, now: int) -> GrantView: ...
    def revive(self, target: str, now: int) -> bool: ...
    def forget(self, target: str) -> bool: ...

    def view(self, target: str) -> GrantView: ...
    def views(self) -> t.List[GrantView]: ...
    def abandoned(self) -> t.List[GrantView]: ...
    def tries_left(self, target: str) -> int: ...
    def allowance_left(self, lane: str, now: int) -> int: ...
    def next_due(self) -> t.Optional[int]: ...
    def summary(self) -> t.Dict[str, int]: ...
    def tallies(self) -> t.Dict[str, int]: ...
    def __len__(self) -> int: ...
    def __contains__(self, target: object) -> bool: ...

    def write(self) -> bytes: ...
    @classmethod
    def read(cls, data: bytes, rules: GrantRules, now: int) -> "GrantLedger": ...


def clock() -> int: ...


class GrantStore:
    rules: GrantRules
    path: t.Optional[Path]
    clock: t.Callable[[], int]

    def __init__(
        self,
        rules: GrantRules,
        path: t.Optional[t.Union[str, "os.PathLike"]] = None,
        clock: t.Callable[[], int] = clock,
    ): ...

    @property
    def ledger(self) -> GrantLedger: ...
    def save(self) -> None: ...
    def views(self) -> t.List[GrantView]: ...
    def revive(self, target: str) -> bool: ...
    def forget(self, target: str) -> bool: ...
```

## New module `sqlmesh/core/config/grant_sync.py`

Both classes are also exported from `sqlmesh.core.config`.

```python
class GrantLaneConfig(BaseConfig):
    tries: int = 3
    retry_after: int = 300000
    recheck_after: int = 86400000
    allowance: int = 100
    window: int = 3600000


class GrantSyncConfig(BaseConfig):
    path: t.Optional[str] = None
    lanes: t.Dict[str, GrantLaneConfig] = {}
    routes: t.Dict[str, str] = {}
    max_syncs: t.Optional[int] = None
```

In YAML:

```yaml
grant_sync:
  path: state/grants.bin        # optional
  max_syncs: 20                 # optional
  lanes:
    reporting: {tries: 4, retry_after: 60000, allowance: 40}
  routes:
    'reporting.*': reporting
```

## Changes to existing code

```python
# sqlmesh/core/config/root.py
class Config(BaseConfig):
    grant_sync: t.Optional[GrantSyncConfig] = None


# sqlmesh/core/snapshot/evaluator.py
class SnapshotEvaluator:
    grant_store: t.Optional[GrantStore]
    max_syncs: t.Optional[int]

    def __init__(
        self,
        adapters: EngineAdapter | t.Dict[str, EngineAdapter],
        ddl_concurrent_tasks: int = 1,
        selected_gateway: t.Optional[str] = None,
        grant_store: t.Optional[GrantStore] = None,
        max_syncs: t.Optional[int] = None,
    ): ...

    def sync_grants(self) -> t.List[str]: ...


# sqlmesh/core/context.py
class GenericContext:
    @property
    def grant_store(self) -> t.Optional[GrantStore]: ...
    @grant_store.setter
    def grant_store(self, store: t.Optional[GrantStore]) -> None: ...

    def grant_views(self) -> t.List[GrantView]: ...
    def revive_grants(self, target: str) -> bool: ...
    def forget_grants(self, target: str) -> bool: ...
    def sync_grants(self) -> t.List[str]: ...
```

```
# sqlmesh/cli/main.py
sqlmesh grants [--revive TARGET] [--forget TARGET] [--sync]
```

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
