## Role

You are a senior python engineer working in the `cylc/cylc-flow` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Stop calling xtrigger functions that keep failing

Cylc schedulers call xtrigger functions (`workflow_state`, `echo`, `xrandom` and
user-defined functions in `lib/python`) at their declared interval until they are
satisfied. When a function raises, exits non-zero or prints something that is not
an answer, the scheduler logs `ERROR in xtrigger ...` and then calls it again at the
next interval, for ever. A function that is broken for good (a typo in a module, a
remote service that has been retired, a credentials file that has expired) floods
the workflow log, occupies a slot in the process pool on every interval, and gives
the operator no signal other than a log line repeated thousands of times. Nothing
about the failures survives a restart, so a restarted workflow starts hammering the
broken function again from scratch.

Workflow owners want to declare how many consecutive errors they are prepared to
tolerate, how long the scheduler should wait before calling an erroring function
again, and to have the scheduler give up on a function that has used up its
tolerance, leaving the tasks that depend on it waiting rather than retrying for
ever. Any real answer from the function, satisfied or not, shows it is working
again and clears the count. The record of consecutive errors must be kept in the
workflow database, so that a restart carries on where the previous run left off,
and a reload with new settings must apply them to the record already held. An
operator who has fixed the cause must be able to have the function called again
by setting the xtrigger prerequisite unsatisfied with `cylc set`.

The bookkeeping must be deterministic: the record never reads a clock itself, and
every time-sensitive decision is taken at an instant passed in by the scheduler.

## Requirements (observable behavior)

# Requirements

Instants are seconds since the epoch (floats). The book of errors never reads a
clock; the xtrigger manager passes it the current instant, which it reads with the
`time()` function that `cylc/flow/xtrigger_mgr.py` already imports.

## R1. The error policy

R1.1 An error policy has a limit and a list of delays. The limit is the number of
consecutive errors after which the scheduler gives up calling a function; no limit
(None) means it never gives up. A limit must be an integer of at least 1 (booleans
are not integers here); anything else is refused with `ValueError`.

R1.2 The delays are seconds to wait after the first, second, third ... consecutive
error before the function may be called again. The last delay applies to every
further error. No delays means no extra wait after an error. Each delay must be a
non-negative int or float (not a boolean), and the delays must be given as a
sequence; anything else is refused with `ValueError`. The policy holds its delays as
a tuple of floats.

R1.3 A policy is immutable, and two policies with the same limit and delays are
equal.

R1.4 The workflow configuration takes the policy from two new `[scheduling]`
settings: `xtrigger error limit` (an integer, not set by default) and
`xtrigger error delays` (a list of ISO 8601 durations, not set by default, e.g.
`PT1M, 2*PT5M`). Not setting them gives the default policy (no limit, no delays),
under which the scheduler behaves as it does today. A limit below 1 is a
`WorkflowConfigError` when the configuration is loaded. The policy is held by the
configuration's xtrigger collator, and passed to the xtrigger manager with the
xtriggers.

## R2. What counts as an error

R2.1 A call of an xtrigger function answers when its process exits with code 0 (or
no code is recorded) and its standard output reads as a JSON pair: whether the
xtrigger is satisfied, and its results. A satisfied answer and an unsatisfied
answer are both answers.

R2.2 Every other call errors: the function raised, the process exited with a
non-zero code (even if its output could be read), its output is missing or cannot
be read as a JSON pair, or the call was cut short and never answered (it timed out,
its process was killed, or the pool refused to run it). An errored call counts in
its series like any other errored call.

R2.3 An errored call never satisfies the xtrigger. The existing warning
`ERROR in xtrigger <signature>` (with the function's standard error) is still
logged for a non-zero exit, and remains the last message logged for that call.

R2.4 Clock xtriggers (`wall_clock`), which are checked in the scheduler itself,
never error and are not in the book.

## R3. Series and delays

R3.1 The book keeps at most one series per xtrigger signature. A series opens with
the first call made after the function last answered (or the first call ever), and
counts the calls made in it and how many of them errored. Only one call of a
signature is out at a time: a call made and not yet answered or errored.

R3.2 An answer closes the series: its errors are forgotten, it is gone from the
book, and the function may be called again at once as far as the book is
concerned (its normal interval still applies). The errors that count towards the
limit are therefore the consecutive errors since the last answer, not a lifetime
total.

R3.3 Each error is recorded at an instant. After an error, the next call is due
at that instant plus the delay for the number of errors in the series; with no
delays it is due at the instant of the error.

R3.4 While a call is out, no other call of that signature may be made, and the
series has no next call.

R3.5 The book refuses (with `ValueError`) to record a call it does not allow at
that instant. An answer or an error reported for a signature with no call out is
ignored and changes nothing.

R3.6 The manager asks the book before each call of a function and does not call it
when the book does not allow it; the existing interval check still applies on top.
When it hands a call to the process pool it records the call in the book. When the
call comes back it records the answer or the error.

## R4. Giving up, forgiving and forgetting

R4.1 A series is given up when it has no call out and its errors have reached the
limit in force. A given-up function is not called again, its series has no next
call, and the tasks that depend on the xtrigger stay waiting with the prerequisite
unsatisfied. Giving up is logged as an error.

R4.2 Forgiving a series clears its errors. If no call is out, the series is closed.
If a call is out, the series starts again with that call alone (one call, no
errors), and the call may still answer or error.

R4.3 Setting an xtrigger prerequisite of a task unsatisfied (`cylc set
--pre=xtrigger/<label>:unsatisfied`, which goes through the manager's
`force_satisfy`) forgives the series of that xtrigger's signature for the task,
whether or not the prerequisite was already unsatisfied. Setting it satisfied does
not change the book.

R4.4 Forgetting a series drops it entirely, including a call out; a later answer or
error for that call is ignored. The manager forgets the series of a signature when
housekeeping finds no task that still needs it (and no call of it is out).

## R5. Writing the book down and picking it up

R5.1 The book is written down as rows, one per open series, sorted by signature:
`(signature, calls, errors, error_at)`, where `calls` is the number of calls the
series has made, `errors` how many of them errored, and `error_at` the instant of
the latest error (None if none).

R5.2 Every change to the book made by the manager (a call recorded, an answer, an
error, a forgiven or forgotten series, a reload) is followed by writing the whole
book to the workflow database with `put_xtrigger_errors(rows)`, which replaces the
contents of a new table `xtrigger_errors` with columns `signature` (primary key),
`calls` (INTEGER), `errors` (INTEGER) and `error_at` (REAL).

R5.3 On restart the scheduler reads the rows of `xtrigger_errors` with the DAO's
`select_xtrigger_errors_for_restart()` and gives them to the manager's
`load_error_book(rows, now)` with the current instant, after the xtriggers and their
policy have been loaded. The manager picks the book up under the policy now in
force and writes it back to the database. Rows read back from the database may be
tuples or lists.

R5.4 Picking a book up at an instant `now` under a policy gives a book with that
policy in force holding the series in the rows. A row is refused (`ValueError`) if
it is not a sequence of four items, its signature is not a non-empty string, its
calls or errors are not integers, its calls are below 1, its errors are negative or
greater than its calls, or its `error_at` is neither None nor a number. Two rows for
the same signature are refused.

## R6. New policies

R6.1 Putting a new policy in force (a reload, or picking the book up under a
different policy) keeps every series and the errors it has made, and judges them
under the new policy: a cut limit gives up a series whose errors have reached it,
a grown or removed limit makes a given-up series callable again, and new delays
decide when the next call is due.

R6.2 A call already out when the limit is cut may still answer or error; the
series is judged when it does.

R6.3 Reconfiguring reports the signatures that are given up under the new policy
and were not under the old one, and the manager logs each of them as given up.

## Interface

# Interface

## New module `cylc/flow/xtrigger_book.py`

```python
@dataclass(frozen=True)
class ErrorPolicy:
    limit: Optional[int] = None
    delays: Tuple[float, ...] = ()     # any sequence accepted; stored as a tuple of floats

    def delay_for(self, errors: int) -> Optional[float]
        # wait after this many consecutive errors: delays[errors - 1], the last
        # delay repeating; None if there are no delays or errors < 1
    def exhausted(self, errors: int) -> bool
        # True if limit is not None and errors >= limit


@dataclass(frozen=True)
class SeriesView:
    signature: str
    calls: int                 # calls made in the series
    errors: int                # errored calls in the series
    given_up: bool
    next_call: Optional[float] # instant the next call is due; None while a call
                               # is out or when given up


class XtriggerBook:
    def __init__(self, policy: Optional[ErrorPolicy] = None) -> None
        # None -> ErrorPolicy(); anything but an ErrorPolicy -> TypeError

    @property
    def policy(self) -> ErrorPolicy

    def reconfigure(self, policy: ErrorPolicy) -> List[str]
        # puts policy in force; returns signatures newly given up, sorted;
        # anything but an ErrorPolicy -> TypeError

    def view(self, signature: str) -> Optional[SeriesView]   # None: no open series
    def signatures(self) -> List[str]                        # open series, sorted
    def given_up(self) -> List[str]                          # given-up signatures, sorted
    def errors_left(self, signature: str) -> Optional[int]
        # limit minus the series' errors, never below 0 (0 errors if no open
        # series); None when the policy has no limit
    def may_call(self, signature: str, now: float) -> bool

    def called(self, signature: str, now: float) -> None     # ValueError if not allowed
    def answered(self, signature: str, now: float) -> bool
        # True if a call was out and the series is now closed; False (no change) otherwise
    def errored(self, signature: str, now: float) -> Optional[SeriesView]
        # view after recording the error; None (no change) if no call was out
    def forgive(self, signature: str) -> bool                # False: no open series
    def forget(self, signature: str) -> bool                 # False: no open series

    def rows(self) -> List[Tuple[str, int, int, Optional[float]]]
        # (signature, calls, errors, error_at), sorted by signature

    @classmethod
    def from_rows(
        cls,
        rows: Iterable[Sequence[object]],
        policy: Optional[ErrorPolicy] = None,   # None -> ErrorPolicy()
        now: float = 0.0,
    ) -> 'XtriggerBook'                         # ValueError for refused rows
```

## `cylc/flow/xtrigger_mgr.py`

```python
class XtriggerCollator:
    error_policy: ErrorPolicy      # set in __init__ to ErrorPolicy();
                                   # update(other) copies other.error_policy

class XtriggerManager:
    error_book: XtriggerBook       # set in __init__ to XtriggerBook()

    def add_xtriggers(self, xtriggers: XtriggerCollator, reload=False) -> None
        # existing; also puts xtriggers.error_policy in force in error_book
        # (series kept) and logs signatures newly given up
    def load_error_book(self, rows, now: float) -> None
        # replaces error_book with XtriggerBook.from_rows(rows, <policy in force>, now)
        # and writes it to the DB; ValueError for refused rows
    def call_xtriggers_async(self, itask) -> None   # existing
    def callback(self, ctx: SubFuncContext) -> None # existing
    def force_satisfy(self, itask, xtriggers: Dict[str, bool], log: bool = True) -> None  # existing
    def housekeep(self, itasks) -> None             # existing
```

## Database

```python
# cylc/flow/rundb.py
class CylcWorkflowDAO:
    TABLE_XTRIGGER_ERRORS = "xtrigger_errors"
    # columns: signature (primary key), calls INTEGER, errors INTEGER, error_at REAL
    def select_xtrigger_errors_for_restart(self) -> List[Tuple[str, int, int, Optional[float]]]

# cylc/flow/workflow_db_mgr.py
class WorkflowDatabaseManager:
    TABLE_XTRIGGER_ERRORS = CylcWorkflowDAO.TABLE_XTRIGGER_ERRORS
    def put_xtrigger_errors(self, rows) -> None
        # queue statements replacing the whole table with these rows
```

## Configuration (`[scheduling]`)

| setting | type | default |
|---|---|---|
| `xtrigger error limit` | integer | not set (no limit) |
| `xtrigger error delays` | interval list (ISO 8601 durations) | not set (no delays) |

`WorkflowConfig.xtrigger_collator.error_policy` is the resulting `ErrorPolicy`
(delays in seconds, as floats).

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
