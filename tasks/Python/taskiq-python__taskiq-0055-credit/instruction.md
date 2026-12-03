## Role

You are a senior python engineer working in the `taskiq-python/taskiq` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

The smart retry middleware retries a failed task up to its `max_retries`, whatever else
is going on. When a dependency goes down, every task that touches it fails at once, and
every one of them is retried, again and again: the retries pile onto the dependency
while it is trying to recover, and crowd out the work that would still succeed. There is
no way to say "only spend retries while things are mostly working", and no way to keep
one group of tasks from using up the retries another group needs.

The middleware also forgets everything when the worker stops. Retries that were waiting
are lost, and a task that was being retried starts counting again from nothing.

Add retry credit to the smart retry middleware:

- the middleware can be given a credit policy: pools of retries, chosen by a task label,
  each with how many retries a task may use in a row, how many first-attempt successes
  earn one retry, how much credit it may hold, and how many of its retries may be in
  flight at once;
- a failed task waits in its pool and is retried only while the pool has credit; credit
  is spent by retries and earned back by tasks that succeed the first time; a task that
  keeps failing until it has used every retry its pool allows is given up on, and a task
  that succeeds starts over;
- the state of the credit can be written down when the worker stops and picked up when
  it starts again, under whatever policy it is configured with then. It can be kept in
  memory or in a file, which also survives a restart of the process, and the worker
  command can be told which file to use.

## Requirements (observable behavior)

R1. Pools and the policy

1. A pool has a name, the number of retries a streak may use (`retries`), the number of
   first-attempt successes that earn one credit (`ratio`), the most credit it holds
   (`reserve`) and the most retries it may have in flight at once (`concurrency`). The
   name is a non-empty `str`. `retries`, `ratio` and `reserve` are `int`s of at least 1
   and default to 3, 10 and 10. `concurrency` is an `int` of at least 0 and defaults to
   0, which means no limit.
2. A policy has one or more pools with distinct names. A policy given no pools has the
   single pool `default` with the default values.
3. A `bool` is not accepted where an `int` is expected. A value of the wrong type or out
   of range, a pool given twice, an empty set of pools or a pool that is not a pool
   makes the pool or the policy invalid and raises `ValueError`.
4. Instants are seconds as an `int` or a `float`. Anything else, or a value that is not
   finite, raises `ValueError` wherever an instant is expected.

R2. Credit

1. Each pool of a ledger holds credit, a whole number from 0 up to its reserve. A new
   ledger starts every pool with its full reserve.
2. Each first-attempt success (R7) in a pool is counted towards the pool's next credit.
   When `ratio` of them have been counted, the pool gains one credit and the count
   starts again from 0.
3. A pool whose credit is at its reserve gains nothing, and a first-attempt success in
   it is not counted.
4. Releasing a retry spends one credit of the task's pool (R6).
5. Each pool also keeps two lifetime totals: `earned`, the credits it has gained from
   first-attempt successes, and `spent`, the credits releases have spent from it.

R3. Tasks

1. The ledger knows a task from the first failure reported for it until it is forgotten.
   A task it knows has a pool and is in one of four states: idle (nothing is
   outstanding for it), waiting (it has failed and waits for a retry to be released),
   in flight (a retry of it was released and no outcome of that retry has been
   reported) or abandoned (the ledger has stopped retrying it).
2. A task id is a non-empty `str`; anything else raises `ValueError` wherever a task id
   is expected.
3. A task that is waiting or in flight has a failure instant: the instant of the failure
   that last queued it. A task in any other state has none.
4. A task has a payload: the one given with the failure that last queued it, or none
   when that failure gave none. The payload is opaque to the ledger.
5. For each task the ledger keeps six lifetime counters: `failed` (failures reported for
   it), `queued`, `merged` and `refused` (failures reported for it with that result),
   `released` (retries released for it) and `succeeded` (successes reported for it while
   the ledger knew it).

R4. The streak

1. The retries released for a task since its last success form its streak. Releasing a
   retry adds one to the streak. A success closes the streak: what it has used returns
   to 0. A failure leaves the streak as it is.
2. A pool allows `retries` retries per streak. The retries a task has left are its
   pool's `retries` less those its streak has used, and never less than 0.
3. Once a streak has used every retry its pool allows, the ledger stops retrying: the
   task is abandoned rather than given another retry.
4. Because a streak closes on a success, the retries it has used are the cost of the
   failures in progress rather than a lifetime total, and a success returns the task to
   its pool's full allowance.

R5. Failures

1. Reporting a failure names the task, a pool and the instant, and may give a payload, a
   `str`. A pool the policy does not have raises `KeyError` and changes nothing; a
   payload that is neither a `str` nor `None` raises `ValueError`.
2. The failure is:
   1. refused, when the task is abandoned; it stays abandoned;
   2. merged, when the task is waiting; it keeps its pool, its failure instant and its
      payload;
   3. abandoned, when the task has no retries left in the pool named;
   4. queued otherwise: the task waits in the pool named, with the instant as its
      failure instant and the payload given as its payload.
3. A failure of a task in flight is the outcome of its retry.

R6. Releasing retries

1. Releasing considers the waiting tasks in order of failure instant, then of task id. A
   waiting task is released when all of these hold:
   1. its pool holds at least one credit;
   2. its pool has no concurrency limit, or fewer of its tasks in flight than the limit.
2. A task that is not released stays waiting, and the tasks after it are still
   considered.
3. Releasing a task spends one credit of its pool and adds one to its streak, and the
   task goes in flight. Releasing returns the ids of the tasks released, in the order
   they were released.

R7. Successes

1. Reporting a success names the task and a pool. A pool the policy does not have raises
   `KeyError` and changes nothing.
2. When the task is waiting, in flight or abandoned, its streak closes and it is idle; a
   waiting task's retry is not released. Such a success is not a first-attempt success.
3. Otherwise, when the ledger does not know the task or it is idle, the success is a
   first-attempt success in the pool named. Reporting it does not make the ledger know
   the task.

R8. Forgetting

1. Forgetting a task drops it, its retry and its counters, and reports whether the
   ledger knew it. It gives no credit back.
2. Pruning forgets every idle task and returns the ids of the tasks it forgot, sorted.

R9. Writing the ledger down and picking it up

1. A ledger can be written down as bytes and picked up again from those bytes and a
   policy.
2. The ledger picked up works under the policy it is picked up with: its pools, and the
   retries, ratio, reserve and concurrency of each.
3. Each pool keeps the credit it held, but never more than its reserve. A pool the
   written ledger did not have starts with its full reserve. Counts towards the next
   credit are not carried: every pool counts from 0. Each pool keeps its `earned` and
   `spent` totals; a pool the written ledger did not have starts both at 0.
4. Each task picked up keeps its pool, its failure instant, its payload and its lifetime
   counters.
5. What a streak has used, it has used. Each task picked up keeps the retries its streak
   had used, unchanged: picking up neither forgives them nor adds to them.
6. Nothing is in flight after picking up. A retry that was in flight is lost: no outcome
   will be reported for it, and the credit its release spent stays spent.
7. A task that was abandoned is still abandoned, and a task that was idle is still idle.
8. A task whose pool the policy does not have is dropped.
9. Picking up anything that is not exactly bytes a ledger wrote (anything that is not
   bytes, junk, a truncated copy, a copy with a byte changed or a copy with bytes
   added) raises the retry credit state error, which is a `ValueError` and a taskiq
   `TaskiqError`.

R10. The smart retry middleware

1. `SmartRetryMiddleware` accepts a retry credit policy, a store for the written-down
   ledger and a clock that returns the current instant; all three are optional. The
   clock defaults to `time.time`. A policy or a store of the wrong type raises
   `TypeError`. Without a policy the middleware behaves as before.
2. A middleware with a policy has a ledger working under it, created with the
   middleware. Credit applies to a task when the middleware has a ledger and the task's
   pool is one of the policy's pools. The pool of a task is its `retry_pool` label, or
   `default` when it has none. Tasks credit does not apply to are retried exactly as
   before.
3. When a task credit applies to fails and the middleware retries failures of that kind
   for that task (the existing checks on the exception type, on `NoResultError` and on
   the `retry_on_error` label), the failure is reported to the ledger with the task id,
   the pool, the clock's instant and the message as JSON (`model_dump_json()`) as
   payload, in place of the `max_retries` check. When the failure is queued and
   `no_result_on_retry` is set, the result's error is replaced with `NoResultError`.
   The middleware then sends what the ledger releases.
4. When a run of a task credit applies to ends without an error, a success is reported to
   the ledger for the task and its pool, and the middleware then sends what the ledger
   releases.
5. Sending what the ledger releases: the ledger releases, and each task released is
   sent again, in release order. Its message is rebuilt from its payload and kicked the
   way the middleware sends retries, through `on_send`, with the same task id and
   labels, the `_retries` label set to the retries its streak has used, and the delay
   `make_delay` gives for that number. A task released without a payload is not sent.
6. On startup, a middleware with a ledger and a store picks the ledger up from what the
   store loads, under its policy. When the store holds nothing, or holds something that
   cannot be picked up, the middleware keeps the ledger it has and logs a warning. In
   every case it then sends what the ledger releases.
7. On shutdown, a middleware with a ledger and a store prunes the ledger and then
   writes it down into the store.
8. A file store keeps the written-down ledger in a file at a path. Loading gives the
   file's bytes, or nothing when there is no file, and creates nothing. Saving replaces
   the file as a whole: the bytes are written to a temporary file in the same directory
   and moved over the old copy, so the old copy is never written in place and a reader
   never sees part of one copy and part of another. No temporary file stays behind.
   Missing parent directories are created. Saving anything that is not bytes raises
   `ValueError` and leaves the file as it was. A store on the same path in a new process
   loads what the last save wrote.
9. The worker command takes `--retry-credit-file PATH`. With it, every smart retry
   middleware of the broker that has a policy keeps its ledger in a file store on that
   path, in place of any store it was given; this is applied after the tasks are
   imported and before the broker starts. When no middleware of the broker has a policy,
   nothing is kept and a warning is logged. Without the option, the stores the
   middlewares were given are left as they are.

R11. Replaying events

1. A recorded sequence of events can be replayed through a ledger, in order, starting
   from a new ledger or continuing a given one. The events are reporting a failure,
   reporting a success and releasing.
2. The replay reports how many failures had each of the four results, the ids released
   in the order they were released, how many successes were reported, the credit and the
   `earned` and `spent` totals of every pool at the end, and the tasks abandoned at the
   end.
3. Failure instants in a replayed sequence must not go backwards, and every event must
   be one of the three kinds with the right number of items; otherwise `ValueError` is
   raised.
4. The same sequence can be replayed under several policies, giving one summary per
   policy in the order the policies were given.

## Interface

New module `taskiq/middlewares/retry_credit.py`; its two errors live in
`taskiq/exceptions.py` with taskiq's other errors. Everything below is importable as
`from taskiq.middlewares.retry_credit import ...`.

    DEFAULT_POOL: str = "default"
    POOL_LABEL: str = "retry_pool"

    class Admission:
        QUEUED = "queued"
        MERGED = "merged"
        REFUSED = "refused"
        ABANDONED = "abandoned"

    class CreditState:
        IDLE = "idle"
        WAITING = "waiting"
        IN_FLIGHT = "in_flight"
        ABANDONED = "abandoned"

    class RetryCreditError(taskiq.exceptions.TaskiqError): ...
    class RetryCreditStateError(RetryCreditError, ValueError): ...

    class CreditPool:
        def __init__(self, name: str, retries: int = 3, ratio: int = 10,
                     reserve: int = 10, concurrency: int = 0) -> None
            # ValueError as in R1
        name: str                    # read-only properties
        retries: int
        ratio: int
        reserve: int
        concurrency: int
        def __eq__(self, other) -> bool   # equal when all five values are

    class RetryCreditPolicy:
        def __init__(self, pools: Iterable[CreditPool] | None = None) -> None
            # ValueError as in R1
        pools: list[CreditPool]      # read-only property, ordered by name
        def pool_names(self) -> list[str]            # sorted
        def pool(self, name: str) -> CreditPool | None
        def __eq__(self, other) -> bool   # equal when the pools are

    class CreditLedger:
        def __init__(self, policy: RetryCreditPolicy | None = None) -> None
            # None gives RetryCreditPolicy(); anything that is not a policy: ValueError
        policy: RetryCreditPolicy    # read-only property

        def fail(self, task_id: str, pool: str, now: float,
                 payload: str | None = None) -> str    # an Admission value
        def release(self) -> list[str]
        def succeed(self, task_id: str, pool: str) -> None
        def forget(self, task_id: str) -> bool
        def prune(self) -> list[str]                  # ids forgotten, sorted

        def known(self) -> list[str]                  # sorted
        def knows(self, task_id: str) -> bool
        def pool_of(self, task_id: str) -> str
        def state(self, task_id: str) -> str          # a CreditState value
        def used(self, task_id: str) -> int           # retries the streak has used
        def retries_left(self, task_id: str) -> int
        def failed_at(self, task_id: str) -> float | None
            # None unless waiting or in flight
        def payload(self, task_id: str) -> str | None
        def counters(self, task_id: str) -> dict[str, int]
            # {'failed', 'queued', 'merged', 'refused', 'released', 'succeeded'}
        def waiting(self) -> list[str]                # in release order
        def in_flight(self) -> list[str]              # sorted
        def abandoned(self) -> list[str]              # sorted
        def describe(self, task_id: str) -> dict[str, Any]
            # {'task_id': str, 'pool': str, 'state': str, 'used': int,
            #  'retries': int (of its pool), 'retries_left': int,
            #  'failed_at': float | None, plus the six counters}

        def credit(self, pool: str) -> int
        def progress(self, pool: str) -> int
            # first-attempt successes counted towards the pool's next credit
        def pool_state(self, pool: str) -> dict[str, Any]
            # {'pool': str, 'retries': int, 'ratio': int, 'reserve': int,
            #  'concurrency': int, 'credit': int, 'progress': int,
            #  'earned': int, 'spent': int,
            #  'waiting': int, 'in_flight': int, 'abandoned': int}
            # the last three count the pool's tasks in that state
        # credit, progress and pool_state raise KeyError for a pool the policy
        # does not have

        def write(self) -> bytes
        @classmethod
        def read(cls, data: bytes,
                 policy: RetryCreditPolicy | None = None) -> "CreditLedger"
            # RetryCreditStateError on bad data

    def read(data: bytes, policy: RetryCreditPolicy | None = None) -> CreditLedger
        # same as CreditLedger.read

    Every CreditLedger method that takes a task id raises KeyError for a task the
    ledger does not know, except fail, succeed, knows, forget and prune. A task id must be a
    non-empty str, otherwise ValueError.

    class CreditStore(abc.ABC):
        async def load(self) -> bytes | None     # abstract
        async def save(self, data: bytes) -> None   # abstract

    class InMemoryCreditStore(CreditStore):
        def __init__(self, data: bytes | None = None) -> None
        data: bytes | None           # what was saved last
        # save() of anything that is not bytes raises ValueError

    class FileCreditStore(CreditStore):        # R10.8
        def __init__(self, path: str | os.PathLike[str]) -> None
            # ValueError for an empty path, or one that is not a str or os.PathLike
        path: pathlib.Path           # read-only property
        # load(): the file's bytes, or None when the file does not exist
        # save() of anything that is not bytes raises ValueError

    def replay(events: Iterable[tuple], policy: RetryCreditPolicy | None = None,
               ledger: CreditLedger | None = None) -> dict[str, Any]
        # events: ("fail", task_id, pool, now), ("succeed", task_id, pool), ("release",)
        # with `ledger` given, continues it and ignores `policy`
        # returns {'admissions': {Admission value: int} for all four values,
        #          'released': list[str] in release order, over every release event,
        #          'successes': int,
        #          'credit': {pool name: int} for every pool of the policy,
        #          'earned': {pool name: int} for every pool of the policy,
        #          'spent': {pool name: int} for every pool of the policy,
        #          'abandoned': list[str], sorted,
        #          'ledger': the CreditLedger after the last event}
    def compare_policies(events: Iterable[tuple],
                         policies: Iterable[RetryCreditPolicy]) -> list[dict[str, Any]]

Also exported from `taskiq.middlewares` and from `taskiq`: `CreditPool`,
`RetryCreditPolicy`, `CreditStore`, `InMemoryCreditStore`, `FileCreditStore`; from
`taskiq`: `RetryCreditError`, `RetryCreditStateError`.

Existing names, changed:

`taskiq/middlewares/smart_retry_middleware.py` (`SmartRetryMiddleware`)
- `__init__(..., types_of_exceptions=None, credit: RetryCreditPolicy | None = None,
  credit_store: CreditStore | None = None, clock: Callable[[], float] | None = None)`,
  the three new parameters after the existing ones, kept as the attributes `credit`,
  `credit_store` and `clock` (`clock` is `time.time` when None is given).
- `credit_ledger: CreditLedger | None` — `CreditLedger(credit)` when a policy is given,
  else None; replaced when a ledger is picked up.
- `def credit_pool_of(self, message: TaskiqMessage) -> str | None` — the task's pool
  when credit applies to it (R10.2), else None.
- `async def release_credit(self) -> list[str]` — sends what the ledger releases
  (R10.5) and returns the ids of the tasks sent, in order; `[]` without a ledger.
- `async def startup(self) -> None` (R10.6), `async def shutdown(self) -> None` (R10.7);
  both do nothing without a ledger or without a store.
- `async def post_execute(self, message: TaskiqMessage, result: TaskiqResult[Any]) -> None`
  (R10.4).
- `on_error` as in R10.3.

`taskiq/cli/worker/args.py` (`WorkerArgs`)
- `retry_credit_file: str | None = None` — set by `--retry-credit-file PATH` in
  `from_cli`.

`taskiq/cli/worker/run.py`
- `def use_retry_credit_file(broker: AsyncBroker, path: str) -> int` — R10.9; returns
  how many middlewares were given the file store.
- `start_listen` applies `args.retry_credit_file` through it.

Existing names, unchanged, that work with the feature: `taskiq.InMemoryBroker`,
`taskiq.message.BrokerMessage` (what a broker's `kick` receives, so also what a retry the
middleware sends arrives as), `taskiq.TaskiqMessage`, `taskiq.TaskiqResult`, `taskiq.exceptions.NoResultError`,
`taskiq.exceptions.TaskiqError`.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
