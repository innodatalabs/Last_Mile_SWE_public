## Role

You are a senior go engineer working in the `prometheus/alertmanager` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in the source. Your
edited working tree at `/app` is what gets graded.

Do not add or modify any `_test.go` file: the graded tests are held out and are applied over your
working tree at grading time.

Held-out tests will grade observable behaviour against the specification below.

## Task

# Who is keeping everyone quiet

Alertmanager mutes a group when a mute time interval says so, and the group
marker is already told which intervals did it: every call of `SetMuted` carries
the names. The names go in, the group is suppressed, and nobody ever adds them
up.

That is the question operators actually arrive with after a quiet weekend. Not
"is this group muted", which the marker answers. "Which of our intervals is
doing the suppressing, and how much of it." A configuration collects intervals
over years — `weekends`, `holidays`, `release-freeze`, `emea-night`, one per
team that ever asked — and by year three nobody can say which still earn their
place, which overlap so constantly they are indistinguishable, and which have
quietly been silencing a third of the estate.

Hence a tally, kept by the marker, of the muting it is told about. Two things
make that less obvious than it sounds.

Muting is rarely the work of one interval. A group stopped at once by
`weekends` and by `release-freeze` has not been muted twice over, and the
silence belongs to neither of them by itself — it belongs to the pair. So a
line of the tally is a *reason*: the responsible names taken together. An
individual name has no line of its own; its weight is read back out of every
reason it appears in.

Nor does an operator want all forty names. Interest concentrates on a handful
under suspicion, and a report with a line per combination of forty intervals is
no easier to read than the configuration was. So a tally is drawn around a
chosen few names, and every other interval goes unnamed in it.

Choosing those few is exactly the kind of decision made badly on Monday and
better on Thursday, on an Alertmanager that has been counting since the
previous Monday. Changing the choice changes nothing about the muting itself:
the same groups are still being stopped by the same intervals. The operator has
simply asked for the same history drawn around different names, and the tally
has to go on describing that history truthfully under them.

Names and counts are all there is here. Nothing reads a clock, nothing performs
input or output, and no state travels between one tally and the next. Offer the
same tellings in any order and the answers come out the same.

## Requirements

# Requirements

## 1. What is being built

A tally, living in the marker package, of the muting of groups. It learns only
from what it is handed; it reads no clock, opens no file and talks to nothing.
Hand it the same tellings in any order and it answers identically.

Markers that already exist behave exactly as they do today.

## 2. Tellings

One telling says: this group was seen muted by these time interval names. The
group is identified by a route together with a group key, and two tellings
concern the same group only when both parts agree.

A telling that arrives carrying no names says the group was seen muted by
nothing whatever. Such a telling is tallied as clear and belongs to no line of
the report.

## 3. Lines of the report

A tally is drawn around a chosen list of interval names. Call those the
**accounted** names; any interval outside the list is anonymous as far as this
tally is concerned.

Reduce a telling to the accounted names among those that muted it, ordered and
without repetition. That is its **reason**, and the reason is the line of the
report the telling belongs to. Tellings muted entirely by anonymous intervals
reduce to a reason of no names at all, which is a perfectly good line and is
reported like any other.

Each line records two quantities: the number of tellings that reduced to it,
and the number of distinct groups that have appeared on it.

What a line records must have come from tellings that reduce to that line.
Never from a telling that reduces elsewhere.

A line is **entire** when, for every telling on it, no anonymous interval was
among the names that muted that telling. Any other line is **partial**.

Note what survives a telling and what does not. The lines survive, and the
quantities on them. The names the telling arrived carrying are read once,
reduced, and then gone — the tally never stores them.

## 4. A ceiling on lines

A tally also carries a ceiling: the greatest number of lines it will hold at
one time.

Reduce a telling, and if its line is already open the telling is added to it.
If the line is not open, it is opened, provided the ceiling allows. Where the
ceiling does not allow, no line is opened and the telling is tallied instead as
having found no space — a figure the tally has carried since it was created.

Note that the ceiling governs the opening of lines. Lines already open are
never closed merely to come back under a lowered ceiling.

## 5. The chosen names, and changing them

An interval name is unusable as an accounted name when it is empty, when it
contains the character that separates names within a line, or when the list
mentions it twice. A ceiling below zero is unusable; a ceiling of zero means
the default, which is five hundred and twelve. Checking a configuration reports
whichever of these is wrong, looking at the names before the ceiling.

Tidying a configuration yields a fresh one with its names ordered and its
ceiling supplied, leaving the original untouched. Two configurations match when,
tidied, they name the same intervals and carry the same ceiling.

An operator may swap the configuration of a running tally. One that cannot be
used is rejected outright and the tally is exactly as it was. Otherwise the new
one takes effect immediately — it is both the configuration that future
tellings are reduced by and the configuration the tally's present lines are
expressed in.

A swap is not itself an event worth tallying. No telling is counted a second
time because of one, and the figures the tally has carried since it was created
sit precisely where they sat.

## 6. Reading the report

Without altering anything, a tally will say:

- what one named line records, and whether such a line is open. The names asked
  about are a set — give them in any order, repeat them if you like;
- every open line, shortest first, and among equals in length, by name;
- the lines a given accounted name appears on; the lines carrying exactly one
  name; the lines carrying several names together; the line carrying none; and
  the lines that are partial;
- how many tellings a given accounted name appears in, alone or in company;
  which accounted names appear anywhere at all; and which of them appears in the
  most tellings, breaking a draw by name, with nothing reported when no
  accounted name appears anywhere;
- every group it has seen muted, ordered by route and then by group key.

A group may be struck from the record of groups seen, which reports how many
lines it had appeared on. Tellings it contributed are undisturbed.

Every open line may be abandoned at once. The figures carried since creation
survive that.

## 7. Summing up

A summary of a tally gives: the count of accounted names and the ceiling; how
many lines are open, and how those split between entire and partial; the
tellings those lines account for; the groups seen muted; and — carried since
creation — the tellings that found the group muted by nothing, the tellings
that found no space, and the tellings offered altogether.

A summary will additionally say whether a line not already open could be
opened, how many more could be, how many tellings found the group muted, and
whether every open line is entire.

Summaries add. Where two agree on a count of accounted names, or on a ceiling,
the sum carries it; where they disagree, the sum carries zero for it.

## 8. Detaching the report

A tally will hand over everything it currently holds as a detached report: the
configuration, the summary, the open lines in their order, and the groups seen
in theirs. A detached report answers for itself what a named line recorded, how
many lines there are, their keys, which were entire and which partial, and
which accounted names appear on them. Later activity in the tally does not
reach it.

## 9. Attaching it to a group marker

A group marker may be created with a tally attached. It is in every respect the
group marker the package already offers, except that marking a group muted is
also a telling handed to its tally — marking a group muted by no intervals
included. Creation fails, producing no marker, on a configuration that cannot
be used.

Discarding a group's marker leaves the tally's record of that group alone.

The plain group marker is unchanged and carries no tally; asking it for one
yields nothing, and anything that may be asked of a tally may safely be asked
of nothing.

## Interface

# Interface

All of the following belongs to the existing package
`github.com/prometheus/alertmanager/marker`.

## Configuration

```go
const DefaultTallyLimit = 512

var (
	ErrTallyName  error
	ErrTallyLimit error
)

type TallyConfig struct {
	Accounted []string // interval names this tally reports by name
	Limit     int      // ceiling on open lines
}

func (c TallyConfig) Validate() error
func (c TallyConfig) Normalise() TallyConfig
func (c TallyConfig) Accounts(name string) bool
func (c TallyConfig) Same(other TallyConfig) bool
func (c TallyConfig) String() string
```

`Validate` wraps `ErrTallyName` when a name is empty, contains a comma, or is
repeated, and returns `ErrTallyLimit` when the ceiling is negative; names are
inspected first. Zero is an acceptable ceiling and denotes
`DefaultTallyLimit`. Recognise both errors with `errors.Is` — their text is not
part of the contract.

`Normalise` hands back a copy, sorted and with the ceiling supplied, touching
nothing in the receiver, and leaves an absent `Accounted` as nil. `Same`
compares after normalising both sides.

## Reducing a telling

```go
func TallyReason(mutedBy []string, cfg TallyConfig) ([]string, bool)
```

Yields the accounted members of `mutedBy`, sorted and de-duplicated, plus a
flag that is true exactly when nothing in `mutedBy` was anonymous. Anonymous
names are absent from the slice and falsify the flag.

## A line

```go
type TallyEntry struct {
	Names        []string // the accounted names of the line, ordered
	Observations uint64   // tellings that reduced to this line
	Groups       int      // distinct groups that have appeared on it
	Entire       bool     // no anonymous interval lies behind any of them
}

func (e TallyEntry) Partial() bool
func (e TallyEntry) Sole() bool
func (e TallyEntry) Shared() bool
func (e TallyEntry) Nameless() bool
func (e TallyEntry) Key() string
func (e TallyEntry) Responsible(name string) bool
func (e TallyEntry) String() string

type TallyGroup struct {
	RouteID  string
	GroupKey string
}

func (g TallyGroup) String() string

func SortTallyEntries(entries []TallyEntry)
func SortTallyGroups(groups []TallyGroup)
func TallyEntryKeys(entries []TallyEntry) []string
func CountObservations(entries []TallyEntry) uint64
```

`Partial` negates `Entire`. `Sole` means one name, `Shared` two or more,
`Nameless` none. `Key` is the names run together with commas, hence `""` for a
nameless line. `SortTallyEntries` puts shorter lines first and settles ties by
key; `SortTallyGroups` goes by route, then group key.

## Summary

```go
type MuteTotals struct {
	Accounted    int    // accounted names
	Limit        int    // ceiling on open lines
	Reasons      int    // lines open
	Entire       int    // of those, lines with nothing anonymous behind them
	Partial      int    // of those, the rest
	Observations uint64 // tellings the open lines account for
	Groups       int    // groups seen muted
	Clear        uint64 // tellings muted by nothing, since creation
	Unplaced     uint64 // tellings that found no space, since creation
	Seen         uint64 // tellings offered, since creation
}

func (t MuteTotals) Full() bool
func (t MuteTotals) Room() int
func (t MuteTotals) Muted() uint64
func (t MuteTotals) Settled() bool
func (t MuteTotals) Plus(other MuteTotals) MuteTotals
func (t MuteTotals) String() string
```

`Full` says a line not already open could not be opened. `Room` never goes
negative. `Muted` is `Seen - Clear`. `Settled` says nothing open is partial.
`Plus` adds the counts; an `Accounted` or `Limit` the two sides agree on
carries through, one they disagree on comes out zero.

## Detached report

```go
type TallyView struct {
	Config  TallyConfig
	Totals  MuteTotals
	Reasons []TallyEntry
	Groups  []TallyGroup
}

func (v TallyView) Reason(names ...string) (TallyEntry, bool)
func (v TallyView) Len() int
func (v TallyView) Keys() []string
func (v TallyView) Entire() []TallyEntry
func (v TallyView) Partial() []TallyEntry
func (v TallyView) Names() []string
func (v TallyView) String() string
```

`Entire` and `Partial` preserve the report's own order. `Names` comes out
ordered and de-duplicated.

## The tally

```go
type MuteTally struct { /* unexported */ }

type MuteObservation struct {
	RouteID  string
	GroupKey string
	MutedBy  []string
}

func NewMuteTally(cfg TallyConfig) (*MuteTally, error)

func (t *MuteTally) Config() TallyConfig
func (t *MuteTally) Len() int
func (t *MuteTally) Observe(routeID, groupKey string, mutedBy []string) ([]string, bool)
func (t *MuteTally) ObserveAll(observations []MuteObservation) int
func (t *MuteTally) Reconfigure(cfg TallyConfig) error
func (t *MuteTally) Reason(names ...string) (TallyEntry, bool)
func (t *MuteTally) Holds(names ...string) bool
func (t *MuteTally) Reasons() []TallyEntry
func (t *MuteTally) Responsible(name string) []TallyEntry
func (t *MuteTally) Sole() []TallyEntry
func (t *MuteTally) Shared() []TallyEntry
func (t *MuteTally) Nameless() (TallyEntry, bool)
func (t *MuteTally) Partial() []TallyEntry
func (t *MuteTally) Weight(name string) uint64
func (t *MuteTally) Names() []string
func (t *MuteTally) Heaviest() (string, uint64, bool)
func (t *MuteTally) GroupsSeen() []TallyGroup
func (t *MuteTally) Forget(routeID, groupKey string) int
func (t *MuteTally) Totals() MuteTotals
func (t *MuteTally) View() TallyView
func (t *MuteTally) Reset()
func (t *MuteTally) String() string
```

Construction rejects an unusable configuration and builds nothing. `Observe`
hands back the line the telling reduced to and whether it landed on one;
tellings muted by nothing, and tellings that found no space, come back with no
names and false. `ObserveAll` counts how many landed on a line. `Reconfigure`
propagates the configuration's own error and, having done so, has altered
nothing.

`Reason` and `Holds` treat their arguments as a set. `Nameless` is `Reason()`
with nothing passed. `Heaviest` reports false when no accounted name appears
anywhere. `Forget` reports the number of lines the group had appeared on.
`Reset` abandons every open line while `Clear`, `Unplaced` and `Seen` carry on
undisturbed.

Every method is safe on a nil `*MuteTally` and reports nothing there. Where a
method has nothing to return, `nil` and a zero-length slice are equally
acceptable.

## Attaching it to a group marker

```go
type TallyingGroupMarker interface {
	GroupMarker

	// Tally returns the mute tally that SetMuted feeds.
	Tally() *MuteTally
}

func NewTallyingGroupMarker(cfg TallyConfig) (TallyingGroupMarker, error)
```

Construction rejects an unusable configuration and builds no marker. On the
marker it does build, every `SetMuted` reaches the tally as a telling, calls
naming no intervals included. `DeleteByGroupKey` does not reach the tally.

`NewGroupMarker`, `NewAlertMarker`, the `GroupMarker` and `AlertMarker`
interfaces and all their present methods keep the signatures and behaviour they
have. A marker from `NewGroupMarker` has no tally.

## Rendering

No `String` method has a fixed rendering and no test should depend on the text
of one. The exception is `TallyEntry.Key`, which is the names run together with
commas and is empty for a nameless line.
