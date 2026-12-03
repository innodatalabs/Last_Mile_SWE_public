## Role

You are a senior rust engineer working in the `risingwavelabs/risingwave` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# A book of the alerts a node raises from its metrics

A compute node's metrics are read back by fragment, actor and table label (`get_label`) to decide
when something is wrong, but nothing records which alerts are firing, for which check, or for how
long, and an alert storm can page an on-call engineer hundreds of times. An operator cannot let an
alert fire for a limited time, cannot treat the pager differently from email, cannot bound how many
notifications a receiver may send between resets, cannot silence a receiver without retuning it, and
has no record of what became of alerts that ran out.

Operators have asked for an **alert book**. An alert is raised under one fingerprint (as the node
computes it) to a receiver on behalf of a check, at a severity: `critical` or `warning`. Alerts belong
to a receiver (pager, email, and so on, as the operator lists them). An alert stays firing through its
receiver's horizon — counted in slots of a length the operator chooses — after it was raised; a sweep
lapses what has run out. The book as a whole holds only so many alerts at once; each receiver holds
only so many at once and sends only so many notifications between resets, and a receiver can be
silenced so that nothing new is raised to it for a while. An alert can be rerouted, and a reroute that
leaves no severity resolves it. The book should be able to say, per receiver, what became of every
alert it holds.

A book is written down when the node stops and picked back up when it starts again. The terms it is
picked back up under need not be the terms it was written under: operators retune receivers between
restarts.

The book decides; it does not act. It sends nothing and reads no clock: every instant it needs is
handed to it. Fingerprints are built from the label values of a metric sample, so the way a sample's
label is looked up should be the book's rule, not a second copy of it.

## Requirements (observable behavior)

# Requirements

The book is the public module `risingwave_common_metrics::alerts`. Fingerprints, receiver names and checks are
strings, compared exactly as given. Instants and slot lengths are seconds as `u64`; counts are
`u32`. A call that is refused changes nothing.

## Feature 1 — The terms

### R1 — Opening a book

A book is opened against terms. The terms say how long a slot is, how many alerts the book may hold
firing at once, and list the receivers the book serves. A book keeps the terms it was opened
against, and they can be read back from it.

Opening is refused when a slot is of no length, when the book may hold no alerts, when a receiver is on
the terms twice, when a receiver may raise no alerts, or when a receiver may hold nothing at once. The slot
length is checked first, then the capacity; after that the terms are checked receiver by receiver in the
order the receivers were put on them, and each receiver is checked for being there twice, then its notifications,
then its cap.

### R2 — Receivers

A receiver has a horizon, counted in slots: the most slots after the one an alert was raised in
that it may still be firing. A horizon of nothing is allowed. It has notifications: how many
alerts it may raise between one reset and the next. And it has a cap: how many of its alerts may be
firing at once.

### R3 — Slots and the mark

Time is divided into slots of the length the terms give, counted from zero: the slot an instant
falls in is that instant divided by the slot's length. The book has a mark, the slot it was last
swept into; before it has been swept at all, the mark is slot zero.

### R4 — How long an alert stays firing

An alert raised in slot `s`, in a receiver whose horizon is `n`, is fresh through
slot `s + n`.

An alert is raised only while it is fresh. An alert still raised once the book has been swept into a
slot later than the last one it is fresh through has lapsed, which closes it.

## Feature 2 — Raising and rerouting

### R5 — Label values

`label_value(labels, name)` is the value of the label called `name` among `labels`, a sequence of
(name, value) pairs in order: the value of the first pair whose name is `name`, compared exactly, and
none when there is no such pair. An empty value is a value. `get_label` looks a sample's label up with
it before parsing the value.

### R6 — Sweeping

The book is swept as at an instant. The slot that instant falls in becomes the mark. Sweeping is
refused when that slot is earlier than the mark. Sweeping reports the fingerprints whose alerts lapsed,
in the order they were raised.

### R7 — Raising an alert

An alert for a fingerprint — its check and its severity, `critical`, `warning` or `none`
— is raised in a receiver at an instant. It is raised in the slot the instant falls in. Raising is
refused when any of these hold, and for the first of them that holds:

1. the receiver is not on the terms;
2. the receiver is silenced;
3. the fingerprint has an alert that is open;
4. the slot it would be raised in is earlier than the mark;
5. the severity is `none`;
6. the book already has as many open alerts as its capacity;
7. the receiver already has as many open alerts as its cap;
8. the receiver has no notifications left.

An alert that is raised is raised, goes last in the order the alerts were raised, and uses one
of the receiver's notifications. The book keeps at most one alert per fingerprint: a fingerprint whose alert is closed may
be given a new one, and the new alert replaces the closed one, in every respect a new alert as just
described. The receiver of an alert never changes.

### R8 — Rerouting and resolving

A raised alert can begin a reroute, after which it is being rerouted; that uses no notification. It is
refused when the book has no alert for the fingerprint and when the alert is not raised, in that order.

An alert being rerouted is rerouted with a check and a severity at an instant. That is refused, for the
first of these that holds, when the book has no alert for the fingerprint, when the alert is not being
rerouted, when the slot the instant falls in is earlier than the mark, and when the receiver has no notifications
left. Otherwise it uses one of the receiver's notifications. If the new severity is `none` the alert is resolved,
keeping the check and severity it had; otherwise the alert takes the new check and severity, counts as
raised in that slot, and is raised again. Either way it keeps its place in the order the alerts were
raised.

An open alert can be resolved, which closes it. That is refused when the book has no alert for the
fingerprint and when the alert is not open, in that order.

### R9 — Resets and silencing

A receiver is reset as at an instant. Resetting gives the receiver all its notifications back, and the slot that
instant falls in becomes the slot the receiver was last reset in. Nothing else gives notifications back.
Resetting is refused when the receiver is not on the terms and when that slot is earlier than the mark,
in that order.

A receiver can be silenced, after which no alert is raised in it until it is unsilenced. Silencing leaves the receiver's
alerts as they are, and a reroute in a silenced receiver goes ahead. Silencing a silenced receiver, or unsilencing one
that is not silenced, changes nothing. Silencing and unsilencing are refused when the receiver is not on the
terms.

## Feature 3 — What the book can tell you

### R10 — Looking

Raised and being rerouted are open; lapsed, resolved, abandoned and orphaned are closed. What is in effect for a fingerprint
is its alert's check and severity while the alert is open, and nothing otherwise.

For any fingerprint it has an alert for, the book gives the fingerprint, the receiver, the check, the severity, the
state and the slot the alert was raised in, and the last slot the alert is fresh through. It lists
every fingerprint in the order their alerts were raised; in that order, a receiver's raised fingerprints, the
fingerprints whose alert is being rerouted, and the fingerprints whose alert is open with severity `critical`. It says
what the mark is and how many open alerts it has; and, for a receiver on the terms, how many open alerts
it has, how many notifications it has left, whether it is silenced, and the slot it was last reset in, if it
has been reset.

It also gives: for a receiver, its next lapse — the raised fingerprint whose fresh-through slot is earliest,
with that slot, among equals the first raised; and, for a slot, the raised fingerprints (of receivers on
the terms) whose fresh-through slot is no later than it, in the order raised.

For any receiver it gives a tally: how many of the receiver's alerts the book keeps, and of those how many
are raised, being rerouted, lapsed, resolved, abandoned and orphaned. Every alert falls under exactly
one of those six, so they add up to the first. The tally also gives how many of them are open, how
many are open with severity `critical`, and whether the book keeps any of the receiver's alerts. The tallies can
be given receiver by receiver, in the order the terms name the receivers.

## Feature 4 — Writing down and picking up

### R11 — Writing the book down and picking it back up

A book can be written down. A record is picked back up against terms, which need not be the terms it
was written under.

The mark is carried across, and so is every alert with its fingerprint, its receiver, its check, its severity,
its state and the slot it was raised in; so is the order the alerts were raised in; and so
is how many notifications each receiver has used since it was last reset, the slot it was last reset in, and
whether it is silenced.

A reroute under way when the book was written down did not survive: an alert being rerouted is
abandoned, which closes it. An open alert whose receiver the terms no longer have is orphaned, which
closes it.

Writing the same book down twice gives the same record.

### R12 — A record that is not one

A record that did not come from writing a book down cannot be read. Neither can one that has been
altered since it was written, whether something was taken off the end of it, added to the end of it,
or changed inside it. Nor can any record be read against terms that are not sound.

## Interface

# Interface

Everything below is public from `risingwave_common_metrics::alerts`, declared in
`src/common/metrics/src/lib.rs` as `pub mod alerts;`. The names `Alert`, `AlertBook`, `AlertError`,
`AlertState`, `AlertTerms`, `Severity`, `Tally`, `ReceiverTally` and `label_value` are reachable directly from
that path.

Every public type implements `Debug`, `Clone`, `PartialEq` and `Eq`. `Severity`, `AlertState` and
`Tally` are also `Copy`; `Tally` also implements `Default`. `Severity`, `AlertState` and `AlertError`
implement `Display`, and `AlertError` implements `std::error::Error`.

## `label_value`

```rust
pub fn label_value<'a>(
    labels: impl IntoIterator<Item = (&'a str, &'a str)>,
    name: &str,
) -> Option<&'a str>;
```

R5's rule. `get_label` (`src/common/metrics/src/lib.rs`) finds the value it parses with
`label_value`, over the sample's label pairs in order.

## `Severity` and `AlertState`

```rust
pub enum Severity {
    Critical,
    Warning,
    None,
}

impl Severity {
    pub const fn as_str(&self) -> &'static str;
}

pub enum AlertState {
    Raised,
    Rerouting,
    Lapsed,
    Resolved,
    Abandoned,
    Orphaned,
}

impl AlertState {
    pub const fn is_raised(&self) -> bool;
    pub const fn is_rerouting(&self) -> bool;
    pub const fn is_open(&self) -> bool;
    pub const fn is_closed(&self) -> bool;
    pub const fn as_str(&self) -> &'static str;
}
```

`Severity::as_str` gives `"critical"`, `"warning"` and `"none"`. `AlertState::as_str` gives `"raised"`,
`"rerouting"`, `"lapsed"`, `"resolved"`, `"abandoned"` and `"orphaned"`. `Display` writes the same
text.

## `AlertTerms`

```rust
impl AlertTerms {
    pub fn new(slot_secs: u64, capacity: u32) -> AlertTerms;
    pub fn receiver(self, name: &str, horizon: u32, notifications: u32, cap: u32) -> AlertTerms;

    pub fn slot_secs(&self) -> u64;
    pub fn capacity(&self) -> u32;
    pub fn receivers(&self) -> Vec<String>;
    pub fn horizon_of(&self, receiver: &str) -> Option<u32>;
    pub fn notifications_of(&self, receiver: &str) -> Option<u32>;
    pub fn cap_of(&self, receiver: &str) -> Option<u32>;
}
```

`receiver` takes the terms and gives them back with one more receiver on them, after whatever was already
there; it does not check anything (opening does). `receivers` lists what was put on, in the order it was
put on; the three lookups give `None` for a receiver that is not on the terms. Terms with no receivers are
sound.

## `Alert`

```rust
impl Alert {
    pub fn fingerprint(&self) -> &str;
    pub fn receiver(&self) -> &str;
    pub fn check(&self) -> &str;
    pub fn severity(&self) -> Severity;
    pub fn state(&self) -> AlertState;
    pub fn since(&self) -> u64;
    pub fn is_open(&self) -> bool;
    pub fn is_closed(&self) -> bool;
}
```

`since` is the slot the alert was raised in.

## `AlertBook`

```rust
impl AlertBook {
    pub fn open(terms: AlertTerms) -> Result<AlertBook, AlertError>;
    pub fn terms(&self) -> &AlertTerms;
    pub fn mark(&self) -> u64;
    pub fn open_count(&self) -> u32;

    pub fn raise(&mut self, fingerprint: &str, receiver: &str, check: &str, severity: Severity, at: u64)
        -> Result<(), AlertError>;
    pub fn begin_reroute(&mut self, fingerprint: &str) -> Result<(), AlertError>;
    pub fn rerouted(&mut self, fingerprint: &str, check: &str, severity: Severity, at: u64)
        -> Result<(), AlertError>;
    pub fn resolve(&mut self, fingerprint: &str) -> Result<(), AlertError>;
    pub fn reset(&mut self, receiver: &str, at: u64) -> Result<(), AlertError>;
    pub fn silence(&mut self, receiver: &str) -> Result<(), AlertError>;
    pub fn unsilence(&mut self, receiver: &str) -> Result<(), AlertError>;
    pub fn sweep(&mut self, at: u64) -> Result<Vec<String>, AlertError>;

    pub fn alert_of(&self, fingerprint: &str) -> Option<Alert>;
    pub fn state(&self, fingerprint: &str) -> Option<AlertState>;
    pub fn firing_as(&self, fingerprint: &str) -> Option<(String, Severity)>;
    pub fn fresh_through(&self, fingerprint: &str) -> Option<u64>;
    pub fn fingerprints(&self) -> Vec<String>;
    pub fn raised(&self, receiver: &str) -> Vec<String>;
    pub fn rerouting(&self) -> Vec<String>;
    pub fn critical(&self) -> Vec<String>;
    pub fn next_lapse(&self, receiver: &str) -> Option<(String, u64)>;
    pub fn lapsing_by(&self, slot: u64) -> Vec<String>;
    pub fn open_of(&self, receiver: &str) -> Option<u32>;
    pub fn notifications_left(&self, receiver: &str) -> Option<u32>;
    pub fn is_silenced(&self, receiver: &str) -> Option<bool>;
    pub fn last_reset(&self, receiver: &str) -> Option<u64>;
    pub fn tally_of(&self, receiver: &str) -> Tally;
    pub fn tallies(&self) -> Vec<ReceiverTally>;

    pub fn write(&self) -> Vec<u8>;
    pub fn read(record: &[u8], terms: &AlertTerms) -> Result<AlertBook, AlertError>;
}
```

`open_count` counts open alerts across every receiver. `alert_of`, `state` and `fresh_through` give
`None` for a fingerprint the book has no alert for; `firing_as` gives what is in effect for the fingerprint — the check
and severity — or `None`. `fresh_through` is R4's slot under the book's terms (`s + n` saturating at
`u64::MAX`); for an alert whose receiver is not on the terms it is the slot it was raised in. `fingerprints`,
`raised`, `rerouting`, `critical` and `lapsing_by` are in the order the alerts were raised;
`critical` lists the fingerprints whose alert is open with severity `critical`. `raised` is empty, and
`next_lapse` is `None`, for a receiver not on the terms or with nothing raised. `notifications_left` is the
receiver's notifications less those it has used since it was last reset, or zero (`Some(0)`) when it has used
that many or more. `open_of`, `notifications_left` and `is_silenced` give `None` for a receiver that is not on
the terms; `last_reset` gives the slot the receiver was last reset in, or `None` when the receiver is not
on the terms or has never been reset.
`tally_of` counts the receiver's alerts the book keeps, and gives an empty tally for a receiver with none;
`tallies` gives one entry per receiver on the terms, in the order the terms name them.

The encoding `write` produces is not pinned.

## `Tally` and `ReceiverTally`

```rust
impl Tally {
    pub fn alerts(&self) -> u32;
    pub fn raised(&self) -> u32;
    pub fn rerouting(&self) -> u32;
    pub fn lapsed(&self) -> u32;
    pub fn resolved(&self) -> u32;
    pub fn abandoned(&self) -> u32;
    pub fn orphaned(&self) -> u32;
    pub fn open(&self) -> u32;
    pub fn critical(&self) -> u32;
    pub fn is_empty(&self) -> bool;
}

impl ReceiverTally {
    pub fn receiver(&self) -> &str;
    pub fn tally(&self) -> Tally;
}
```

`alerts` is how many of the receiver's alerts the book keeps (one per fingerprint: an alert replaced by its
fingerprint being given a new one is not counted). `open` is how many of them are raised or being
rerouted, and `critical` how many of those have severity `critical`. `is_empty` is so when the book keeps
none of the receiver's alerts.

## `AlertError`

```rust
pub enum AlertError {
    ZeroSlot,
    ZeroCapacity,
    ReceiverTwice(String),
    ZeroNotifications(String),
    ZeroCap(String),
    UnknownReceiver(String),
    ReceiverSilenced(String),
    AlreadyRaised(String),
    BeforeMark { slot: u64, mark: u64 },
    NothingToRaise(String),
    Full,
    ReceiverFull(String),
    NoNotifications(String),
    NoSuchAlert(String),
    NotRaised(String),
    NotRerouting(String),
    NotOpen(String),
    Unreadable,
}
```

The receiver-carrying variants (`ReceiverTwice`, `ZeroNotifications`, `ZeroCap`, `UnknownReceiver`, `ReceiverSilenced`,
`ReceiverFull`, `NoNotifications`) carry the receiver concerned and the others the fingerprint. `BeforeMark` carries the slot
concerned and the mark.

Resetting, silencing and unsilencing refuse a receiver not on the terms with `UnknownReceiver`; resetting and
sweeping refuse an earlier slot with `BeforeMark`.
Reading checks the terms first: against terms that are not sound it gives the error opening them
would give, and otherwise a record that cannot be read gives `Unreadable`.

## What is graded
Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.

## Tests

The work is in the `risingwave_common_metrics` crate (`src/common/metrics/`). Held-out tests will grade observable
behaviour against the specification. They are an integration test of that crate: they reach the
feature only through `risingwave_common_metrics::alerts`, and touch nothing private. The crate's own unit tests
(`cargo test -p risingwave_common_metrics --lib`) must keep passing.
