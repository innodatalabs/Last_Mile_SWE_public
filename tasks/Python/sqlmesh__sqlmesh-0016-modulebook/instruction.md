## Role

You are a senior python engineer working in the `SQLMesh/sqlmesh` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Isolated, bounded and paced Python model imports

SQLMesh loads a project's Python models by importing every Python file in its `models`
directory. These files are ordinary Python modules, and teams use that freedom: a module reads a
schema registry to declare its columns, asks a secrets manager for a setting, or parses a large
specification file. Today a module whose import raises fails the whole load, so one model file
that depends on a service that is down makes every command that loads the project fail -- plans,
renders, tests, notebooks -- and a module that can never be imported keeps failing them, while
nothing limits how often an expensive or failing module is imported again.

The project needs an optional, configurable module book that the loader consults for its Python
model files. Model files are grouped into lanes by path pattern. A covered file whose import
raises no longer fails the load: its models are left out of the project, the failure is recorded,
and the file is imported again on a later load, with a limited number of tries, a wait that
doubles with every failure, and holding back (with a warning) when it keeps failing, until an
operator releases it. An import that completes restores the full allowance. Each lane limits how
many re-attempts it makes in a window of time. While any covered file's models are missing from
the project, plans are refused, so a missing model is never mistaken for a deleted one.

The book is kept in a file between commands, so each command carries on where the previous one
left off, whatever the next command's configuration says. Operators can inspect it, release a
held file or forget one from the command line. The decision logic never reads the clock itself,
so it can be tested without waiting.

## Requirements (observable behavior)

# Requirements

All names used below are defined in the interface document. Instants (`now`, `eligible_at`,
`started_at`) and durations (`retry_after`, `ceiling`, `window`) are integers in milliseconds;
the book never reads a clock.

## R1. Lanes

1. A module lane has a name and five limits: `tries` (default 3), `retry_after` (default 30000),
   `ceiling` (default 600000), `retries` (default 5) and `window` (default 3600000).
2. Creating a lane raises `ValueError` when the name is not a non-empty string, when a limit is
   not an integer (`bool` is not accepted), when `tries`, `retries` or `window` is below 1, or
   when `retry_after` or `ceiling` is negative. No other relation between the limits is required.
3. A lane is immutable: assigning to one of its fields raises `dataclasses.FrozenInstanceError`
   (an `AttributeError`). Two lanes with the same name and limits are equal.
4. `delay(used)` is the wait a lane imposes after a broken import, for a series that has used
   `used` tries: `retry_after` multiplied by 2 to the power `used - 1`, but never more than
   `ceiling`. It raises `ValueError` when `used` is not an integer of at least 1 (`bool` is not
   accepted).

## R2. Rules

1. Module rules hold a sequence of lanes, a sequence of routes and a default. A route is a pair
   `(pattern, lane name)`; any sequence of exactly two items other than a string is accepted as a
   route. The default is a lane name or `None`.
2. Creating rules raises `ValueError` when an item of the lanes is not a `ModuleLane`, when two
   lanes have the same name, when a route is not a pair, when a route's pattern is not a
   non-empty string, when a route names a lane that is not one of the lanes, or when the default
   is neither `None` nor the name of one of the lanes.
3. `lanes` returns the lanes in the order given, `routes` returns the routes in the order given,
   each as a tuple `(pattern, lane name)`, and `default` returns the default.
4. `lane(name)` returns the lane with that name and raises `KeyError` when there is none.
5. The lane of a model file is the lane named by the first route whose pattern matches the file's
   key (R3.1), where matching is `fnmatch.fnmatchcase(key, pattern)`; when no route matches, it
   is the default lane; when there is no default either, the file has no lane and is not covered
   by the rules. `lane_for(key)` returns the lane of a file, or `None`. It raises `ValueError`
   when the key is not a string.
6. Rules with the same lanes in the same order, the same routes in the same order and the same
   default are equal; rules that differ in any of these are not equal. Rules created with no
   arguments have no lanes and cover no file.

## R3. Model files

1. A book keeps entries. An entry belongs to one Python model file, by its key: the file's path
   relative to the project directory, with `/` as the separator, for example
   `models/registry_orders.py`. The book keeps at most one entry per key.
2. An entry's stage is `pending` or `importing`, which are open, or `held`, which is closed.
3. A book created without rules uses `ModuleRules((ModuleLane("default"),), (), "default")`.
   Creating a book with anything other than `ModuleRules` or `None` raises `ValueError`.
4. The lane of an entry is the lane of its key under the book's rules.
5. The book's order is ascending by key.
6. `view` and `tries_left` raise `KeyError` for a key the book has no entry for. Every operation
   given an instant that is not an integer (`bool` is not accepted) raises `ValueError`.
   Arguments are checked before entries are looked up or changed: an operation given an argument
   it refuses raises `ValueError` whether or not the book has an entry for the key, and changes
   nothing.

## R4. Series and tries

1. A series starts when an entry is created (R5) and when a held entry is released (R9). It ends
   when an import is productive. `LOADED` and `EMPTY` are productive: the file was imported to the
   end, whether or not it defined a model.
2. Every import the book starts uses one of the tries its lane allows (`tries`). The tries a file
   has used belong to its series.
3. Because a series ends whenever an import is productive, the tries it has used are the cost of
   the series in progress rather than a lifetime total, and a productive import returns the file
   to its lane's full allowance of tries.
4. A broken import leaves its try used. Once a series has used every try its lane allows, the
   book stops importing the file: it is held. A file picked for the import that uses its last try
   is importing until that import is settled (R8).
5. A held entry stays held until it is released or forgotten.
6. `tries_left(key)` returns, for a pending or importing entry, its lane's `tries` minus the tries
   its series has used; for a held entry, 0.

## R5. Enlisting

1. `enlist(key, now)` reports that the model file `key` is due to be imported as at `now`. It
   raises `ValueError` when the key is not a non-empty string.
2. When the book has an entry for the key, `enlist` changes and counts nothing.
3. For a key the book has no entry for, whose file the rules do not cover, the book keeps no
   entry: `enlist` returns `None` and creates and counts nothing.
4. For a key the book has no entry for, whose file the rules cover, the book creates an entry
   with no try used, pending, eligible from `now`, with no outcome, and counts one enlisted.
5. Except in the case of R5.3, `enlist` returns a view of the entry as it stands afterwards.

## R6. Selecting the imports that start

1. `select(now)` returns the keys of the model files whose imports start at `now`, in the book's
   order.
2. The pending entries that are eligible as at `now` (their `eligible_at` is not later than
   `now`) are considered one at a time in the book's order. The import of a file starts when all
   of these hold:
   1. its entry is pending;
   2. it is eligible as at that instant;
   3. when its series has used one or more tries, its lane has at least one re-attempt left in
      the window of that instant (R7), counting the re-attempts started in this call.
3. Starting an import uses one try, moves the entry to `importing`, sets its `started_at` to the
   instant, counts one started, and lists the key. When the series had used one or more tries
   before the import started, the import is a re-attempt and also uses one of its lane's
   re-attempts (R7.3).
4. A considered entry whose import does not start counts one deferred and changes in no other
   way. Importing and held entries and pending entries not yet eligible are not listed, and
   nothing is counted for them.

## R7. Re-attempts

1. Time is divided into windows of each lane's `window`: the window of an instant `t` is
   `t // window`, so windows begin at the multiples of `window`.
2. Each lane of the book's rules allows `retries` re-attempts in every window. The re-attempts it
   has left in the window of an instant are `retries` minus the re-attempts of its files that
   started in that window, and never fewer than 0. Re-attempts left over from one window are not
   carried into the next.
3. A re-attempt once started stays used for its window, whatever happens to the import or the
   entry afterwards, including when the import is settled `SKIPPED` and when the entry is
   forgotten.
4. `retries_left(lane, now)` returns the re-attempts the lane has left in the window of `now`. It
   raises `ValueError` when the lane is not a string or the instant is not an integer, and then
   `KeyError` for a name that is not one of the lanes.

## R8. Outcomes

1. `settle(key, outcome, now)` reports how the import of the file ended at `now`. It raises
   `ValueError` when the key is not a non-empty string or the outcome is not a `ModuleOutcome`. It
   then raises `KeyError` when the book has no entry for the key, and `ValueError` when its entry
   is not importing.
2. The entry's outcome becomes the outcome given.
3. `LOADED` (the file defined one or more models) and `EMPTY` (it defined none): the series ends.
   The entry is pending, eligible from `now`, with no try used, and one loaded or one empty,
   respectively, is counted.
4. `BROKEN`: the import raised. One broken is counted and the try stays used. If the series has
   now used every try its lane allows, the entry is held and one held is counted. Otherwise the
   entry is pending, eligible from `now` plus its lane's `delay` of the tries its series has used.
5. `SKIPPED`: the file was not imported. The try it took is given back, the entry is pending,
   eligible from `now`, and one skipped is counted. A re-attempt it used stays used (R7.3).
6. `settle` returns a view of the entry as it stands afterwards.

## R9. Releasing and forgetting

1. `release(key, now)` gives a held entry a new series: no try used, pending, eligible from
   `now`. It counts one released and returns `True`. For an entry at any other stage, or a key the
   book has no entry for, it returns `False` and changes and counts nothing.
2. `forget(key)` removes the key's entry, whatever its stage, and returns `True`. Forgetting a
   key the book has no entry for returns `False`. Forgetting counts nothing. An import in progress
   whose entry was forgotten can no longer be settled.
3. `release` and `forget` raise `ValueError` when the key is not a string; any other string,
   including the empty string, is accepted.

## R10. Inspecting the book

1. A view reports an entry's key, the name of its lane, its stage, the tries its series has used,
   its `eligible_at`, its `started_at`, its outcome, and whether it is open or closed. A pending
   entry has an `eligible_at` only, an importing entry a `started_at` only, and a held entry
   neither (each missing one is `None`). The tries reported for a held entry are the ones its
   series had used when it was held. The outcome is the one its last settled import was given, or
   `None` when no import of the entry has been settled; nothing but settling changes it. A view is
   immutable: assigning to one of its fields raises `dataclasses.FrozenInstanceError` (an
   `AttributeError`). A view does not change when the book does. Two views with the same fields
   are equal.
2. `views()` returns a view of every entry in the book's order, and `held()` the views of the
   held entries only, in the book's order. Both return new lists.
3. The summary maps each stage value (`"pending"`, `"importing"`, `"held"`) to the number of
   entries at that stage. It has exactly those three keys.
4. The tallies map `"enlisted"`, `"started"`, `"deferred"`, `"loaded"`, `"empty"`, `"broken"`,
   `"skipped"`, `"held"` and `"released"` to counts, and have exactly those nine keys. A new book
   has every tally at zero. The tallies returned are a copy.
5. The length of the book is its number of entries. A key is in the book when the book has an
   entry for it; anything else is not in the book.

## R11. Writing the book down and picking it up

1. Writing a book down produces bytes and does not change the book. Reading those bytes back,
   with rules and an instant, produces a new book that uses the rules given to the read (its
   `rules` is that same object); whatever rules the written book had are not used. Reading raises
   `ValueError` when the rules are not `ModuleRules` or the instant is not an integer (`bool` is
   not accepted). Writing the same book always produces the same bytes.
2. A picked-up book has the same entries, each with its key and outcome.
3. What a series has used, it has used. The tries a file's series had used before the book was
   written down are carried across unchanged, and no series is given back a try it had already
   used.
4. Nothing is in flight once a book has been written down: a file that was importing is no longer
   importing, and it is eligible from the instant of the read.
5. Held entries stay held, whatever the lanes given to the read allow. The eligible instant
   written down for a pending entry is carried across unchanged.
6. The entries whose files the rules given to the read do not cover are dropped. An entry whose
   file those rules route to another lane than before belongs to that lane now.
7. The re-attempts a lane has used in a window are carried across when the rules given to the
   read have a lane of the same name with the same `retries` and the same `window`. Every other
   lane has used none.
8. A picked-up book starts its tallies at zero; picking up counts nothing.
9. Reading raises `ValueError` for any data that is not exactly what writing produced, whether it
   is unrelated, truncated, extended, or has any byte altered.

## R12. The book store

1. `ModuleBookStore(rules, path=None, clock=clock)` keeps a book, in memory when `path` is `None`
   and in the file at `path` otherwise. It exposes `rules`, `path` (a `pathlib.Path`, or `None`)
   and `clock` (a callable returning the current instant) as attributes. Creating a store with
   rules that are not `ModuleRules` raises `ValueError`. Creating a store reads nothing.
2. `book` is the store's book. The first time it is used, a store without a path creates a new
   book with the store's rules. A store with a path reads its clock once and picks up the book
   from the file (R11) with the store's rules at that instant; when the file does not exist, or
   `ModuleBook.read` raises `ValueError` for its content, it is a new book with the store's rules.
   Either way the book's `rules` is the store's `rules` object. Afterwards `book` is that same
   object.
3. `save()` replaces the file's content with what writing the store's book produces, creating
   missing parent directories. For a store without a path it does nothing.
4. `views()` returns the views of the store's book, without writing anything.
5. `release(key)` releases the key (R9.1) at the instant its clock returns; when that returns
   `True` it saves and returns `True`, otherwise it returns `False` and writes nothing.
   `forget(key)` forgets the key (R9.2), saves and returns `True` when the book had an entry for
   it; otherwise it returns `False` and writes nothing.
6. `clock()` returns the current time as integer milliseconds since the epoch, and is the default
   clock of a store.

## R13. Configuration

1. `Config` has a field `module_book`, a `ModuleBookConfig` or `None` (the default). A
   `ModuleBookConfig` has the fields `path` (default `None`), `lanes` (default empty), `routes`
   (default empty) and `default` (default `None`). `lanes` maps a lane name to a
   `ModuleLaneConfig`, whose fields `tries`, `retry_after`, `ceiling`, `retries` and `window` have
   the defaults of R1.1; `None` instead of a lane's mapping is read as a `ModuleLaneConfig` with
   every limit at its default. `routes` maps a pattern to a lane name.
2. `ModuleRules.from_config(config)` builds rules from a `ModuleBookConfig`: one lane per entry of
   `lanes`, with that entry's limits, one route per entry of `routes`, both in the configuration's
   order, and the configuration's `default`. When `lanes` and `routes` are both empty and
   `default` is `None` it returns the default rules of R3.3. It raises `ValueError` when the
   argument is not a `ModuleBookConfig`, and whenever the lanes or rules cannot be created (R1.2,
   R2.2).

## R14. Loading Python models with a book

1. When a project is loaded, the loader imports its Python model files -- the non-empty `.py`
   files under the project's `models` directory that no ignore pattern excludes -- through the
   store `Context.module_book` returns. Without a store, and for a load scoped to selected models
   (`Context.load` with `model_fqns` and `use_project_index=True`), they are imported exactly as
   today.
2. With a store, the files are taken in ascending order of key (R3.1), and every instant given to
   the book is what the store's clock returns at that moment. In this order:
   1. every entry of the book whose key is not the key of one of the files is forgotten;
   2. every file is enlisted with its key;
   3. the store is saved, `select` is called, and the store is saved again before any file is
      imported;
   4. the files are taken in order. A file the rules do not cover is imported as today, and when
      its import raises, the load fails with `ConfigError` as today; before it does, every file
      `select` listed that has not been taken yet is settled `SKIPPED` and the store is saved. A
      file that `select` listed is imported, then settled at the instant the store's clock
      returns just after: `BROKEN` when any `Exception` was raised while the file was imported or
      its models were built, `LOADED` when it adds one or more models to the project, and `EMPTY`
      otherwise. Its error does not fail the load, and
      none of the models of a file settled `BROKEN` is part of the project. A file that is
      covered but was not listed, whatever its stage, is not imported and none of its models is
      part of the project. When anything that is not an `Exception` is raised while a listed file
      is imported, it propagates: nothing more is settled or saved in that load;
   5. the store is saved;
   6. for every file that a settlement in this load held, `log_warning` of the console returned
      by `sqlmesh.core.console.get_console()` is called with one argument, the message
      `Model file '<key>' was held back after <used> tries.`, where `<used>` is the tries its
      series has used. This step is not reached when the load fails.

   The store is saved only where these steps say so; in particular, a settlement in step 4 is not
   written down before step 5.
3. `Context.withheld_modules` returns, in ascending order, the keys of the covered files of the
   last load whose models are not part of the project: those settled `BROKEN` in it and those it
   did not import. It is empty when the last load did not use a book. It returns a new list.
4. While `Context.withheld_modules` is not empty, `Context.plan_builder`, and so `Context.plan`,
   raises `PlanError` with the message `Cannot plan while model files are withheld: <keys>.`,
   where `<keys>` are those keys in ascending order, joined by `, `.

## R15. The context

1. `Context.module_book` is `None` when the `module_book` of the project configuration
   (`Context.config`) is `None`. Otherwise it is a store with the rules `ModuleRules.from_config`
   builds from that configuration and the default clock, at its `path` when that is given -- a
   relative path is relative to the project directory, `Context.path` -- and otherwise at the file
   `module_book` in `Context.cache_dir`. Every access returns the same store. The property can be
   assigned a `ModuleBookStore` or `None`, after which it returns what was assigned and later
   loads use it; assigning anything else raises `ValueError`.
2. `Context.module_book_views()` returns the views of the store, or an empty list when the context
   has no book. `Context.release_module(key)` and `Context.forget_module(key)` pass the key to the
   store's `release` and `forget` and return what they return, or `False` when the context has no
   book.

## R16. The command line

1. The command `sqlmesh module_book` does not load the project's models. Without a book it prints
   `The project has no module book.` With `--release KEY` it prints
   `Model file 'KEY' will be imported again.` when `Context.release_module` returns `True` and
   `'KEY' is not held.` otherwise; with `--forget KEY` it prints `Forgot 'KEY'.` when
   `Context.forget_module` returns `True` and `'KEY' is not on the module book.` otherwise. With
   neither option it prints one line per view, in the book's order,
   `<key>: <stage value> (<used> of <tries> tries used, lane <lane>)`, where `<tries>` is the
   `tries` of the entry's lane, or `The module book is empty.` when there are none.

## Interface

# Interface

## New module `sqlmesh/core/module_book.py`

```python
from enum import Enum
import typing as t
from pathlib import Path


class ModuleStage(Enum):
    PENDING = "pending"
    IMPORTING = "importing"
    HELD = "held"

    @property
    def is_open(self) -> bool: ...          # every stage but HELD


class ModuleOutcome(Enum):
    LOADED = "loaded"
    EMPTY = "empty"
    BROKEN = "broken"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class ModuleLane:
    name: str
    tries: int = 3
    retry_after: int = 30000
    ceiling: int = 600000
    retries: int = 5
    window: int = 3600000

    def delay(self, used: int) -> int: ...


class ModuleRules:
    def __init__(
        self,
        lanes: t.Iterable[ModuleLane] = (),
        routes: t.Iterable[t.Sequence[str]] = (),
        default: t.Optional[str] = None,
    ): ...

    @property
    def lanes(self) -> t.Tuple[ModuleLane, ...]: ...
    @property
    def routes(self) -> t.Tuple[t.Tuple[str, str], ...]: ...
    @property
    def default(self) -> t.Optional[str]: ...
    def lane(self, name: str) -> ModuleLane: ...
    def lane_for(self, key: str) -> t.Optional[ModuleLane]: ...
    def __eq__(self, other: object) -> bool: ...

    @classmethod
    def from_config(cls, config: "ModuleBookConfig") -> "ModuleRules": ...


@dataclass(frozen=True)
class ModuleView:
    key: str                                 # e.g. "models/registry_orders.py"
    lane: str                                # the name of the entry's lane
    stage: ModuleStage
    used: int                                # tries its series has used (R10.1)
    eligible_at: t.Optional[int]
    started_at: t.Optional[int]
    outcome: t.Optional[ModuleOutcome]       # R8.2, R10.1

    @property
    def is_open(self) -> bool: ...
    @property
    def is_closed(self) -> bool: ...


class ModuleBook:
    def __init__(self, rules: t.Optional[ModuleRules] = None): ...

    @property
    def rules(self) -> ModuleRules: ...

    def enlist(self, key: str, now: int) -> t.Optional[ModuleView]: ...
    def select(self, now: int) -> t.List[str]: ...
    def settle(self, key: str, outcome: ModuleOutcome, now: int) -> ModuleView: ...
    def release(self, key: str, now: int) -> bool: ...
    def forget(self, key: str) -> bool: ...

    def view(self, key: str) -> ModuleView: ...
    def views(self) -> t.List[ModuleView]: ...
    def held(self) -> t.List[ModuleView]: ...
    def tries_left(self, key: str) -> int: ...
    def retries_left(self, lane: str, now: int) -> int: ...
    def summary(self) -> t.Dict[str, int]: ...
    def tallies(self) -> t.Dict[str, int]: ...
    def __len__(self) -> int: ...
    def __contains__(self, key: object) -> bool: ...

    def write(self) -> bytes: ...
    @classmethod
    def read(cls, data: bytes, rules: ModuleRules, now: int) -> "ModuleBook": ...


def clock() -> int: ...


class ModuleBookStore:
    rules: ModuleRules
    path: t.Optional[Path]
    clock: t.Callable[[], int]

    def __init__(
        self,
        rules: ModuleRules,
        path: t.Optional[t.Union[str, "os.PathLike"]] = None,
        clock: t.Callable[[], int] = clock,
    ): ...

    @property
    def book(self) -> ModuleBook: ...
    def save(self) -> None: ...
    def views(self) -> t.List[ModuleView]: ...
    def release(self, key: str) -> bool: ...
    def forget(self, key: str) -> bool: ...
```

## New module `sqlmesh/core/config/module_book.py`

The two classes are also exported from `sqlmesh.core.config`.

```python
class ModuleLaneConfig(BaseConfig):
    tries: int = 3
    retry_after: int = 30000
    ceiling: int = 600000
    retries: int = 5
    window: int = 3600000


class ModuleBookConfig(BaseConfig):
    path: t.Optional[str] = None
    lanes: t.Dict[str, ModuleLaneConfig] = {}
    routes: t.Dict[str, str] = {}
    default: t.Optional[str] = None
```

## Changes to existing code

```python
# sqlmesh/core/config/root.py -- existing fields unchanged, one field added (R13.1)
class Config(BaseConfig):
    ...
    module_book: t.Optional[ModuleBookConfig] = None


# sqlmesh/core/context.py
class GenericContext:
    @property
    def module_book(self) -> t.Optional[ModuleBookStore]: ...
    @module_book.setter
    def module_book(self, store: t.Optional[ModuleBookStore]) -> None: ...

    @property
    def withheld_modules(self) -> t.List[str]: ...

    def module_book_views(self) -> t.List[ModuleView]: ...
    def release_module(self, key: str) -> bool: ...
    def forget_module(self, key: str) -> bool: ...
```

The loader's handling of Python model files (`sqlmesh/core/loader.py`) changes as described in
R14; its public signatures do not change.

```
# sqlmesh/cli/main.py
sqlmesh module_book [--release KEY] [--forget KEY]
```

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
