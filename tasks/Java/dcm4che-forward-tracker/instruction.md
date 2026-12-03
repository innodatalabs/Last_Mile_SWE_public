## Role

You are a senior Java engineer working in the `dcm4che/dcm4che` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in the source.
Your edited working tree at `/app` is what gets graded.

Do not add or modify any file under a `src/test` directory: the graded tests are held out
and are applied over your working tree at grading time. The module builds offline with
`mvn -o -pl dcm4che-net ...` from `/app`.

Held-out tests will grade observable behaviour against the specification below.

## Task

## Forward tracking for C-STORE sub-operations

dcm4che applications forward instances all the time: a router passes studies on to an
archive, a modality's storage SCU pushes to two PACS, a retrieve task sends what a C-MOVE
asked for. The network layer already knows how to open an association and send one
C-STORE. What it does not have is the bookkeeping around those sends. When a destination
answers "out of resources", nobody remembers to try that instance again later. When a
destination keeps refusing, nobody notices that it is in trouble. When the archive later
reports through storage commitment that it lost an instance, nothing sends it again. And
when the forwarding process stops and starts again, the list of what was still owed is
gone.

This change adds that bookkeeping to `org.dcm4che3.net.service`, next to the
`InstanceLocator` that already names an instance to be sent. A tracker keeps one transfer
per instance and destination AE. It decides which transfers may go out now, given each
destination's rule for retries, delays and parallel sends. It takes back the DIMSE status
of every C-STORE response and the result of storage commitment. It lets an operator hold a
destination, defer or expedite a transfer, change its priority or cancel it. And it can
write itself to a record and be restored from one, so a restarted router carries on from
where it stopped.

The tracker opens no association and touches no file or socket. It reads no clock: every
call that depends on time takes the current instant from its caller. The same calls
always give the same answers, so the behaviour can be pinned down exactly. It is described
below.

---

# Requirements

All new types live in package `org.dcm4che3.net.service` of module `dcm4che-net`. Instants
are `java.time.Instant` values and delays are `java.time.Duration` values; the tracker only
ever uses the instants its callers pass in. Priorities are the existing `org.dcm4che3.net.Priority` constants, and DIMSE
status values are the integers defined in `org.dcm4che3.net.Status`.

## Words used here

- A *transfer* is the tracker's account of sending one instance to one destination. Its
  key is the destination AE title, a slash, and the SOP Instance UID.
- A *destination* is a called AE title with a rule.
- A *store* is a C-STORE that the destination accepted. Every transfer counts its stores.
- An *attempt* is one C-STORE handed out for sending. A transfer counts the attempts it
  has used since its last store, or since it was enqueued if it has never been stored.
- The states are queued, sending, stored, secured, failed and withdrawn. Queued, sending
  and stored transfers are *open*. Secured, failed and withdrawn transfers are *settled*,
  and a settled transfer never changes state again.
- A destination may be *held* by an operator, and may be *degraded* by the tracker.

## 1. Rules and configuration

1.1 A `ForwardRule` has three parts. `attempts` is how many attempts a transfer may use
between two stores. `retryDelay` is how long a refused transfer waits before it is due
again. `parallel` is the most transfers to that destination that may be sending at once.

1.2 A `ForwardConfig` maps AE titles to rules. `with(aet, rule)` adds a rule or replaces
the one already there, and returns the same config. `ruleFor(aet)` returns the rule, or
null when there is none. `destinations()` lists the AE titles that have a rule, in
ascending order.

1.3 `validate()` throws a `ForwardException` with reason `BAD_CONFIG` when:
- the config has no rule;
- an AE title is null, is empty, is longer than 16 characters, or contains a slash or a
  backslash;
- a rule is null, has `attempts` below one, has a null or negative `retryDelay`, or has
  `parallel` below one.
Otherwise it returns normally.

1.4 `new ForwardTracker(config)` validates the config and builds an empty tracker. The
tracker keeps its own copy, so later changes to the config object do not reach it.
`config()` hands back a fresh copy of the rules the tracker works under.

## 2. Enqueueing and dispatching

2.1 `InstanceLocator.transferKey(aet)` returns the AE title, a slash, and the locator's
SOP Instance UID.

2.2 `enqueue(locator, aet, priority, now)` creates a queued transfer of that instance to
that destination, due at `now`, with no attempts used, no stores, no refusals and no status
recorded. It returns the transfer key. The reasons it fails for are `UNKNOWN_DESTINATION`
when the AE title has no rule, and `DUPLICATE_TRANSFER` when the tracker already has a
transfer under that key, whatever its state. A priority other than `Priority.HIGH`, `Priority.NORMAL` or `Priority.LOW` is
an `IllegalArgumentException`.

2.3 `dispatch(now)` hands out transfers for sending and returns their keys in the order
they were handed out. A queued transfer can go out at `now` if three things are true: `now`
has reached its due time, nobody holds its destination, and any deferral it carries has
expired by `now`. Such transfers are taken by priority (high, then normal, then low), then earliest due time,
then key. A transfer is passed over while its destination already has `parallel`
transfers sending. A transfer that is handed out becomes sending and uses one attempt.
The returned list is never null.

2.4 `dispatch(now, max)` does the same but stops after `max` transfers. With `max` below
zero there is no cap, and with `max` equal to zero the call sends nothing out. `ready(now)`
predicts the size of the list `dispatch(now)` would return, without changing anything.

## 3. Answers from the destination

3.1 `stored(key, status, now)` reports the DIMSE status of the C-STORE response for a
sending transfer, records the status as the transfer's last status, and returns the state
the transfer is left in. A status outside 0 to 0xFFFF is an `IllegalArgumentException`.

3.2 A status of 0x0000, or one from 0xB000 to 0xBFFF, is a store. One more store is counted
for the transfer and it becomes stored, waiting for storage commitment. A store ends
the stretch of attempts: the attempts used go back to zero.

3.3 A status from 0xA700 to 0xA7FF is a refusal, and adds one to the transfer's lifetime
refusal count. If the transfer has used every attempt its destination's rule allows since
its last store, it is failed and its destination is marked degraded. Otherwise it returns
to the queue and becomes due `retryDelay` after `now`.

3.4 Any other status is a rejection. The instance itself was turned away, so trying again
cannot help. The transfer is failed, and its destination is not marked.

3.5 `committed(key)` reports that storage commitment succeeded for a stored transfer. The
transfer becomes secured. `uncommitted(key, now)` reports that commitment failed for a
stored transfer. The transfer goes back to the queue with `now` as its due time, to be sent
once more.

3.6 `stored` gives `UNKNOWN_TRANSFER` for a key not held and `NOT_SENDING` for a transfer
that is not sending. `committed` and `uncommitted` give `UNKNOWN_TRANSFER` and
`NOT_STORED` in the same way. Nothing changes when any of these fails.

## 4. Operator actions

4.1 `cancel(key)` withdraws an open transfer, whatever its open state. A settled transfer
gives `SETTLED`. `cancelInstance(iuid)` withdraws every open transfer of that SOP Instance
UID and returns how many it withdrew.

4.2 `purge(key)` forgets a settled transfer entirely. An open transfer gives
`NOT_SETTLED`.

4.3 `hold(aet)` keeps a destination's queued transfers back from dispatch, and
`release(aet)` lets them go again. Transfers already sending are not touched. Each
returns true only if it changed something, and an AE title without a rule gives false.
`reinstate(aet)` removes the degraded mark, and returns true if the mark was present.

4.4 `defer(key, until)` keeps an open transfer back from dispatch until `until`. A transfer
already out with the destination stays out, and a later `defer` replaces an earlier one. A
settled transfer gives `SETTLED`.

4.5 `expedite(key, now)` moves a queued transfer's due time to `now`. It leaves the attempts used,
the stores and any deferral as they are. `reprioritize(key, priority)` gives a queued
transfer a new priority, and an unknown priority is an `IllegalArgumentException`. For
both, a transfer that is sending or stored gives `NOT_QUEUED` and a settled one gives
`SETTLED`.

4.6 Every method that takes a key gives `UNKNOWN_TRANSFER` when the key is not held, unless
this document says otherwise.

## 5. Record and restore

5.1 `record()` writes every transfer in whatever state. It writes the destination, the
instance, the priority, the attempts used, the stores, the refusals, the last status, the
due time and the deferral of each transfer, along with the held destinations and the
degraded ones.

5.2 `ForwardTracker.restore(record, config)` builds a tracker under `config`, which need
not match the configuration that was in force when the record was written. The config is
validated before the record is read, so a config that `validate()` refuses gives
`BAD_CONFIG` no matter what bytes come with it. A record this class did not write is rejected with `BAD_RECORD`, and so
is one that has been cut short, extended or altered. A transfer whose destination has no
rule in `config` is rejected with `UNKNOWN_DESTINATION`.

5.3 The restored tracker continues from where the old one stopped. It holds the same
transfers with the same destinations, priorities, stores, refusals, last statuses, due
times and deferrals, and the same held and degraded destinations. A transfer that was
overdue is still overdue straight after the restore.

5.4 Nothing is sending after a restore. The response to a C-STORE started by an earlier
process can no longer arrive, so a transfer that was sending is queued again and keeps its
due time. The attempts a transfer has used since its last store stay used: a restore gives
none of them back.

## 6. Readings

6.1 For one transfer, each of these gives `UNKNOWN_TRANSFER` for a key not held:
- `state`, `destination`, `instance` (the SOP Instance UID) and `priority`;
- `attemptsUsed`, and `attemptsLeft`, which is how many more attempts the current rule
  still permits before the next store, never below zero;
- `stores`, `refusals`, and `lastStatus`, which is empty until a status is recorded;
- `dueAt`, and `deferredUntil`, which is present only for an open transfer that carries a
  deferral.

6.2 These lists are all in ascending order:
- `keys()`;
- `inState(state)`;
- `forInstance(iuid)`, the keys of that SOP Instance UID;
- `forDestination(aet)`, the keys to that AE title;
- `held()` and `degraded()`.
`isHeld(aet)` and `isDegraded(aet)` test a single destination.

6.3 For one destination:
- `open(aet)` counts its open transfers;
- `sending(aet)` counts those that are sending;
- `overdue(aet, now)` counts its queued transfers whose due time is earlier than `now`;
- `storesTo(aet)` adds up the stores of its transfers.

6.4 `nextDue()` looks at the queued transfers whose destination nobody holds. For each,
the first instant it may go out is the later of its due time and its deferral. The result
is the smallest of those instants, or empty when there are no such transfers.

6.5 `tally()` returns a `ForwardTally` with the number of transfers held, the number in
each state, and the stores across all of them. `open()` adds up queued, sending and
stored. `settled()` adds up secured, failed and withdrawn.

6.6 `summaries()` returns one `DestinationSummary` for each destination with a rule, in
ascending order of AE title. Each gives the AE title, the open, sending and failed
transfers, and whether the destination is held and whether it is degraded.

6.7 `view(key)` returns a `TransferView` of one transfer: key, destination, state,
priority, attempts used, attempts left, stores, refusals, due time, and a flag that is set
when the transfer is open and has a deferral. `text()` gives the views of all transfers in
key order, one per line. Lines are separated by a single newline and the text does not end
with one. For an empty tracker it gives `""`.

## 7. Text forms

7.1 `ForwardState.label()` is the lower-case state name: `queued`, `sending`, `stored`,
`secured`, `failed`, `withdrawn`.

7.2 `ForwardTally.toString()` looks like
`transfers=4 queued=1 sending=1 stored=0 secured=1 failed=1 withdrawn=0 stores=2`.

7.3 `DestinationSummary.toString()` looks like
`PACS_A open=2 sending=1 failed=0 held=false degraded=true`.

7.4 `TransferView.toString()` is the key, the state label in square brackets, and then
`used=`, `left=`, `stores=`, `refusals=` and `priority=` with their values, and finally
`due=` with the due instant in its `Instant.toString()` form. There is one space between
parts, and the priority is written `HIGH`, `NORMAL` or `LOW`. For example:
`PACS_A/1.2.3 [sending] used=1 left=2 stores=0 refusals=0 priority=NORMAL due=2026-01-01T00:00:00Z`.

---

# Interface

Module `dcm4che-net`, package `org.dcm4che3.net.service`. The source level is Java 8. Every
existing type keeps its name and shape. One method is added to `InstanceLocator`, and the
types below are new. You may add package-private classes and methods as you like, but the
public signatures must be exactly these.

```java
// added to the existing class
public class InstanceLocator implements Serializable {
    public String transferKey(String aet);
}

public final class ForwardRule {
    public ForwardRule(int attempts, java.time.Duration retryDelay, int parallel);
    public int attempts();
    public java.time.Duration retryDelay();
    public int parallel();
}

public final class ForwardConfig {
    public ForwardConfig();
    public ForwardConfig with(String aet, ForwardRule rule);
    public ForwardRule ruleFor(String aet);                 // null when there is none
    public java.util.List<String> destinations();
    public void validate();                                  // throws ForwardException(BAD_CONFIG)
}

public enum ForwardState {
    QUEUED, SENDING, STORED, SECURED, FAILED, WITHDRAWN;
    public String label();
    public boolean isOpen();
    public boolean isSettled();
}

public class ForwardException extends RuntimeException {
    public enum Reason {
        BAD_CONFIG, UNKNOWN_DESTINATION, DUPLICATE_TRANSFER, UNKNOWN_TRANSFER,
        NOT_SENDING, NOT_STORED, NOT_QUEUED, SETTLED, NOT_SETTLED, BAD_RECORD
    }
    public ForwardException(Reason reason, String message);
    public Reason getReason();
}

public final class ForwardTracker {
    public ForwardTracker(ForwardConfig config);
    public static ForwardTracker restore(byte[] record, ForwardConfig config);
    public byte[] record();
    public ForwardConfig config();

    // changing state
    public String enqueue(InstanceLocator locator, String aet, int priority, java.time.Instant now);
    public java.util.List<String> dispatch(java.time.Instant now);
    public java.util.List<String> dispatch(java.time.Instant now, int max);
    public ForwardState stored(String key, int status, java.time.Instant now);
    public void committed(String key);
    public void uncommitted(String key, java.time.Instant now);
    public void cancel(String key);
    public int cancelInstance(String iuid);
    public void purge(String key);
    public boolean hold(String aet);
    public boolean release(String aet);
    public boolean reinstate(String aet);
    public void defer(String key, java.time.Instant until);
    public void expedite(String key, java.time.Instant now);
    public void reprioritize(String key, int priority);

    // reading one transfer
    public ForwardState state(String key);
    public String destination(String key);
    public String instance(String key);
    public int priority(String key);
    public int attemptsUsed(String key);
    public int attemptsLeft(String key);
    public int stores(String key);
    public int refusals(String key);
    public java.util.OptionalInt lastStatus(String key);
    public java.time.Instant dueAt(String key);
    public java.util.Optional<java.time.Instant> deferredUntil(String key);
    public TransferView view(String key);

    // reading many
    public java.util.List<String> keys();
    public java.util.List<String> inState(ForwardState state);
    public java.util.List<String> forInstance(String iuid);
    public java.util.List<String> forDestination(String aet);
    public java.util.List<String> held();
    public java.util.List<String> degraded();
    public boolean isHeld(String aet);
    public boolean isDegraded(String aet);
    public int open(String aet);
    public int sending(String aet);
    public int overdue(String aet, java.time.Instant now);
    public int storesTo(String aet);
    public int ready(java.time.Instant now);
    public java.util.Optional<java.time.Instant> nextDue();
    public ForwardTally tally();
    public java.util.List<DestinationSummary> summaries();
    public String text();
}

public final class ForwardTally {
    public int transfers();
    public int queued();
    public int sending();
    public int stored();
    public int secured();
    public int failed();
    public int withdrawn();
    public int stores();
    public int open();
    public int settled();
    public String toString();
}

public final class DestinationSummary {
    public String aet();
    public int open();
    public int sending();
    public int failed();
    public boolean held();
    public boolean degraded();
    public String toString();
}

public final class TransferView {
    public String key();
    public String destination();
    public ForwardState state();
    public int priority();
    public int attemptsUsed();
    public int attemptsLeft();
    public int stores();
    public int refusals();
    public java.time.Instant due();
    public boolean deferred();
    public String toString();
}
```

`ForwardTally`, `DestinationSummary` and `TransferView` are values that the tracker hands
out. The tests never construct them. They only read them through the methods above.
