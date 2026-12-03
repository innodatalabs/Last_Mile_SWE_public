## Role

You are a senior rust engineer working in the `ironcalc/IronCalc` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Reserving ranges for collaborative editing

IronCalc is a spreadsheet engine that more and more people use as the core of collaborative
spreadsheets: several editors connected to one workbook at once. The engine itself has no notion of
two people wanting the same cells. Today the applications built on it either let edits collide and
hope the last write wins, or lock whole sheets, which makes collaboration on a large model miserable.

What those applications want from the engine is a register of **range reservations**:

- An editor asks for a rectangle of cells on a sheet, written the way the engine already writes
  references (`Budget!B2:D9`). Two editors may never hold overlapping rectangles on the same sheet;
  a request that collides with something already held waits its turn.
- Every editor has an allowance of cells it may take between renewals, so that one editor cannot
  reserve the whole workbook and walk away; the application renews an editor's allowance when it
  sees the editor is still active.
- A reservation is a lease. It runs for a number of edits to the workbook that the operator sets per
  editor, and once the workbook has moved on that far the reservation lapses and its cells are free
  again.
- The register can say, for any cell, who holds it, so the application can refuse an edit that
  would trample someone else's reservation.
- The register is written down and picked back up when the collaboration server restarts, against
  the workbook and editor list as they are then — a sheet may have been deleted, an editor removed,
  a lease shortened.

The register decides; it does not edit. It reads no clock: the caller tells it how many edits the
workbook has seen. It learns the sheet names from an IronCalc `Model` and parses references with the
engine's own A1 reference rules.

## Requirements (observable behavior)

# Requirements

The register is the public module `ironcalc_base::claims`. Editors are named by `String`, claims are
numbered by `u64`, cell counts, edit counts and leases are `u64`, places are `u32`. A call that is
refused changes nothing.

## Feature 1 — The board

### R1 — Opening a register

A register is opened against a board. A board is drawn from an IronCalc `Model`: it has that
model's worksheet names, in the model's order, and the editors put on it. A register keeps the board
it was opened against, and the board can be read back from it.

Opening is refused when the board has no sheets, and otherwise editor by editor in the order they
were put on: when an editor's name is empty, when an editor is on the board twice, when an editor is
given no allowance, or when an editor is given no places.

### R2 — Editors

An editor has an allowance: how many cells its claims may take between one renewal and the next. It
has a lease, counted in edits: how many edits after the one it was granted at a claim of that editor
still runs. A lease of nothing is allowed. And it has places: how many of its claims may be waiting
at once.

## Feature 2 — Claims

### R3 — Ranges

A claim names a range as `<sheet>!<cell>` or `<sheet>!<cell>:<cell>`. The sheet is everything before
the last `!`. Each cell is an A1 reference as the engine's `parse_reference_a1` reads it (upper-case
column letters, optional `$` signs, which mean nothing here). A range covers every cell from the
smaller to the larger row and from the smaller to the larger column of its two corners, whichever
way round they were written. Its area is the number of cells it covers. A range is written back in
one canonical way: the top-left cell, then `:` and the bottom-right cell, without `$` signs — or just
the one cell when it covers one cell.

### R4 — Requesting a claim

An editor requests a claim on a range. Requesting is refused, for the first of these that holds:

1. the editor is not on the board;
2. the range is not written as R3 says;
3. the sheet is not on the board;
4. the range's area is more than the editor's allowance;
5. the editor already has as many waiting claims as its places.

A claim that is accepted is waiting, has never been granted, and stays in the register once it is
there, whatever becomes of it. Claims are numbered from 1 upwards in the order they were requested.

## Feature 3 — Granting

### R5 — Granting

The register is asked to grant what it can. It considers the waiting claims in the order they were
requested, and grants a claim when all of these hold:

1. it is waiting;
2. its range overlaps no claim held on the same sheet;
3. its editor has at least its area left of its allowance.

A claim that cannot be granted is passed over rather than held in front of the ones behind it. A
granted claim is held, from the register's mark, and its area comes out of its editor's allowance. A
claim granted earlier in the same round counts as held for the claims after it. Granting reports the
claims it granted, in request order.

### R6 — Renewing

Renewing an editor gives it its whole allowance back. Nothing else does — not releasing a claim, nor
a claim lapsing. Renewing is refused when the editor is not on the board.

## Feature 4 — Leases

### R7 — How long a claim is held

A claim granted at mark `m` by an editor whose lease is `n` runs through edit `m + n`.

A claim holds its range only while its lease runs. A claim still held once the register has been told
of an edit later than the last one its lease runs through has lapsed, which closes it.

### R8 — The mark

The register's mark is the number of edits it has been told the workbook has seen; before it has been
told anything it is 0. Telling it a count lower than the mark is refused. Telling it reports the
claims that lapsed, in request order.

## Feature 5 — Releasing, withdrawing and looking

### R9 — Releasing and withdrawing

A held claim can be released by its editor, which closes it; a waiting claim can be withdrawn, which
closes it. Releasing is refused when there is no such claim and when it is not held; withdrawing when
there is no such claim and when it is not waiting.

### R10 — Looking

A claim is open while it is waiting or held; released, lapsed, withdrawn and orphaned are closed.

For any claim the register gives its number, its editor, its sheet, its range written canonically,
its area, its state and the mark it was granted at if it ever was. It gives the last edit a held or
once-held claim's lease runs through. It lists the waiting claims and the held claims, in request
order. For a cell on a sheet it says which held claim covers it, if any, and whether a given editor
may edit it — which it may when no held claim covers the cell or the editor's own claim does. It says
what the mark is and how much allowance an editor on the board has left.

For any editor it gives a tally: how many claims it requested, and of those how many are waiting,
held, released, lapsed, withdrawn and orphaned. Every claim falls under exactly one of those six, so
they add up to the first. The tally also says how many are open. The tallies can be given editor by
editor, in the order the board names them.

## Feature 6 — Writing down and picking up

### R11 — Writing the register down and picking it back up

A register can be written down. A record is picked back up against a board, which need not be the
board it was written under.

The mark is carried across, and so is every claim with its number, editor, sheet, range, state and the
mark it was granted at; so is the order the claims were requested in and the number the next claim
will take; and so is how much of its allowance each editor has used.

An open claim whose editor or sheet the board no longer has is orphaned, which closes it.

Writing the same register down twice gives the same record.

### R12 — A record that is not one

A record that did not come from writing a register down cannot be read. Neither can one that has been
altered since it was written, whether something was taken off the end of it, added to the end of it,
or changed inside it. Nor can any record be read against a board that is not sound.

## Interface

# Interface

Everything below is public from `ironcalc_base::claims` (declared in `base/src/lib.rs` as
`pub mod claims;`). The names `Board`, `Register`, `Claim`, `ClaimState`, `Tally`, `EditorTally`
and `ClaimError` are reachable directly from that path.

Editors and sheets are named by `String` (taken as `&str`), claims are numbered by `u64`; cell
counts, allowances, edit counts, marks and leases are `u64`; places and tally counts are `u32`.

Every public type implements `Debug`, `Clone`, `PartialEq` and `Eq`. `ClaimState` and `Tally`
are also `Copy`; `Tally` also implements `Default`. `ClaimError` implements `std::error::Error` and `Display`.

## `ClaimState`

```rust
pub enum ClaimState {
    Waiting,
    Held,
    Released,
    Lapsed,
    Withdrawn,
    Orphaned,
}

impl ClaimState {
    pub const fn is_open(&self) -> bool;
    pub const fn is_closed(&self) -> bool;
    pub const fn as_str(&self) -> &'static str;
}
```

`Waiting` and `Held` are open; the other four are closed. `as_str` gives `"waiting"`, `"held"`,
`"released"`, `"lapsed"`, `"withdrawn"` and `"orphaned"`, and `Display` writes the same text.

## `Board`

```rust
impl Board {
    pub fn new(model: &Model) -> Board;
    pub fn of_sheets(sheets: &[&str]) -> Board;
    pub fn editor(self, name: &str, allowance: u64, lease: u64, places: u32) -> Board;

    pub fn sheets(&self) -> Vec<String>;
    pub fn editors(&self) -> Vec<String>;
    pub fn allowance_of(&self, editor: &str) -> Option<u64>;
    pub fn lease_of(&self, editor: &str) -> Option<u64>;
    pub fn places_of(&self, editor: &str) -> Option<u32>;
}
```

`new` takes the model's worksheet names (`model.workbook.get_worksheet_names()`), in order, and no
editors. `of_sheets` does the same from a list of names, for a caller with no model at hand.
`editor` takes the board and gives it back with one more editor on it, after whatever was already
there; it checks nothing (opening does). The lookups give `None` for an editor not on the board.

## `Claim`

```rust
impl Claim {
    pub fn number(&self) -> u64;
    pub fn editor(&self) -> &str;
    pub fn sheet(&self) -> &str;
    pub fn range(&self) -> &str;
    pub fn area(&self) -> u64;
    pub fn state(&self) -> ClaimState;
    pub fn granted_at(&self) -> Option<u64>;
    pub fn is_open(&self) -> bool;
    pub fn is_closed(&self) -> bool;
}
```

`range` is the range written canonically (R3), without the sheet. `granted_at` is the mark the claim
was granted at, and `None` if it never was.

## `Register`

```rust
impl Register {
    pub fn open(board: Board) -> Result<Register, ClaimError>;
    pub fn board(&self) -> &Board;
    pub fn mark(&self) -> u64;

    pub fn request(&mut self, editor: &str, range: &str) -> Result<u64, ClaimError>;
    pub fn grant(&mut self) -> Vec<u64>;
    pub fn renew(&mut self, editor: &str) -> Result<(), ClaimError>;
    pub fn tell(&mut self, edits: u64) -> Result<Vec<u64>, ClaimError>;
    pub fn release(&mut self, number: u64) -> Result<(), ClaimError>;
    pub fn withdraw(&mut self, number: u64) -> Result<(), ClaimError>;

    pub fn claim(&self, number: u64) -> Option<Claim>;
    pub fn runs_through(&self, number: u64) -> Option<u64>;
    pub fn waiting(&self) -> Vec<u64>;
    pub fn held(&self) -> Vec<u64>;
    pub fn holder_of(&self, sheet: &str, cell: &str) -> Option<u64>;
    pub fn may_edit(&self, editor: &str, sheet: &str, cell: &str) -> bool;
    pub fn allowance_left(&self, editor: &str) -> Option<u64>;
    pub fn tally(&self, editor: &str) -> Tally;
    pub fn tallies(&self) -> Vec<EditorTally>;

    pub fn write(&self) -> Vec<u8>;
    pub fn read(record: &[u8], board: &Board) -> Result<Register, ClaimError>;
}
```

`request` returns the new claim's number. `tell` is the register being told the workbook has seen
`edits` edits; it returns the numbers of the claims that lapsed, in request order. `grant` returns
the numbers it granted, in request order.

`claim` gives `None` for a number no claim has. `runs_through` is the mark a claim was granted at plus
its editor's lease on the register's board (saturating at `u64::MAX`); `None` for a claim never
granted or a number no claim has; for a claim whose editor is not on the board it is the mark it was
granted at. `waiting` and `held` are in request order. `holder_of` gives the number of the held claim
covering `cell` (an A1 reference as R3 reads a cell) on `sheet`, and `None` when none does, when the
sheet is not on the board, or when `cell` is not a reference. `may_edit` is true when no held claim
covers the cell or one of the editor's own does, and false when the sheet is not on the board or
`cell` is not a reference. `allowance_left` gives `None` for an editor not on the board. `tally`
gives an empty tally for an editor with no claims; `tallies` gives one entry per editor on the board,
in board order.

## `Tally` and `EditorTally`

```rust
impl Tally {
    pub fn requested(&self) -> u32;
    pub fn waiting(&self) -> u32;
    pub fn held(&self) -> u32;
    pub fn released(&self) -> u32;
    pub fn lapsed(&self) -> u32;
    pub fn withdrawn(&self) -> u32;
    pub fn orphaned(&self) -> u32;
    pub fn open(&self) -> u32;
}

impl EditorTally {
    pub fn editor(&self) -> &str;
    pub fn tally(&self) -> Tally;
}
```

`open` is `waiting` plus `held`.

## `ClaimError`

```rust
pub enum ClaimError {
    NoSheets,
    EmptyEditor,
    EditorTwice(String),
    ZeroAllowance(String),
    ZeroPlaces(String),
    UnknownEditor(String),
    BadRange(String),
    UnknownSheet(String),
    OverAllowance { area: u64, allowance: u64 },
    NoPlace(String),
    NoSuchClaim(u64),
    NotHeld(u64),
    NotWaiting(u64),
    Backwards { edits: u64, mark: u64 },
    Unreadable,
}
```

Editor-carrying variants carry the editor's name; `BadRange` carries the range as given;
`UnknownSheet` the sheet named; `OverAllowance` the range's area and the editor's allowance; claim
variants the claim's number; `Backwards` the count told and the mark. `NoPlace` is R4 rule 5.
Reading checks the board first: against a board that is not sound it gives the error opening that
board would give, and otherwise a record that cannot be read gives `Unreadable`.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.

## Tests

The work is in the `ironcalc_base` crate at `base`. Held-out tests will grade observable behaviour
against the specification. They are an integration test of that crate: they reach the feature only
through `ironcalc_base::claims` and the crate's existing public API (`Model`), and touch nothing
private. The crate's own unit tests must keep passing (eight of them are `#[ignore]`d at the base
commit and are not counted).
