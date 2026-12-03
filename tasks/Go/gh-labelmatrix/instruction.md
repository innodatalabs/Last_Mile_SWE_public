## Role

You are a senior go engineer working in the `cli/cli` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in
the source. Your edited working tree at `/app` is what gets graded.

Do not add or modify any `_test.go` file: the graded tests are held out and are
applied over your working tree at grading time.

Held-out tests will grade observable behaviour against the specification below.

## Task

# Issue label matrix

Maintainers triage with labels. Over a repository's life the label set sprawls:
`bug` and `type: bug` both exist because two contributors had different habits,
`needs-triage` is stuck to half the backlog, and every few months someone proposes
folding `enhancement` into `feature`. `gh` fetches issues with their labels, and
`api.Labels` can already list a page of label names, but nothing in the `api`
package keeps a **running count** of issues by the label combinations a
maintainer cares about.

Add a **label matrix** to the `api` package. A matrix sorts issues under a scheme:
the labels it tracks, and a rename table that treats one label as another, so that
`type: bug` is counted as `bug`. Issues are sorted one at a time and each lands in
the cell for the tracked labels it comes to; a cell knows its hits, its distinct
issues and its comment volume. Schemes change as a project's conventions change,
so a matrix can be moved to a new scheme mid-stream and carries on under it, both
for the issues sorted next and for the cells it already has. `api.Labels` should
also be able to say which tracked labels it comes to under a scheme.

The required behaviour is set out in the requirements and the interface.

---

# Requirements

The feature is added to the existing `api` package of `github.com/cli/cli/v2`.
Issues are identified by their number (an `int`); labels are plain strings.

## A. The scheme

`LabelScheme` holds:

- `Rename` — a carried label maps to the label it is treated as. Labels not in the
  map are treated as themselves.
- `Track` — the labels, *as treated*, that cells are keyed by. Order and repeats
  carry no meaning.
- `Buckets` — the most cells a matrix may hold at once.

`Verify()` returns nil for a usable scheme and otherwise an error wrapping
`ErrBadScheme` (matched with `errors.Is`). A scheme is unusable when `Buckets` is
below one, when it tracks the empty label, when a rename has an empty side, when
a label is renamed to itself, or when a label is renamed to a label that is itself
renamed.

Queries on a scheme:

| method | result |
|---|---|
| `Canonical(label)` | the label a carried label is treated as |
| `Tracks(label)` | whether a label, already treated, is tracked — `Rename` is not applied |
| `Bucket(carried)` | three results: the tracked labels the carried labels come to, ascending without repeats; whether any carried label went untracked; and which of the tracked labels were reached by a rename — from a carried label other than themselves — ascending |
| `Renamed()` | the labels the scheme renames, ascending |
| `Destinations()` | the labels something is renamed to, ascending without repeats |
| `Same(other)` | tracked labels compared as sets, renames compared exactly, and bucket counts |
| `Copy()` | a scheme sharing nothing with the original |

Schemes are values. `Tracking(labels...)` returns a copy that also tracks the
given labels, its `Track` ascending without repeats; `Untracking(labels...)` a copy
that no longer does; `Renaming(from, to)` a copy that also renames `from` to `to`,
replacing any earlier rename of `from`; `Unrenaming(labels...)` a copy without
those renames. None of them alters the receiver.

`Labels.Under(scheme)` returns the tracked labels an `api.Labels` value comes to,
ascending without repeats, and whether any of its labels goes untracked.

## B. Cells

A cell is keyed by a set of tracked labels; a cell keyed by no label is legal and
holds the issues that came to no tracked label.

**The issues in a cell must be issues whose carried labels, treated under the
scheme in force, come to exactly that cell's labels. A cell never holds an issue
whose labels would come to anything else.**

A cell is **exact** when no issue sorted into it carried a label the scheme in
force leaves untracked; otherwise it is **inexact**.

Each label of a cell is **native** or **renamed**. Native means every issue in the
cell carried that very label. Renamed means some issue in the cell may have
carried, in its place, another label that the scheme in force treats as it.

## C. Memory

**A matrix keeps its cells, the counts in each, and which of each cell's labels
are renamed. It does not keep the labels an issue arrived with; those are read
once, as the issue is sorted, and not kept.**

The counts in a cell are: hits, distinct issues, comments, and whether it is
exact.

## D. Sorting

`NewLabelMatrix(scheme)` returns an empty matrix, or the error `Verify` returns.

`Sort(number, carried, comments)` treats the carried labels under the scheme in
force and records one hit in the cell they come to, opening that cell if needed.
A hit adds one to the cell's hits and `comments` to its comments (a negative count
adds nothing); the issue counts in the cell once however many times it is sorted
there. When the cell would have to be opened and the matrix already holds
`Buckets` cells, the issue is refused with an error wrapping `ErrMatrixFull`,
which changes nothing except the count of issues refused. An issue may be sorted
again with different labels and then sits in more than one cell.

`SortIssue(issue)` sorts an `Issue` by its `Number`, the names of its `Labels`, and
its `Comments.TotalCount`. An issue whose number is zero or below is refused with
`ErrNoIssue`.

Every issue offered — through `Sort` or `SortIssue`, sorted or refused — is counted
once as offered.

## E. Moving to another scheme

`Scheme()` returns a copy of the scheme in force.

`Rescheme(next)` puts the matrix under `next` from then on — for the issues sorted
next and for the cells it already holds — and returns the number of cells it then
holds. A scheme `Verify` rejects is returned as an error; the matrix is untouched
and the count returned is its current number of cells.

`Would(next)` returns how many cells the matrix would hold under `next`, without
putting it in force or changing anything; it rejects what `Verify` rejects.

## F. Reading the matrix

Cells come back as `MatrixCell` copies, ascending by **key** — the cell's labels
joined by commas — so the cell keyed by no label, whose key is empty, comes first.

| method | result |
|---|---|
| `Cells()` | every cell |
| `Cell(labels...)` | the cell keyed by exactly those labels, in any order |
| `Unlabelled()` | the cell keyed by no label |
| `Size()` | the number of cells |
| `Hottest()` / `Chattiest()` / `Densest()` | the cell with the most hits / comments / labels; ties go to the earlier key; false on an empty matrix |
| `Inexact()` / `RenamedCells()` / `Beyond(n)` / `Tagged(label)` / `Singletons()` | by key: the inexact cells / cells with a renamed label / cells whose comments exceed `n` / cells keyed by `label` / cells holding exactly one issue |
| `Leaders(n)` | at most `n` cells, most hits first, earlier key first among equals; a negative `n` gives none |
| `Labelled(label)` | whether some cell is keyed by `label` |
| `LabelSet()` | every label keying some cell, ascending |
| `Coverage()` | each such label mapped to the number of cells it keys |
| `IssueNumbers()` | every issue in some cell, ascending without repeats |
| `CellsOf(number)` | the keys of the cells an issue is in, ascending |
| `Erase(labels...)` | removes the cell keyed by exactly those labels; reports whether there was one |
| `Withdraw(number)` | takes an issue out of every cell it is in and returns how many; its hits and comments stay |
| `Wipe()` | removes every cell and returns how many there were |
| `Copy()` | a matrix sharing nothing with the original, lifetime counts included |
| `Same(other)` | same scheme, and the same cells with the same counts, renamed labels and issues |

On a `MatrixCell`: `Key()`; `Native(label)` (false for a label not keying the
cell); `Unlabelled()`; `Carries(label)`; `Meets(other)` (at least one label in
common); `PerHit()` (comments per hit rounded down, zero with no hits).

## G. The overview

`Overview()` returns a `MatrixOverview`. Its first three fields describe the
scheme: distinct tracked labels, renames, bucket limit. The next six describe **the
cells held now**: how many, how many exact, how many inexact, their hits, the
**distinct** issues in any of them, and their comments. The final three are
**lifetime** counts kept since the matrix was made: issues offered, issues refused
for want of room, and schemes put in force by `Rescheme`. Only sorting and
rescheming move the lifetime counts; `Erase`, `Withdraw` and `Wipe` do not.

`Saturated()` reports that no further cell could be opened; `Free()` how many
could; `Clean()` that every cell held is exact; `PerCell()` comments per cell held,
rounded down (zero with no cells); `RefusedShare()` issues refused as hundredths of
issues offered, rounded down (zero with none offered).

## H. Text

| value | format |
|---|---|
| scheme | `track=` + tracked labels ascending without repeats, comma-joined; ` rename=` + each rename as `from>to`, ascending by `from`, comma-joined; ` buckets=<n>`. Example: `track=bug,feature rename=enh>feature,type: bug>bug buckets=8`. Nothing follows `track=` or `rename=` when the list is empty. |
| cell | `<key> hits=<n> issues=<n> comments=<n> exact=<true\|false> renamed=<a,b>` — `(none)` replaces the empty key; renamed labels ascending; nothing after `renamed=` when there are none |
| overview | `matrix cells=<n> exact=<n> inexact=<n> hits=<n> issues=<n> comments=<n> offered=<n> refused=<n> reschemed=<n>` |
| matrix | its overview |

`Listing()` gives every cell on its own line, by key. `Digest()` gives the overview
on the first line followed by every cell. Lines are separated by a newline with
none after the last; `Listing()` of an empty matrix is the empty string, and
`Digest()` of one is the overview line alone.

---

# Interface

Everything below is added to the existing package `api` (`github.com/cli/cli/v2/api`).
No existing declaration changes its meaning. Unexported helpers are free; each
name below must exist with exactly this signature.

## Errors

```go
var ErrBadScheme error  // a scheme a matrix will not sort under
var ErrMatrixFull error // an issue that would open a cell on a full matrix
var ErrNoIssue error    // an issue with no number
```

All three are returned plain or wrapped and are matched with `errors.Is`.

## Addition to an existing type

```go
// Under gives the tracked labels the labels come to under a scheme, ascending
// and without repeats, and reports whether any of them goes untracked.
func (l Labels) Under(s LabelScheme) ([]string, bool)
```

## LabelScheme

```go
type LabelScheme struct {
	Track   []string          // labels, as treated, cells are keyed by
	Rename  map[string]string // carried label -> the label it is treated as
	Buckets int               // most cells held at once
}

func (s LabelScheme) Verify() error
func (s LabelScheme) Canonical(label string) string
func (s LabelScheme) Tracks(label string) bool
func (s LabelScheme) Bucket(carried []string) (key []string, untracked bool, renamed []string)
func (s LabelScheme) Renamed() []string
func (s LabelScheme) Destinations() []string
func (s LabelScheme) Tracking(labels ...string) LabelScheme
func (s LabelScheme) Untracking(labels ...string) LabelScheme
func (s LabelScheme) Renaming(from, to string) LabelScheme
func (s LabelScheme) Unrenaming(labels ...string) LabelScheme
func (s LabelScheme) Same(other LabelScheme) bool
func (s LabelScheme) Copy() LabelScheme
func (s LabelScheme) String() string
```

## MatrixCell

```go
type MatrixCell struct {
	Labels   []string // tracked labels keying the cell, ascending
	Hits     uint64   // hits recorded in the cell
	Issues   int      // distinct issues in the cell
	Comments uint64   // comments sorted with those hits
	Exact    bool     // nothing untracked behind any of them
	Renamed  []string // the cell's renamed labels, ascending
}

func (c MatrixCell) Key() string
func (c MatrixCell) Native(label string) bool
func (c MatrixCell) Unlabelled() bool
func (c MatrixCell) Carries(label string) bool
func (c MatrixCell) Meets(other MatrixCell) bool
func (c MatrixCell) PerHit() uint64
func (c MatrixCell) String() string
```

## LabelMatrix

```go
type LabelMatrix struct { /* unexported */ }

func NewLabelMatrix(s LabelScheme) (*LabelMatrix, error)

func (m *LabelMatrix) Scheme() LabelScheme
func (m *LabelMatrix) Sort(number int, carried []string, comments int) error
func (m *LabelMatrix) SortIssue(issue Issue) error
func (m *LabelMatrix) Rescheme(next LabelScheme) (int, error)
func (m *LabelMatrix) Would(next LabelScheme) (int, error)

func (m *LabelMatrix) Cells() []MatrixCell
func (m *LabelMatrix) Cell(labels ...string) (MatrixCell, bool)
func (m *LabelMatrix) Unlabelled() (MatrixCell, bool)
func (m *LabelMatrix) Size() int
func (m *LabelMatrix) Hottest() (MatrixCell, bool)
func (m *LabelMatrix) Chattiest() (MatrixCell, bool)
func (m *LabelMatrix) Densest() (MatrixCell, bool)
func (m *LabelMatrix) Inexact() []MatrixCell
func (m *LabelMatrix) RenamedCells() []MatrixCell
func (m *LabelMatrix) Beyond(comments uint64) []MatrixCell
func (m *LabelMatrix) Tagged(label string) []MatrixCell
func (m *LabelMatrix) Singletons() []MatrixCell
func (m *LabelMatrix) Leaders(n int) []MatrixCell
func (m *LabelMatrix) Labelled(label string) bool
func (m *LabelMatrix) LabelSet() []string
func (m *LabelMatrix) Coverage() map[string]int
func (m *LabelMatrix) IssueNumbers() []int
func (m *LabelMatrix) CellsOf(number int) []string

func (m *LabelMatrix) Erase(labels ...string) bool
func (m *LabelMatrix) Withdraw(number int) int
func (m *LabelMatrix) Wipe() int
func (m *LabelMatrix) Copy() *LabelMatrix
func (m *LabelMatrix) Same(other *LabelMatrix) bool

func (m *LabelMatrix) Overview() MatrixOverview
func (m *LabelMatrix) Listing() string
func (m *LabelMatrix) Digest() string
func (m *LabelMatrix) String() string
```

## MatrixOverview

```go
type MatrixOverview struct {
	Tracked int // distinct tracked labels
	Renames int // renames the scheme makes
	Limit   int // most cells held at once

	Cells    int    // cells held now
	Exact    int    // of those, exact
	Inexact  int    // of those, inexact
	Hits     uint64 // hits in the cells held now
	Issues   int    // distinct issues in any cell held now
	Comments uint64 // comments in the cells held now

	Offered   uint64 // issues offered, since the matrix was made
	Refused   uint64 // issues refused for want of room, since then
	Reschemed uint64 // schemes put in force by Rescheme, since then
}

func (o MatrixOverview) Saturated() bool
func (o MatrixOverview) Free() int
func (o MatrixOverview) Clean() bool
func (o MatrixOverview) PerCell() uint64
func (o MatrixOverview) RefusedShare() int
func (o MatrixOverview) String() string
```
