## Role

You are a senior go engineer working in the `usememos/memos` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in
the source. Your edited working tree at `/app` is what gets graded.

Do not add or modify any `_test.go` file: the graded tests are held out and are
applied over your working tree at grading time.

Held-out tests will grade observable behaviour against the specification below.

## Task

# Memo hashtag board

Memos is a note-taking app where people tag their notes inline with hashtags —
`#todo`, `#work`, `#reading`. Because the tags are typed by hand they drift:
`#todo` and `#to-do`, `#golang` and `#go`, a tag invented for one week and never
used again. The `markdown` package can already pull the hashtags out of a memo's
content, but nothing keeps a **running count** of memos by the combinations of
hashtags a person actually cares about, reading their tags the way they mean them.

Add a **hashtag board** to the `markdown` package. A board counts memos under a
rule: the hashtags it pins lines to, and a set of equations that count one hashtag
as another, so `#golang` can be counted as `#go`. Memos are noted one at a time —
either with their hashtags already extracted, or straight from their content using
this package's own tag extension — and each lands on the line for the pinned
hashtags it comes to. People rethink their tagging, so a board can be put under a
new rule while it runs and carries on under it, for the memos noted next and for
the lines it already has.

`ExtractedData`, which already carries the tags found in a memo, should be able to
say which pinned hashtags they come to under a rule.

The requirements and interface give the exact behaviour.

---

# Requirements

The feature is added to the existing package `markdown` of
`github.com/usememos/memos`. Memos are identified by their name (a `string`, such as
`memos/12`); hashtags are plain strings without the leading `#`, exactly as this
package's tag extension reports them.

## Rules

A `HashtagRule` carries three things. `Equate` counts a carried hashtag as another;
a hashtag it does not mention is counted as written. `Pin` lists the hashtags — **as
counted**, after `Equate` — that lines are keyed by; neither order nor repeats carry
meaning. `Limit` is the most lines a board may hold at once.

`Ensure()` returns nil when the rule can be counted under. Otherwise it returns an
error wrapping `ErrBadHashtagRule`, matched with `errors.Is`: when `Limit` is below
one, when the empty hashtag is pinned, when an equation has an empty side, when a
hashtag is equated with itself, or when a hashtag is equated with one that is itself
equated with another.

`Normal(tag)` is the hashtag a carried hashtag is counted as. `Pins(tag)` reports
whether a hashtag, already counted, is pinned; it does not apply `Equate`.
`Reaches(carried)` reports whether at least one carried hashtag is counted as a
pinned one. `Breadth()` is the number of distinct pinned hashtags.

`Group(carried)` reads a memo's carried hashtags and gives three answers: the pinned
hashtags they are counted as, ascending and without repeats; whether any carried
hashtag went unpinned; and which of the pinned hashtags were reached through an
equation — counted from a carried hashtag other than themselves — ascending.

`Equated()` lists the hashtags the rule equates with another, ascending; `Bases()`
the hashtags others are equated with, ascending without repeats.

Rules are values; nothing below alters its receiver. `Pinning(tags...)` gives a copy
that also pins those hashtags, its `Pin` ascending without repeats, and
`Unpinning(tags...)` a copy that no longer pins them. `Equating(from, to)` gives a
copy that also counts `from` as `to`, replacing any earlier equation of `from`, and
`Unequating(tags...)` a copy without those equations. `Tidy()` gives a copy whose
`Pin` is ascending without repeats. `Copy()` gives a copy sharing nothing with the
original. `SameAs(other)` compares pinned hashtags as sets, equations exactly, and
limits.

`ExtractedData.BoardKey(rule)` gives the pinned hashtags the data's `Tags` come to
under a rule, ascending without repeats, and whether any of them goes unpinned.

## Lines

A line is keyed by a set of pinned hashtags. A line keyed by no hashtag is allowed:
it holds the memos counted as none of them.

**A line may only hold memos whose carried hashtags, counted under the rule in
force, come to exactly that line's hashtags — not a memo whose hashtags would come to
anything else.**

A line is **exact** when no memo noted onto it carried a hashtag the rule in force
leaves unpinned, and **inexact** otherwise.

Each hashtag of a line is **plain** or **equated**. Plain means every memo on the
line carried that very hashtag. Equated means some memo on the line may have carried
in its place a different hashtag that the rule in force counts as it.

## What a board remembers

**A board remembers its lines, the counts on each line, and which of each line's
hashtags are equated. The hashtags a memo arrived with are not remembered: they are
read once, as the memo is noted, and then not kept.**

The counts on a line are its mentions, its distinct memos, its bytes, and whether it
is exact.

## Noting memos

`NewHashtagBoard(rule)` gives an empty board, or the error `Ensure` gives.

`Note(name, carried, bytes)` counts the carried hashtags under the rule in force and
records one mention on the line they come to, opening it if needed. A mention adds
`bytes` to the line's bytes (a negative count adds nothing), and the memo is on the
line once however many times it is noted there. When the line would have to be
opened while the board already holds `Limit` lines, the memo is turned away with an
error wrapping `ErrBoardFull`, and only the count of memos turned away changes. A
memo may be noted again with other hashtags and then sits on more than one line.

`NoteMemo(name, content)` notes a memo by its name, with the hashtags this package's
tag extension finds in `content` (as `NewService(WithTagExtension()).ExtractTags`
reports them) and the length of `content` as its bytes. A memo with an empty name is
turned away with `ErrNoMemo`; content the parser cannot read is turned away with the
parser's error.

Each memo offered — through `Note` or `NoteMemo`, noted or turned away — counts once
as offered.

## A new rule

`Rule()` gives a copy of the rule in force.

`Reframe(next)` puts the board under `next` from then on — for the memos noted next
and for the lines it already holds — and gives how many lines it holds afterwards. A
rule `Ensure` rejects comes back as an error; the board is untouched and the count
given is its current number of lines.

`Would(next)` gives how many lines the board would hold under `next`, without
putting it in force or changing anything; it rejects what `Ensure` rejects.

## Looking at the board

Lines come back as `BoardLine` copies, ascending by **key** — the line's hashtags
joined by commas — so the line keyed by no hashtag, whose key is empty, comes first.

- `Lines()`, `Line(tags...)` (keyed by exactly those hashtags, in any order),
  `Untagged()` (keyed by none), `Size()`.
- `Loudest()`, `Weightiest()`, `Fullest()`: the line with the most mentions, the
  most bytes, the most hashtags; ties go to the earlier key; false on an empty board.
- Selections, by key: `Inexact()`; `EquatedLines()` (at least one equated hashtag);
  `Beyond(bytes)` (bytes exceed the count); `Tagged(tag)` (keyed by the hashtag);
  `Lone()` (exactly one memo); `Sparse(mentions)` (fewer mentions than the count);
  `Joint(a, b)` (keyed by both hashtags).
- `Leading(n)`: at most `n` lines, most mentions first, earlier key first among
  equals; a negative `n` gives none.
- `Pinned(tag)`: whether some line is keyed by the hashtag. `TagSet()`: every
  hashtag keying a line, ascending. `Coverage()`: each such hashtag mapped to the
  number of lines it keys. `Portion(tag)`: the mentions on lines keyed by the hashtag
  as hundredths of all mentions on the lines held, rounded down; zero on an empty
  board.
- `MemoNames()`: every memo on some line, ascending without repeats.
  `LinesOf(name)`: the keys of the lines a memo is on, ascending.
- `Erase(tags...)` takes away the line keyed by exactly those hashtags and reports
  whether there was one. `Withdraw(name)` takes a memo off every line it is on and
  gives how many lines that was; its mentions and bytes stay. `Wipe()` takes away
  every line and gives how many there were.
- `Copy()` gives a board sharing nothing with the original, lifetime counts
  included. `Same(other)` reports the same rule and the same lines, with the same
  counts, equated hashtags and memos.

On a `BoardLine`: `Key()`; `Plain(tag)` (false for a hashtag not keying the line);
`Untagged()`; `Includes(tag)`; `Meets(other)` (at least one hashtag in common);
`PerMention()` (bytes per mention, rounded down; zero with no mentions).

## The summary

`Summary()` gives a `BoardSummary`. Its first three fields describe the rule:
distinct pinned hashtags, equations, limit. The next six describe **the lines held
now**: how many, how many exact, how many inexact, their mentions, the **distinct**
memos on any of them, and their bytes. The last three are **lifetime** counts kept
since the board was made: memos offered, memos turned away for want of room, and
rules put in force by `Reframe`. Only noting and reframing move the lifetime counts;
`Erase`, `Withdraw` and `Wipe` do not.

`Maxed()` reports that no further line could be opened; `Room()` how many could;
`Settled()` that every line held is exact; `PerLine()` bytes per line held, rounded
down (zero with no lines); `TurnedShare()` memos turned away as hundredths of memos
offered, rounded down (zero with none offered).

## Renderings

- **Rule**: `pin=` + pinned hashtags ascending without repeats, comma-joined;
  ` equate=` + each equation as `from>to`, ascending by `from`, comma-joined;
  ` limit=<n>`. Example: `pin=go,rust equate=golang>go,rs>rust limit=8`. Nothing
  follows `pin=` or `equate=` when the list is empty.
- **Line**: `<key> mentions=<n> memos=<n> bytes=<n> exact=<true|false> equated=<a,b>`,
  with `#` for the empty key, equated hashtags ascending, and nothing after
  `equated=` when none are equated.
- **Summary**: `board lines=<n> exact=<n> inexact=<n> mentions=<n> memos=<n> bytes=<n> offered=<n> turned=<n> reframed=<n>`.
- **Board**: its summary.

`Explain()` gives every line on its own line, by key; `Recap()` gives the summary
first and then every line. Lines are joined by a newline with none after the last;
`Explain()` of an empty board is the empty string and `Recap()` of one is the summary
alone.

---

# Interface

Everything below is added to the existing package `markdown`. No existing
declaration changes its meaning. Unexported helpers are free; each name below must
exist with exactly this signature.

## Errors

```go
var ErrBadHashtagRule error // a rule a board will not count under
var ErrBoardFull error      // a memo that would open a line on a full board
var ErrNoMemo error         // a memo with no name
```

All three are returned plain or wrapped and are matched with `errors.Is`.

## Addition to an existing type

```go
// BoardKey gives the pinned hashtags the extracted tags come to under a rule,
// ascending and without repeats, and reports whether any of them goes unpinned.
func (d ExtractedData) BoardKey(rule HashtagRule) ([]string, bool)
```

## HashtagRule

```go
type HashtagRule struct {
	Pin    []string          // hashtags, as counted, lines are keyed by
	Equate map[string]string // carried hashtag -> the hashtag it is counted as
	Limit  int               // most lines held at once
}

func (r HashtagRule) Ensure() error
func (r HashtagRule) Normal(tag string) string
func (r HashtagRule) Pins(tag string) bool
func (r HashtagRule) Group(carried []string) (key []string, open bool, equated []string)
func (r HashtagRule) Reaches(carried []string) bool
func (r HashtagRule) Breadth() int
func (r HashtagRule) Equated() []string
func (r HashtagRule) Bases() []string
func (r HashtagRule) Pinning(tags ...string) HashtagRule
func (r HashtagRule) Unpinning(tags ...string) HashtagRule
func (r HashtagRule) Equating(from, to string) HashtagRule
func (r HashtagRule) Unequating(tags ...string) HashtagRule
func (r HashtagRule) Tidy() HashtagRule
func (r HashtagRule) Copy() HashtagRule
func (r HashtagRule) SameAs(other HashtagRule) bool
func (r HashtagRule) String() string
```

## BoardLine

```go
type BoardLine struct {
	Tags     []string // pinned hashtags keying the line, ascending
	Mentions uint64   // mentions recorded on the line
	Memos    int      // distinct memos on the line
	Bytes    uint64   // bytes noted with those mentions
	Exact    bool     // nothing unpinned behind any of them
	Equated  []string // the line's equated hashtags, ascending
}

func (b BoardLine) Key() string
func (b BoardLine) Plain(tag string) bool
func (b BoardLine) Untagged() bool
func (b BoardLine) Includes(tag string) bool
func (b BoardLine) Meets(other BoardLine) bool
func (b BoardLine) PerMention() uint64
func (b BoardLine) String() string
```

## HashtagBoard

```go
type HashtagBoard struct { /* unexported */ }

func NewHashtagBoard(rule HashtagRule) (*HashtagBoard, error)

func (h *HashtagBoard) Rule() HashtagRule
func (h *HashtagBoard) Note(name string, carried []string, bytes int) error
func (h *HashtagBoard) NoteMemo(name string, content []byte) error
func (h *HashtagBoard) Reframe(next HashtagRule) (int, error)
func (h *HashtagBoard) Would(next HashtagRule) (int, error)

func (h *HashtagBoard) Lines() []BoardLine
func (h *HashtagBoard) Line(tags ...string) (BoardLine, bool)
func (h *HashtagBoard) Untagged() (BoardLine, bool)
func (h *HashtagBoard) Size() int
func (h *HashtagBoard) Loudest() (BoardLine, bool)
func (h *HashtagBoard) Weightiest() (BoardLine, bool)
func (h *HashtagBoard) Fullest() (BoardLine, bool)
func (h *HashtagBoard) Inexact() []BoardLine
func (h *HashtagBoard) EquatedLines() []BoardLine
func (h *HashtagBoard) Beyond(bytes uint64) []BoardLine
func (h *HashtagBoard) Tagged(tag string) []BoardLine
func (h *HashtagBoard) Lone() []BoardLine
func (h *HashtagBoard) Sparse(mentions uint64) []BoardLine
func (h *HashtagBoard) Joint(a, b string) []BoardLine
func (h *HashtagBoard) Leading(n int) []BoardLine
func (h *HashtagBoard) Pinned(tag string) bool
func (h *HashtagBoard) TagSet() []string
func (h *HashtagBoard) Coverage() map[string]int
func (h *HashtagBoard) Portion(tag string) int
func (h *HashtagBoard) MemoNames() []string
func (h *HashtagBoard) LinesOf(name string) []string

func (h *HashtagBoard) Erase(tags ...string) bool
func (h *HashtagBoard) Withdraw(name string) int
func (h *HashtagBoard) Wipe() int
func (h *HashtagBoard) Copy() *HashtagBoard
func (h *HashtagBoard) Same(other *HashtagBoard) bool

func (h *HashtagBoard) Summary() BoardSummary
func (h *HashtagBoard) Explain() string
func (h *HashtagBoard) Recap() string
func (h *HashtagBoard) String() string
```

## BoardSummary

```go
type BoardSummary struct {
	Pinned  int // distinct pinned hashtags
	Equates int // equations the rule makes
	Limit   int // most lines held at once

	Lines    int    // lines held now
	Exact    int    // of those, exact
	Inexact  int    // of those, inexact
	Mentions uint64 // mentions on the lines held now
	Memos    int    // distinct memos on any line held now
	Bytes    uint64 // bytes on the lines held now

	Offered  uint64 // memos offered, since the board was made
	Turned   uint64 // memos turned away for want of room, since then
	Reframed uint64 // rules put in force by Reframe, since then
}

func (s BoardSummary) Maxed() bool
func (s BoardSummary) Room() int
func (s BoardSummary) Settled() bool
func (s BoardSummary) PerLine() uint64
func (s BoardSummary) TurnedShare() int
func (s BoardSummary) String() string
```
