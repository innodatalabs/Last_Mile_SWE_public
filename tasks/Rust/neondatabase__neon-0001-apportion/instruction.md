# Task

The repository is checked out at `/app`. Implement the feature described below inside it,
in Rust, keeping the repository's own conventions.

Held-out tests will grade observable behaviour against this specification. The public
surface named in the interface section is what they call; nothing else about the
implementation is prescribed.

# Fair transfer budgets on a shared storage connection

Every pageserver and safekeeper in a Neon installation talks to object storage through a
small number of connections, and those connections are shared by all the tenants the node
holds. The storage abstraction in `libs/remote_storage` already bounds how many requests
may be in flight at once, but it has nothing to say about *whose* requests those are, and
nothing at all to say about a transfer that keeps failing.

Two things go wrong because of that.

The first is starvation. A tenant that has just been restored, or that has had a large
compaction, offers a backlog of large uploads. Those uploads are admitted in the order
they arrive, so for as long as the backlog lasts the connection carries that tenant's
payload and very little else. The small, frequent uploads other tenants depend on — index
parts, heatmaps, metric batches — queue behind it. Operators currently work around this by
giving noisy tenants their own node, which is expensive and manual.

The second is retry drift. A transfer that fails is retried, and the record of how many
times it has already been tried lives only in the memory of the process that is doing the
retrying. A node that restarts picks its backlog up again with that count lost, so an
object that cannot be written — because the payload is malformed, because the bucket
rejects it, because the credentials no longer authorise it — is tried again from scratch
after every restart. Each attempt costs the connection a slice of its budget that a
transfer which might actually succeed could have used.

What is missing is a deterministic ledger for one connection that:

- divides the payload a connection will carry in a window of time so that every tenant
  registered on that connection keeps a reserved share, while leaving a pool that any
  tenant may draw on once its own share is gone;
- bounds how many parcels of payload a connection begins in a window;
- counts the attempts a transfer has had, gives up on a transfer that has used them all,
  and starts the count again when a transfer finally succeeds;
- can be written down to an opaque record and picked back up, so that a restart does not
  lose the count.

The ledger decides; it does not act. It makes no requests, touches no files, spawns no
tasks and reads no clock: the caller tells it the current instant, performs the transfers
it hands back, and tells it how each one turned out. The same sequence of calls must
always give the same answers, on any machine, so that the behaviour can be reasoned about
in tests and in incident review.

This is the piece a node's upload queue would consult before it starts the next transfer,
and the piece it would persist alongside the queue so that the next process can carry on
where the last one left off.

# Requirements

## R1 Instants

The ledger reads no clock. Every call whose answer depends on time takes the current
instant as an argument. An instant is a count of ticks of whatever unit the caller
chooses, and the caller drives the ledger with instants that do not go backwards. The
same sequence of calls always produces the same answers.

## R2 The conduit

A conduit describes one connection to storage and the tenants that share it. It is
described with the length of a window, the payload a window carries, the number of
parcels a window begins, the attempts a stint is allowed, a cooloff, and the tenants
registered on it, in registration order.

A window length of zero describes no windows at all and is refused. A tenant registered
twice is refused. A conduit with no registered tenants is allowed.

A conduit is a description and never changes: it is handed to the ledger, and a ledger
picked back up may be handed a different one.

## R3 The window budget

Windows tile the instants from zero: the window of an instant is the instant divided by
the window length, rounding down. Every window begins with the whole budget: the payload
a window carries, and the parcels it begins.

The payload budget is divided into one share for each registered tenant and one share
that belongs to nobody. A tenant's floor is the payload a window carries divided by one
more than the number of registered tenants, rounding down. The free pool is whatever the
floors do not reserve. A conduit with no registered tenants has no floor and its whole
payload is free.

A tenant that is not registered on the conduit has no floor on it.

## R4 Parcels

A parcel is one transfer waiting to be made: an identifier, the tenant it is made for,
the key the payload is bound for, and the size of the payload in bytes.

A parcel is pending while it waits for an attempt, in flight while an attempt is in
progress, and otherwise finished: carried when the payload reached the storage, absorbed
when the storage already held it, abandoned when the ledger stopped trying. A parcel that
is pending or in flight is open; a parcel that is carried, absorbed or abandoned is
closed.

## R5 Taking parcels on

A parcel is taken on at an instant. It is pending from that instant, and it has had no
attempt.

A parcel naming a tenant the conduit does not carry is refused. A parcel whose identifier
belongs to a parcel the ledger still holds open is refused. A parcel whose identifier
belongs to a parcel the ledger has finished with is taken on again: it takes the tenant,
key and payload named the second time, it is pending from the instant it was taken on
again, and it keeps the place in the order that it had the first time.

The ledger holds parcels in the order they were first taken on, and reports them in that
order.

## R6 The stint

Every parcel carries a stint: the attempts the transfer in progress has used. Beginning a
parcel uses one attempt of its stint. Once a stint has used every attempt the conduit
allows, the ledger stops trying: the parcel is abandoned.

Because a stint closes on a productive outturn, the attempts it has used are the cost of
the transfer in progress rather than a lifetime total, and a productive outturn returns
the parcel to a full stint.

The attempts a stint has left are the attempts the conduit allows less the attempts it
has used, and never fewer than none. An identifier the ledger does not hold has no stint.

## R7 Beginning parcels

The ledger is asked, at an instant, to begin everything that may begin. It considers the
parcels it holds in the order they were first taken on, and a parcel may begin when all
of these hold:

1. it is pending;
2. it is eligible as at that instant;
3. its tenant's floor left in this window and the conduit's free pool together cover its
   payload;
4. the conduit has begun fewer parcels in this window than the window allows.

A parcel that begins becomes in flight, uses one attempt of its stint, and is counted
against the parcels this window begins. Its payload is drawn from its tenant's floor
first and from the free pool for whatever the floor does not cover. The ledger reports
the identifiers it began, in the order it began them.

The payload a parcel draws is spent when the parcel begins, whatever the attempt turns
out to be worth, and is restored only by the turn of the window.

## R8 Settling an attempt

The caller reports the outturn of the attempt in progress on a parcel, at an instant. An
identifier the ledger does not hold is refused, and so is a parcel with no attempt in
progress.

An outturn of carried or absorbed is productive: the parcel takes the matching stage, and
its stint closes, which leaves it with no attempt used.

An outturn of balked is not productive: the attempt stays used. The parcel is pending
again and eligible from the instant reported plus the conduit's cooloff, unless its stint
has nothing left, in which case the parcel is abandoned.

## R9 Looking at the ledger

The ledger reports, for a parcel it holds: the identifier, the tenant, the key, the
payload, the stage, whether the parcel is open or closed, the attempts its stint has
used, and the instant it is eligible from. It reports nothing for an identifier it does
not hold.

The ledger also reports, as at an instant: a tenant's floor left in that window, the free
pool left in that window, and the parcels begun in that window.

## R10 Refusals

A call is refused rather than ignored, and the refusal names what was wrong: the tenant
the conduit does not carry, the identifier that is already open, the identifier the
ledger does not hold, the identifier with no attempt in progress, or a damaged record.

## R11 Writing the ledger down and picking it up

A ledger is written down as a record: an opaque string of bytes that only this ledger
reads. Writing a ledger down twice without anything happening in between produces the
same record both times. A record is picked back up on a conduit, as at an instant; the
conduit is not part of the record.

Everything the ledger holds about a parcel is carried across: its tenant, its key, its
payload, the attempts its stint has used, and the instant it is eligible from. The order
the parcels were first taken on in is carried across. A parcel the ledger had finished
with is picked back up as it was.

Nothing is in flight after a pick-up. A parcel caught in the middle of an attempt is
pending again and eligible as at the instant of the pick-up.

What a stint has used, it has used. The attempts a parcel took before the pick-up are
carried across unchanged, and no stint is given back an attempt it had already taken.

A parcel that is open and whose tenant the conduit no longer carries is not left open.

The window accounting is carried across when the pick-up falls in the window the record
was written in: the floors, the free pool and the parcels begun are as they were. A
pick-up in any other window starts that window with the whole budget and nothing begun.

## R12 Records the ledger did not write

A record that this ledger did not write is refused as damaged rather than read as far as
it goes. A record that has been cut short, had a byte changed, or had bytes added to it
is damaged. Nothing outside the ledger depends on the shape of a record.

# Interface

Everything below is added to the `remote_storage` crate (`libs/remote_storage`) and is
reachable from the crate root: `remote_storage::Ledger`, `remote_storage::Conduit`, and so
on. How the crate arranges the modules behind that is up to the implementation.

`Conduit`, `ConduitError`, `Ledger`, `LedgerError`, `Outturn`, `Parcel`, `ParcelView` and
`Stage` all implement `Clone`, `Debug`, `PartialEq` and `Eq`. `Outturn` and `Stage` also
implement `Copy`, `PartialOrd`, `Ord` and `std::fmt::Display`. `ConduitError` and
`LedgerError` implement `std::error::Error`.

`RemotePath` is the crate's existing type.

## Constant

```rust
pub const DEFAULT_CONDUIT_ATTEMPTS: u32 = 3;
```

## `Conduit`

```rust
impl Conduit {
    pub fn new(
        window_len: u64,
        window_bytes: u64,
        max_parcels: u32,
        max_attempts: u32,
        cooloff: u64,
        tenants: Vec<String>,
    ) -> Result<Conduit, ConduitError>;

    pub fn window_len(&self) -> u64;
    pub fn window_bytes(&self) -> u64;
    pub fn max_parcels(&self) -> u32;
    pub fn max_attempts(&self) -> u32;
    pub fn cooloff(&self) -> u64;
    pub fn tenants(&self) -> Vec<String>;
    pub fn has_tenant(&self, tenant: &str) -> bool;
    pub fn floor_bytes(&self) -> u64;
    pub fn free_bytes(&self) -> u64;
    pub fn window_of(&self, now: u64) -> u64;
}
```

`tenants()` hands back the registered tenants in registration order.

```rust
pub enum ConduitError {
    WindowLenZero,
    DuplicateTenant(String),
}
```

`DuplicateTenant` carries the tenant that was registered twice.

## `Parcel`

```rust
impl Parcel {
    pub fn new(id: &str, tenant: &str, key: RemotePath, bytes: u64) -> Parcel;

    pub fn id(&self) -> &str;
    pub fn tenant(&self) -> &str;
    pub fn key(&self) -> &RemotePath;
    pub fn bytes(&self) -> u64;
}
```

## `Stage` and `Outturn`

```rust
pub enum Stage {
    Pending,
    InFlight,
    Carried,
    Absorbed,
    Abandoned,
}

impl Stage {
    pub fn as_str(&self) -> &'static str;
    pub fn is_open(&self) -> bool;
    pub fn is_closed(&self) -> bool;
}
```

`as_str()` gives `"pending"`, `"in-flight"`, `"carried"`, `"absorbed"` and `"abandoned"`.
`Display` writes the same text.

```rust
pub enum Outturn {
    Carried,
    Absorbed,
    Balked,
}

impl Outturn {
    pub fn as_str(&self) -> &'static str;
    pub fn is_productive(&self) -> bool;
}
```

`as_str()` gives `"carried"`, `"absorbed"` and `"balked"`. `Display` writes the same text.

## `ParcelView`

```rust
impl ParcelView {
    pub fn id(&self) -> &str;
    pub fn tenant(&self) -> &str;
    pub fn key(&self) -> &RemotePath;
    pub fn bytes(&self) -> u64;
    pub fn stage(&self) -> Stage;
    pub fn is_open(&self) -> bool;
    pub fn is_closed(&self) -> bool;
    pub fn attempts_used(&self) -> u32;
    pub fn eligible_from(&self) -> u64;
}
```

## `Ledger`

```rust
impl Ledger {
    pub fn open(conduit: Conduit) -> Ledger;
    pub fn conduit(&self) -> &Conduit;

    pub fn enrol(&mut self, parcel: Parcel, now: u64) -> Result<(), LedgerError>;
    pub fn due(&mut self, now: u64) -> Vec<String>;
    pub fn settle(&mut self, id: &str, outturn: Outturn, now: u64) -> Result<(), LedgerError>;

    pub fn view(&self, id: &str) -> Option<ParcelView>;
    pub fn ids(&self) -> Vec<String>;
    pub fn attempts_left(&self, id: &str) -> u32;
    pub fn floor_left(&self, tenant: &str, now: u64) -> u64;
    pub fn free_left(&self, now: u64) -> u64;
    pub fn begun_in_window(&self, now: u64) -> u32;

    pub fn write(&self) -> Vec<u8>;
    pub fn read(bytes: &[u8], conduit: &Conduit, now: u64) -> Result<Ledger, LedgerError>;
}
```

`enrol` takes a parcel on at `now`. `due` begins everything that may begin as at `now` and
hands back the identifiers it began, in the order it began them. `settle` reports the
outturn of the attempt in progress on `id` at `now`. `ids` hands back the identifiers the
ledger holds, in the order the parcels were first taken on. `write` produces the record;
`read` picks a record back up on `conduit` as at `now`.

```rust
pub enum LedgerError {
    UnknownTenant(String),
    DuplicateParcel(String),
    UnknownParcel(String),
    NotInFlight(String),
    Damaged,
}
```

`UnknownTenant` carries the tenant that is not registered on the conduit. `DuplicateParcel`,
`UnknownParcel` and `NotInFlight` each carry the identifier the call named.

## `RemoteStorageConfig`

```rust
impl RemoteStorageConfig {
    pub fn conduit(
        &self,
        window_len: u64,
        window_bytes: u64,
        tenants: Vec<String>,
    ) -> Result<Conduit, ConduitError>;
}
```

The conduit it describes begins as many parcels in a window as `concurrency_limit()`
reports (saturating at `u32::MAX`), allows `DEFAULT_CONDUIT_ATTEMPTS` attempts to a stint,
and uses the connection's `small_timeout` in whole milliseconds (saturating at `u64::MAX`)
as the cooloff.
