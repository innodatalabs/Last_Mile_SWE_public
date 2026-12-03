## Role

You are a senior unknown engineer working in the `pallets/click` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Carrying a conversation across invocations

A command that configures something asks questions. Which questions depend on
earlier answers: pick a backend and you are asked for its connection details,
pick a different one and you are asked for something else entirely. Nobody
sits through forty of them in one go, so the command saves what was answered
and picks up where it left off.

Saving the answers is easy. Trusting them later is not, and this is where
every one of these tools goes wrong in the same way.

The questions change between runs. A choice is withdrawn, so an answer that
was valid is no longer one of the options. A question is dropped, so an
answer refers to something that no longer exists. An answer was given six
months ago and nobody believes it any more. Each of those is easy enough to
spot on its own, and tools do spot them: they walk the saved answers, test
each one, and drop the ones that fail.

What they miss is that answers are not independent. The only reason the
command asked about the connection string is that the backend answer said
Postgres. If the backend answer can no longer be trusted, the command was
never entitled to ask the follow-up, and the saved answer to it is not a fact
about anything. Walking the list and testing each answer on its own will keep
it, because on its own it looks perfectly fine. The user is then not asked a
question whose premise has gone, and the configuration that comes out is one
nobody ever chose.

The other half is what happens once the untrustworthy answers are gone.
Answering one question can open others that were closed, so the command
cannot simply walk the list once; it has to keep going round until a circuit
opens nothing new. And it cannot do all of it in one invocation, because
there is a limit on how much it is reasonable to ask someone in one sitting.

What is wanted is something that takes a script of questions and what an
earlier run saved, works out what of it can still be trusted, and then asks as
much as it is allowed to, so that the next invocation can carry on.
## What is wanted

Three things, and the order they are described in is the order they matter in.

A conversation: a script of questions, what an earlier run settled, and how much this
invocation is allowed to ask. Not a walk down a list -- a conversation, in passes, where
settling one question may open others that were closed, and the allowance runs out where
it runs out.

A reckoning of what was inherited. A saved answer is only worth having if it can be
trusted, so each one is weighed before a single question is put: the script may no longer
hold its question, it may be older than the run will accept, and its question may no
longer take it. A question is asked because of what came before it, and an answer is worth
no more than the answers it stands on.

A record that can be put away and taken out again. What is written down is the answers and
when they were given, and nothing else -- no script and no allowance. What is settled, what
is open and how far this invocation can get are worked out again every time.

Around that, enough to work with a script at all: add and drop questions, rewire what they
need and change what they take, rename and reorder, ask what can ever be settled and what
never can, count what a conversation came to, and say how far along it is.

## Constraints

This arranges what it is given and reports on it. It reads no file, opens no network
connection, consults no environment, runs no command, starts no threads and reads no
clock. The script, the record, the answers, the allowance, the moment and the span are all
handed to it, and it puts no question to anybody: answering is the caller's.

It is written as a package under `src/click/`, and nothing in the library is replaced: the
one existing file it touches gains a method and loses nothing.

## Requirements (observable behavior)

# Requirements

## R1 Names and moments

A name is a string of one or more characters, beginning with a letter or an
underscore, and containing only letters, digits and underscores. Letters are
ASCII. Anything else is not a name.

A moment is a whole number of zero or more. So is a budget, and so is a span.

## R2 The vocabulary

R2.1 An ask has a name, the names of the asks it needs answered first, and the
answers it will take. An ask that will take no particular answers will take
any. An ask does not need itself.

R2.2 `needs` keeps the order it was given, with any repeat after the first
removed. `choices` keeps the order it was given and no answer twice. `takes`
is true when the ask would take that answer. `wants` is true when the ask
needs the given one first.

R2.3 A reply has a name, an answer, and the moment it was given.
`age_at` gives how long ago that was.

R2.4 A script is a run of asks, in the order they are put, no name twice.
`holds`, `ask_for` and `names` read it. A script may be gone over one ask at
a time, and answers to `__len__` with how many asks it holds.

R2.5 A record is a run of replies, in the order they were put down, no name
twice. `holds`, `reply_for` and `names` read it. A record may be gone over one
reply at a time, and answers to `__len__` with how many replies it holds.

R2.6 `rewired`, `reoffered`, `renamed`, `revalued` and `moved` each give back
another ask or reply, changed in the one way, leaving the one they were given
alone.

## R3 What a reply rests on

R3.1 A reply rests on the replies to the asks its own ask needs.

R3.2 A reply can be trusted only while every reply it rests on can be trusted.

R3.3 A reply cannot be trusted on its own when the script holds no ask of its
name, when a span is given and it was put down more than that span before the
moment the run starts, or when its ask will not take its answer.

## R4 Settling what is inherited

R4.1 `settle` is given a script, a record, a moment and a span, and gives the
replies the run inherits together with the rest, each of the rest with the
reason it was not inherited.

R4.2 The reasons are `NO_SUCH_ASK`, `TOO_OLD`, `NOT_A_CHOICE` and
`RESTS_ON_STRUCK`, and the last of those is the reason for a reply that could
have been trusted on its own.

R4.3 Both runs come back in the order the record holds them.

R4.4 `trusted` and `struck` give the two separately. `struck_for` gives one
reply's reason, and nothing for a reply that was inherited.

R4.5 A record of nothing, and no record at all, are the same thing.

## R5 Putting the asks

R5.1 An ask is open when the script holds it, it is not already settled, and
every ask it needs is settled.

R5.2 `parley` is given a script, a record, a way of answering, a budget, a
moment and a span. It settles what it inherits, then puts open asks until the
budget is spent or a pass over the script puts none.

R5.3 A pass goes over the asks in the order the script puts them, putting each
that is open when it is reached. A pass that puts none is not a pass made,
and ends the putting.

R5.4 The budget is how many asks may be put. Nothing is put once it is spent.

R5.5 The way of answering may be a mapping from name to answer, or something
callable that is given the ask. Where it offers nothing for an ask, the
answer is the first of that ask's choices, or the empty string where it has
none. Where it offers an answer the ask will not take, the ask is not put.

R5.6 Every reply put this time is given the moment the run started.

## R6 What a parley came to

R6.1 A parley carries what it settled, what it put this time, what it threw
away, and how many passes it made.

R6.2 What it settled comes back with the inherited replies first, in the order
the record held them, and then those put this time, in the order they were
put.

R6.3 `settled`, `asked`, `thrown` and `passes` read those. `value_of` gives
what was settled on for one ask. `carried` gives what it settled as a record a
later run can inherit.

## R7 Reading a script

R7.1 `needs_of` and `needed_by` give what an ask needs and what needs it, each
in the order the script puts them.

R7.2 `behind` gives everything an ask needs at any remove, whether the script
holds it or not, and never the ask itself.

R7.3 `reachable` gives the asks that could be settled given enough
invocations, in the order the script puts them, and `unreachable` the rest.

R7.4 `dangling` gives the asks needing something the script does not hold.

R7.5 `depth_of` gives the longest run of asks that must be settled before the
given one, counting the given one as zero and never counting an ask twice
along a route.

R7.6 `open_now` gives the asks that are open, given what is settled.

R7.7 `rounds_needed` gives how many passes it takes to settle everything that
can be settled, starting from nothing.

## R8 Changing a script or a record

R8.1 `add`, `drop`, `rewire`, `reoffer`, `rename` and `reordered` each give
back another script, changed in the one way, leaving the one they were given
alone. `rename` changes the name wherever it appears, including in what other
asks need.

R8.2 `forget`, `put_down` and `trimmed` each give back another record in the
same way. `put_down` replaces a reply of the same name where it stands, and
adds at the end otherwise.

## R9 The written form

R9.1 `write` gives bytes; `read` gives back a record holding the same replies
in the same order. The format is yours to choose. `read` must accept anything
`write` produced and nothing else.

## R10 Counting

R10.1 `survey` gives a dictionary with exactly these keys, each mapping to an
integer:
* `settled` — how many asks the parley settled in all,
* `asked` — how many it put this time,
* `inherited` — how many it took from the record,
* `thrown` — how many inherited replies it would not take,
* `passes` — how many times it went over the script.

R10.2 `tally` gives a dictionary whose keys are the asks of the script and
whose value for each is how many asks it needs answered first.

R10.3 `left_to_ask` gives the asks that could still be settled and have not
been, in the order the script puts them. `share` gives how many of the
reachable asks are settled, divided by how many are reachable, as a float, and
`0.0` when none are. `rounds_left` gives how many more passes it would take.
`stuck` gives the asks that can never be settled.

R10.4 `describe_ask`, `describe_parley`, `explain_throw` and `summarise` each
give a single-line string, with no leading or trailing whitespace and no
newline. Their exact wording is yours to choose. `explain_throw` is given a
name and says why that inherited reply was not taken.

## R11 When things are refused

These are the only circumstances in which anything here raises. Each case
names its own exception.

* A string that is not a name, given to anything that takes a name, raises
  `BadName`.
* A run of names that is not one raises `BadName`.
* A moment, a budget or a span that is not a whole number raises `BadTick`.
* A moment, a budget or a span that is negative raises `BadTick`.
* An ask that needs itself raises `BadAsk`.
* An ask whose choices are not a run of strings raises `BadAsk`.
* An ask with the same choice twice raises `BadAsk`.
* A reply whose answer is not a string raises `BadReply`.
* A script that is not a run of asks raises `BadScript`.
* A script with the same ask twice raises `BadScript`.
* A record that is not a run of replies raises `BadRecord`.
* A record with the same reply twice raises `BadRecord`.
* `ask_for` and `reply_for`, given a name that is not there, raise
  `UnknownAsk`. So do `drop`, `rewire`, `reoffer`, `rename`, `forget`,
  `needs_of`, `needed_by`, `behind`, `depth_of` and `value_of`.
* `add` with a name already in the script raises `BadScript`.
* `reordered` with anything other than the script's own names raises
  `BadScript`.
* `settle`, `trusted`, `struck`, `struck_for` and `parley`, given something
  that is not a script, raise `BadScript`; given something that is neither a
  record nor nothing, they raise `BadRecord`.
* `parley`, given a way of answering that is neither a mapping nor callable
  nor nothing, raises `BadScript`.
* `write`, given something that is not a record, raises `BadRecord`.
* `read`, given anything other than bytes that `write` produced, raises
  `DamagedRecord`.
* `survey`, `left_to_ask`, `share`, `rounds_left`, `describe_parley`,
  `explain_throw` and `summarise`, given something that is not a parley,
  raise `BadScript`.
* `describe_ask` and `summarise`, given something that is not a script, raise
  `BadScript`; `describe_ask`, given a name the script does not hold, raises
  `UnknownAsk`.

Nothing else raises. In particular an ask may need a name the script does not
hold, a record may hold a reply for an ask the script does not hold, a budget
of zero is allowed, a span of zero means no reply is too old, and `trimmed`
accepts names the record does not hold.

## Interface

# Interface

The package is `click.parley`, under `src/click/`. Everything below is
importable from it directly.

```python
from click.parley import (
    Ask, Reply, Script, Record, Parley,
    parley, settled, asked, thrown, passes, value_of, carried,
    settle, trusted, struck, struck_for,
    NO_SUCH_ASK, TOO_OLD, NOT_A_CHOICE, RESTS_ON_STRUCK, REASONS,
    needs_of, needed_by, behind, reachable, unreachable, dangling,
    depth_of, open_now, rounds_needed,
    add, drop, rewire, reoffer, rename, reordered,
    forget, put_down, trimmed,
    survey, tally, left_to_ask, share, rounds_left, stuck,
    describe_ask, describe_parley, explain_throw, summarise,
    write, read,
    ParleyError, BadName, BadAsk, BadScript, BadReply, BadRecord, BadTick,
    UnknownAsk, DamagedRecord,
)
```

## The vocabulary

```python
@dataclass(frozen=True)
class Ask:
    name: str
    needs: tuple[str, ...] = ()
    choices: tuple[str, ...] = ()

    def rewired(self, needs) -> Ask: ...
    def reoffered(self, choices) -> Ask: ...
    def renamed(self, now: str) -> Ask: ...
    def takes(self, value: str) -> bool: ...
    def wants(self, name: str) -> bool: ...


@dataclass(frozen=True)
class Reply:
    name: str
    value: str = ""
    at: int = 0

    def revalued(self, value: str) -> Reply: ...
    def moved(self, at: int) -> Reply: ...
    def age_at(self, now: int) -> int: ...


@dataclass(frozen=True)
class Script:
    asks: tuple[Ask, ...] = ()

    def holds(self, name: str) -> bool: ...
    def ask_for(self, name: str) -> Ask: ...
    def names(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class Record:
    replies: tuple[Reply, ...] = ()

    def holds(self, name: str) -> bool: ...
    def reply_for(self, name: str) -> Reply: ...
    def names(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class Parley:
    settled: tuple[Reply, ...] = ()
    asked: tuple[str, ...] = ()
    thrown: tuple[tuple[str, str], ...] = ()
    passes: int = 0

    def holds(self, name: str) -> bool: ...
    def reply_for(self, name: str) -> Reply: ...
    def record(self) -> Record: ...
```

`Script` and `Record` are both iterable and both implement `__len__`.

## Signatures

```python
def parley(script: Script, record: Record = None, answers=None,
           budget: int = 0, now: int = 0, span: int = 0) -> Parley: ...
def settled(one: Parley) -> tuple[str, ...]: ...
def asked(one: Parley) -> tuple[str, ...]: ...
def thrown(one: Parley) -> tuple[tuple[str, str], ...]: ...
def passes(one: Parley) -> int: ...
def value_of(one: Parley, name: str) -> str: ...
def carried(one: Parley) -> Record: ...

def settle(script: Script, record: Record,
           now: int = 0, span: int = 0) -> tuple[tuple[Reply, ...],
                                                 tuple[tuple[str, str], ...]]: ...
def trusted(script: Script, record: Record, now: int = 0,
            span: int = 0) -> tuple[Reply, ...]: ...
def struck(script: Script, record: Record, now: int = 0,
           span: int = 0) -> tuple[tuple[str, str], ...]: ...
def struck_for(script: Script, record: Record, name: str, now: int = 0,
               span: int = 0) -> str | None: ...

def needs_of(script: Script, name: str) -> tuple[str, ...]: ...
def needed_by(script: Script, name: str) -> tuple[str, ...]: ...
def behind(script: Script, name: str) -> frozenset[str]: ...
def reachable(script: Script) -> tuple[str, ...]: ...
def unreachable(script: Script) -> tuple[str, ...]: ...
def dangling(script: Script) -> tuple[str, ...]: ...
def depth_of(script: Script, name: str) -> int: ...
def open_now(script: Script, settled) -> tuple[str, ...]: ...
def rounds_needed(script: Script) -> int: ...

def add(script: Script, ask: Ask) -> Script: ...
def drop(script: Script, name: str) -> Script: ...
def rewire(script: Script, name: str, needs) -> Script: ...
def reoffer(script: Script, name: str, choices) -> Script: ...
def rename(script: Script, name: str, now: str) -> Script: ...
def reordered(script: Script, names) -> Script: ...
def forget(record: Record, name: str) -> Record: ...
def put_down(record: Record, reply: Reply) -> Record: ...
def trimmed(record: Record, names) -> Record: ...

def survey(one: Parley) -> dict[str, int]: ...
def tally(script: Script) -> dict[str, int]: ...
def left_to_ask(script: Script, one: Parley) -> tuple[str, ...]: ...
def share(script: Script, one: Parley) -> float: ...
def rounds_left(script: Script, one: Parley) -> int: ...
def stuck(script: Script, one: Parley) -> tuple[str, ...]: ...

def describe_ask(script: Script, name: str) -> str: ...
def describe_parley(one: Parley) -> str: ...
def explain_throw(one: Parley, name: str) -> str: ...
def summarise(script: Script, one: Parley) -> str: ...

def write(record: Record) -> bytes: ...
def read(raw: bytes) -> Record: ...
```

`NO_SUCH_ASK`, `TOO_OLD`, `NOT_A_CHOICE` and `RESTS_ON_STRUCK` are strings,
and `REASONS` is the four of them together.

## The errors

```python
class ParleyError(Exception): ...
class BadName(ParleyError, ValueError): ...
class BadAsk(ParleyError, ValueError): ...
class BadScript(ParleyError, ValueError): ...
class BadReply(ParleyError, ValueError): ...
class BadRecord(ParleyError, ValueError): ...
class BadTick(ParleyError, ValueError): ...
class UnknownAsk(ParleyError, KeyError): ...
class DamagedRecord(ParleyError, ValueError): ...
```

`click.parley` must be importable as `click.parley` without importing
anything outside the standard library and `click` itself.
