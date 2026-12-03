## Role

You are a senior python engineer working in the `pytransitions/transitions` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Limit how often a model may enter a state

transitions lets a model move between states as often as its triggers allow. Many real
machines need a ceiling on that: an order may be sent back for rework at most twice, a
login may enter the `locked` state only three times before it needs an operator, a
retry loop may visit `retrying` five times and no more, a workflow step may be approved
once. Today every user builds this out of conditions and counters on the model, and the
counters are lost as soon as the model is saved, copied, rebuilt from markup or moved to
another machine.

Users want the machine to keep the count. Every time a model enters a state the machine
counts a visit for that model; a state can be given a visit limit (or the machine a
default one), and once a model has used up a state's visits the state is sealed for
that model: transitions that would take the model into it are refused. A sealed state
may reopen after the model has made a number of other transitions, or be unsealed by
hand. Individual transitions can likewise be given a budget of how many times they may
fire for a model, and a transition refused because of a seal can be sent on to an
overflow state instead of failing.

Operators need to change limits on a live machine, seal and unseal by hand, see what
every model has used up, and carry a model's visits along wherever the model goes: into
a record and back, into another machine with other limits, from one model to another,
into markup, through `pickle` and `copy.deepcopy`, and into a model that is just being
added. All of this has to work the same in the extensions: hierarchical machines (where
entering a nested state enters its parents too), asynchronous machines, locked machines,
markup machines and diagrams.

Machines that use none of the new options behave exactly as before.

The exact behaviour is described in the requirements, and the public surface in the
interface document. Held-out tests will grade observable behaviour against the
specification.

## Requirements (observable behavior)

# Requirements

All names used below are defined in the interface document. A *limit* is an `int` of at
least 1 or `None`; a *count* is an `int` of at least 0. A `bool` is neither. A state can be
given by name, by `Enum` member or (in a flat machine) as a `State`; it is reported by its
name. A *registered* model is one added to the machine and not removed.

## R1. Visit limits

1. `State(..., max_visits=None)` gives a state a visit limit of its own.
   `Machine(..., visit_limit=None)` is the visit limit of every state without one of its
   own. A state's visit limit is its own, else the machine's; `None` means no limit.
2. `max_visits`, `visit_limit`, `reopen_after` (R5), `history_limit` (R2.5) and `max_fires`
   (R6) must be limits; otherwise `ValueError` is raised.
3. `visit_limit_of(state)` is the visit limit the state works to.

## R2. Visits

1. The machine keeps, for every registered model, how many times the model has entered
   every state: its *visits*. A visit is counted when the model enters a state, before
   that state's `on_enter` callbacks run.
2. A transition with a destination enters its destination, also when the destination is
   its source. An internal transition (destination `None`) enters nothing. `set_state`
   and direct assignment of the model's state attribute are not visits.
3. When a model is added, a visit is counted for the state it starts in (R9.4 gives the
   exception).
4. `visits(model)` maps every state, in the order the states were added, to the model's
   visits there (0 included). `visits_of(state, model)` is one of them.
   `remaining_visits(state, model)` is how many visits the state's limit still leaves the
   model (never below 0), or `None` when the state has no limit.
5. `visit_history(model)` lists the model's visits, oldest first, as `(state name, trigger
   name)`; the trigger is `None` for a visit no trigger made. With
   `Machine(..., history_limit=n)` it holds only the latest `n`. `journal(model)` is the
   trigger names of `visit_history(model)`, in order, without the `None`s.

## R3. Sealing

1. Once a model's visits to a state reach the state's visit limit, the state is sealed for
   that model.
2. A sealed state stays sealed until it reopens (R5), is unsealed (R7) or the model's
   visits are reset (R7). A model may be in a state sealed for it; it stays there.
3. Each time a state is sealed for a model, the state's own `on_seal` callbacks and then
   the machine's `on_seal` callbacks are called as `callback(model, state_name)`; a
   callback given as a string names a method of the model.
4. `is_sealed(state, model)`, `sealed(model)` (states in the order they were added) and
   `sealed_models(state)` (registered models in the order they were added) report seals.

## R4. Refusals

1. A transition is refused for a model when a state it would enter is sealed for the
   model, or when the transition is spent for the model (R6). This is decided before
   anything else the transition does.
2. A refused transition runs none of its callbacks (`prepare`, conditions, `unless`,
   `before`, `after`) and no state callbacks, and the model's state does not change. The
   trigger goes on to the trigger's next transition for the model's state, exactly as
   when a transition's conditions fail; the trigger returns `False` when no transition
   executes. The machine's `prepare_event` and `finalize_event` run as for any trigger.
3. Unless it is sent on to its overflow state (R8), every refused transition calls the
   machine's `on_sealed` callbacks with the event, the way other machine callbacks are
   called (with the trigger's arguments, or the `EventData` when `send_event` is set).
4. `refusals(model)` maps every state to how many transitions were refused for the model
   because that state was sealed. A refusal is counted for one state: the destination
   when it is sealed, otherwise the first sealed state in the order the transition would
   enter them. A spent transition is refused as spent, whatever it would enter, and no
   refusal is counted for it.
5. `may_<trigger>()` is true only for a transition that would not be refused (or would be
   sent on to its overflow state, R8) and whose conditions pass. It counts no refusal and
   calls no `on_sealed` callback.

## R5. Reopening

1. `Machine(..., reopen_after=None)` and `State(..., reopen_after=None)` say after how
   many transitions a sealed state reopens; a state works to its own, else the
   machine's, and `None` means it never reopens. `reopen_after_of(state)` is the one a
   state works to.
2. A transition is *made* when it executes and has a destination, at the moment the model
   is about to leave its source: after its `before` callbacks and before any `on_exit`.
   A refused transition, a transition whose conditions fail and an internal transition
   are not made.
3. Every transition a model makes counts toward each state that is sealed for the model
   at the moment it is made.
4. Once the transitions counted toward a sealed state reach the state's `reopen_after`,
   the state reopens for the model: it is no longer sealed, its count is dropped and the
   model's visits to it go back to 0. A state starts counting from 0 each time it is
   sealed.
5. Each time a state reopens for a model, the state's own `on_reopen` callbacks and then
   the machine's `on_reopen` callbacks are called as in R3.3.

## R6. Fire budgets

1. `Transition(..., max_fires=None)` (the `max_fires` key of a transition definition)
   limits how many times the transition may fire for a model.
2. A transition is named `"<trigger>:<source>><destination>"`, with the destination
   empty for an internal transition (`"tick:b>"`). Every time a transition executes for a
   model, internal ones included, its *fires* for that model go up by 1.
3. Each time a transition fires for a model, it becomes spent for that model if its fires
   are then at least its `max_fires`.
4. `fires(model)` maps every transition that has fired for the model to its fires;
   `spent(model)` lists the transitions spent for the model, sorted.

## R7. Changing seals, limits and budgets by hand

1. `seal(state, model)` seals a state for the model whatever its visits; sealing a state
   that is already sealed does nothing.
2. `unseal(state, model)` makes the state not sealed for the model, drops its count and
   sets the model's visits to it to 0. `unseal_all(model)` unseals every state sealed for
   the model and returns their names in the order the states were added.
3. `spend(trigger, source, dest, model)` makes a transition spent for the model;
   `unspend(trigger, source, dest, model)` makes it not spent and removes it from
   `fires(model)`.
   `dest` is `None` for an internal transition.
4. `reset_visits(model)` forgets everything the machine keeps for the model: visits
   (including the one to its current state), seals, counts, history, fires, spent
   transitions and refusals.
5. `set_visit_limit(state, limit)` replaces a state's own visit limit (`None` takes it
   away); `set_default_visit_limit(limit)` replaces `visit_limit`;
   `set_reopen_after(count)` replaces the machine's `reopen_after`;
   `set_state_reopen_after(state, count)` replaces a state's own `reopen_after`.
6. `on_sealed` can be read and replaced on a live machine; `on_seal` and `on_reopen` are
   lists on the machine and on every state.

## R8. Overflow

1. `Transition(..., overflow=None)` (the `overflow` key of a transition definition) names
   a state. When a transition with an overflow state is refused because a state it would
   enter is sealed (not because it is spent), the trigger runs in its place a copy of the
   transition whose destination is the overflow state: the same source, trigger,
   conditions and callbacks, no `max_fires` and no overflow of its own. That copy is a
   transition like any other (it is named `"<trigger>:<source>><overflow>"`, it may be
   refused, it is made and fires) and the trigger's result is the copy's result.
2. A transition with an overflow state and no destination raises `ValueError` when it is
   added.

## R9. Carrying visits

1. `export_visits(model)` is the model's record: a `dict` with exactly the keys
   `"state"` (the model's state by name; a list for a model in parallel states),
   `"visits"` (the states with at least one visit, mapped to their visits), `"sealed"`
   (`sealed(model)`), `"since"` (every sealed state mapped to the transitions counted
   toward it), `"fires"` (`fires(model)`) and `"spent"` (`spent(model)`).
2. `import_visits(model, record)` gives a registered model the state, visits, seals,
   counts, fires and spent transitions of a record written by `export_visits`, possibly
   by another machine. The model is put in the record's state without running any
   callback; its history and refusals are kept.
3. `merge_visits(model, visits)` adds visits counted elsewhere (a mapping of states to
   counts) to the model's own.
4. `add_model(model, initial=None, visits=None)`: with `visits` (a mapping of states to
   counts), every model added starts with exactly those visits instead of a visit to the
   state it starts in, and with an empty history.
5. `copy_visits(source, target)` gives the registered model `target` the visits, seals,
   counts, fires and spent transitions of the registered model `source`; `target` keeps
   its state, history and refusals.
6. `export_all(key=None)` maps `key(model)` (by default the model's `name` attribute when
   it has a non-empty one, else `str(id(model))`) to the record of every registered model,
   in the order they were added; two models with the same key raise `ValueError`.
   `import_all(records, models)` imports, for every key of `records` that `models` (a
   mapping of keys to registered models) has, that record into that model, and returns
   those keys in the order of `records`.
7. A machine that is pickled or copied with `copy.deepcopy` keeps everything it keeps
   for its models.

## R10. Reporting

1. `visit_totals()` maps every state to the visits of all registered models added up.
   `visit_summary()` maps every state to `(visit_totals()[state], len(sealed_models(state)))`.
2. `describe_visits(model)` has one line per state, in the order they were added, joined
   with `"\n"`: `"<state>: <visits>/<limit>"`, with `-` for no limit, followed by
   `" sealed"` when the state is sealed for the model.
3. `replay(model, triggers, strict=True)` fires the triggers one after another on the
   model and returns how many executed. A trigger that does not execute raises
   `MachineError` when `strict` is set (the triggers before it stay executed) and is
   skipped otherwise.

## R11. Extensions

1. Hierarchical machines (`HierarchicalMachine` and the machines built on it) keep visits,
   seals, counts, limits and records under full state names (`"parent_child"` with the
   machine's separator); every state of the machine, nested ones included, has visits.
   A transition can enter several states: it enters every state whose `on_enter`
   callbacks it runs, and a visit is counted for each. A model added in a nested state is
   counted a visit for that state and for each of its parents, parents first. Nested
   states are given by full name; a `NestedState` object raises `ValueError`.
2. `AsyncMachine` and `HierarchicalAsyncMachine` follow every rule above; their triggers,
   `may_<trigger>` and `replay` are coroutines and their `on_sealed` callbacks may be
   coroutine functions.
3. `LockedMachine` takes its lock for `seal`, `unseal`, `reset_visits`, `export_visits`,
   `import_visits` and `merge_visits`.
4. Markup (`MarkupMachine` and the machines built on it): `max_visits`, `reopen_after`,
   `on_seal` and `on_reopen` are state attributes and `max_fires` and `overflow`
   transition attributes in markup, with limits as `int`s. `markup` carries `visit_limit`,
   `reopen_after` and `history_limit` when they are not `None`, and `on_sealed`, `on_seal`
   and `on_reopen` when they are not empty, all as the machine has them at that moment.
   Every model in `markup["models"]` carries its record under `"visits"`, and a machine
   made with `markup=` gives every model it adds the record it carries.
5. Diagrams (`GraphMachine` and the machines built on it): `"sealed"` is a node style;
   when a model's graph is drawn, every state sealed for the model other than the one it is
   in has that style. With `show_state_attributes`, a state's label gets
   `"- visits: at most <n>"` for its own `max_visits` and `"- reopens after <n>"` for its
   own `reopen_after`, each on a line of its own like the other attributes. With
   `show_conditions`, an edge label gets `" (at most <n>x)"` for `max_fires` and then
   `" [else <state>]"` for `overflow`.

## R12. Errors

1. A model that is not registered raises `ValueError` from every operation that takes a
   model. A state the machine does not have raises `ValueError`.
2. Visits must be counts. A record must be a mapping with exactly the keys of R9.1, whose
   `"state"` is a state of the machine (a non-empty list of them for parallel states),
   `"visits"` and `"since"` map states to counts, `"sealed"` is a list of states,
   `"fires"` maps transition names (strings) to counts and `"spent"` is a list of
   transition names. Anything else raises `ValueError`.
3. Apart from `replay` (R10.3), an operation that raises changes nothing: no model is
   added, no visit, seal, count, fire or state changes.

## Interface

# Interface

Everything below is added to the existing classes; nothing existing is removed or
renamed. `StateName` is a state name, `Enum` member or (flat machines only) `State`;
`Notice` is a callable `(model, state_name)` or the name of a method of the model.

## `transitions.core.State` (and `NestedState`)

```python
State(name, on_enter=None, on_exit=None, ignore_invalid_triggers=None, final=False,
      max_visits=None, on_seal=None, reopen_after=None, on_reopen=None)
NestedState(name, on_enter=None, on_exit=None, ignore_invalid_triggers=None, final=False,
            initial=None, on_final=None, max_visits=None, on_seal=None,
            reopen_after=None, on_reopen=None)
```

Attributes: `State.max_visits: int | None`, `State.reopen_after: int | None`,
`State.on_seal: list[Notice]`, `State.on_reopen: list[Notice]`. In a state definition dict the same keys are accepted.

## `transitions.core.Transition`

```python
Transition(source, dest, conditions=None, unless=None, before=None, after=None,
           prepare=None, max_fires=None, overflow=None)
```

Attributes: `Transition.max_fires: int | None`, `Transition.overflow: str | None`. In a transition definition
(dict) the keys `max_fires` and `overflow` are accepted; `overflow` may be given as a name,
`Enum` member or `State` and is kept as a name.

## `transitions.core.Machine`

```python
Machine(..., visit_limit=None, on_sealed=None, history_limit=None, reopen_after=None,
        on_seal=None, on_reopen=None, **kwargs)
```

Properties: `Machine.visit_limit -> int | None`, `Machine.reopen_after -> int | None`,
`Machine.on_sealed -> list` (settable; callbacks like `prepare_event`). Attributes:
`Machine.on_seal: list[Notice]`, `Machine.on_reopen: list[Notice]`.

```python
class Machine:
    def add_model(self, model, initial=None, visits=None) -> None: ...      # visits: Mapping[StateName, int]

    def visit_limit_of(self, state) -> int | None: ...
    def set_visit_limit(self, state, limit) -> None: ...
    def set_default_visit_limit(self, limit) -> None: ...
    def reopen_after_of(self, state) -> int | None: ...
    def set_reopen_after(self, count) -> None: ...
    def set_state_reopen_after(self, state, count) -> None: ...

    def visits(self, model) -> dict[str, int]: ...
    def visits_of(self, state, model) -> int: ...
    def remaining_visits(self, state, model) -> int | None: ...
    def visit_history(self, model) -> list[tuple[str, str | None]]: ...
    def journal(self, model) -> list[str]: ...

    def is_sealed(self, state, model) -> bool: ...
    def sealed(self, model) -> list[str]: ...
    def sealed_models(self, state) -> list: ...
    def seal(self, state, model) -> None: ...
    def unseal(self, state, model) -> None: ...
    def unseal_all(self, model) -> list[str]: ...
    def reset_visits(self, model) -> None: ...
    def refusals(self, model) -> dict[str, int]: ...

    def fires(self, model) -> dict[str, int]: ...
    def spent(self, model) -> list[str]: ...
    def spend(self, trigger, source, dest, model) -> None: ...
    def unspend(self, trigger, source, dest, model) -> None: ...

    def export_visits(self, model) -> dict: ...
    def import_visits(self, model, record) -> None: ...
    def merge_visits(self, model, visits) -> None: ...
    def copy_visits(self, source, target) -> None: ...
    def export_all(self, key=None) -> dict[str, dict]: ...          # key: Callable[[model], str]
    def import_all(self, records, models) -> list[str]: ...         # models: Mapping[str, model]

    def visit_totals(self) -> dict[str, int]: ...
    def visit_summary(self) -> dict[str, tuple[int, int]]: ...
    def describe_visits(self, model) -> str: ...
    def replay(self, model, triggers, strict=True) -> int: ...
```

A record (`export_visits`) looks like this, for a model of a machine with `visit_limit=2`
that started in `a` and fired `go`, `back` and `hop`:

```python
{"state": "c",
 "visits": {"a": 2, "b": 1, "c": 1},
 "sealed": ["a"],
 "since": {"a": 1},
 "fires": {"go:a>b": 1, "back:b>a": 1, "hop:a>c": 1},
 "spent": []}
```

## Extensions

- `transitions.extensions.asyncio.AsyncMachine`, `HierarchicalAsyncMachine`:
  `add_model(model, initial=None, visits=None)`;
  `async def replay(self, model, triggers, strict=True) -> int`.
- `transitions.extensions.nesting.HierarchicalMachine`:
  `add_model(model, initial=None, visits=None)`.
- `transitions.extensions.locking.LockedMachine`:
  `add_model(model, initial=None, model_context=None, visits=None)`.
- `transitions.extensions.diagrams.GraphMachine`:
  `add_model(model, initial=None, visits=None)`; `style_attributes["node"]["sealed"]`.
- `transitions.extensions.markup.MarkupMachine`: the markup keys of R11.4 (read through the
  existing `MarkupMachine.markup` property).

The type stubs (`*.pyi`) declare all of the above.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
