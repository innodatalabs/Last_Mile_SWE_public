## Role

You are a senior Java engineer working in the `dcm4che/dcm4che` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in the source.
Your edited working tree at `/app` is what gets graded.

Do not add or modify any file under a `src/test` directory: the graded tests are held out
and are applied over your working tree at grading time. The module builds offline with
`mvn -o -pl dcm4che-core ...` from `/app`.

Held-out tests will grade observable behaviour against the specification below.

## Task

## Prefetching bulk data that lives elsewhere

When dcm4che reads a dataset with `IncludeBulkData.URI`, or receives JSON or XML from a
DICOMweb service, pixel data and other large values are not loaded. They arrive as
`BulkData` references: a URI, an offset and a length. That keeps parsing cheap, but sooner
or later a viewer, a router or a transcoder wants the bytes. In practice those bytes sit
behind a handful of servers: a WADO-RS endpoint, a second archive, a local file store.

Today every caller fetches on demand, one reference at a time. Nothing spreads the load
across servers. Nothing stops one server from being asked for a gigabyte of frames at
once, and nothing backs off from a server that is struggling. Nothing notices that a
cached copy has aged and should be fetched again, and nothing gives up on a reference that
keeps failing. A process that restarts forgets which references it was still working on.

The feature adds a prefetch schedule to `org.dcm4che3.data`, beside `BulkData` itself.
The schedule follows each referenced segment through its life:

- it is waiting to be fetched;
- it is being fetched;
- it is held fresh until it should be fetched again;
- it is given up, or dropped by an operator.

Each server, identified by the origin of the segment's URI, has a policy. The policy says
how many tries a segment gets, how long to back off after a miss, how long a fetched copy
stays fresh, and how many bytes may be in transit from that server at once. Operators can
pause a server, trust it again, postpone or refresh a segment, and drop segments they no
longer need. The schedule can be saved as bytes and loaded back.

The schedule moves no bytes itself. It does no I/O, starts no threads and keeps no clock:
callers pass the current instant into every call that needs one, so the same sequence of
calls always yields the same answers. The contract follows.

---

## Requirements

Everything new is in package `org.dcm4che3.data` of module `dcm4che-core`. Moments are
`Instant` values and spans are `Duration` values (both `java.time`), and every one of them
is handed in by the caller.

### A. Vocabulary

| term | meaning |
|---|---|
| segment | one byte range named by a `BulkData`; its key is `BulkData.getURI()` |
| origin | the server a segment comes from, as given by `BulkData.origin()` |
| try | one fetch of a segment that was started |
| landing | a fetch that delivered the bytes |
| miss | a fetch that failed and may work later |
| loss | a fetch that showed the bytes no longer exist |
| open | a segment that is `PENDING`, `FETCHING` or `FRESH` |
| closed | a segment that is `ABANDONED` or `DROPPED`; it stays closed |
| paused | an origin an operator has stopped fetching from |
| unreliable | an origin the schedule has flagged |

A segment counts the tries it has used since its most recent landing. If it has never
landed, it counts them since it was tracked.

### B. Origin and policy

B1. `BulkData.origin()` takes `uriWithoutOffsetAndLength()` and parses it as a
`java.net.URI`.
- When it has an authority, the result is the lower-case scheme, `://` and the authority,
  as in `http://pacs.example:8080`.
- When it has a scheme but no authority, the result is the lower-case scheme followed by
  `:`, as in `file:`.
- When it has no scheme, or does not parse, the result is the empty string.

B2. An `OriginPolicy` is made of:
- `tries`: the most tries a segment may use between landings;
- `backoff`: how long a segment waits after a miss;
- `freshFor`: how long a landed copy stays fresh;
- `byteBudget`: the most bytes that may be fetching from one origin at a time.

B3. `PrefetchSettings` maps origins to policies. `put(origin, policy)` sets or replaces one
and returns the same settings. `policy(origin)` gives the policy, or null. `origins()`
lists every origin with a policy, sorted.

B4. `check()` throws a `PrefetchException` of kind `INVALID_SETTINGS` in any of these cases:
- there is no policy at all;
- an origin is null or empty;
- a policy is null;
- `tries` is below 1;
- `backoff` is null or negative;
- `freshFor` is null, zero or negative;
- `byteBudget` is below 1.

Otherwise `check()` does nothing.

B5. `new PrefetchSchedule(settings)` checks the settings and keeps a private copy of them.
`settings()` returns another copy, so a caller who changes the settings afterwards does not
change the schedule.

### C. Tracking and starting

C1. `track(bulkData, now)` adds a `PENDING` segment that is due at `now`. Its key is
`bulkData.getURI()`, its origin is `bulkData.origin()`, and its length is
`bulkData.longLength()`. The call returns the key.
- A length below zero raises `IllegalArgumentException`.
- An origin without a policy raises kind `NO_POLICY`.
- A key the schedule already holds, open or closed, raises kind `ALREADY_TRACKED`.

C2. `start(now)` begins fetches and returns the keys it started, in the order it started
them, as a list that is never null. A segment is a candidate when all of these hold:
- it is `PENDING` or `FRESH`;
- its due time is at or before `now`;
- its origin is not paused;
- it is not postponed past `now`.

Candidates are considered in order of due time, ties broken by key. A candidate starts if
the bytes already fetching from its origin, plus its own length, fit within the origin's
`byteBudget`. It also starts if nothing at all is fetching from its origin yet, whatever
its length. A candidate that does not fit is skipped, and later candidates are still
considered. Starting a segment makes it `FETCHING` and uses one try.

C3. `startFrom(origin, now)` is `start(now)` restricted to the candidates of one origin.
`startable(now)` returns how many keys `start(now)` would return, and changes nothing.

### D. Results of a fetch

D1. `landed(key, now)` reports that the bytes arrived.
- The segment's landing count rises by one.
- Its tries go back to zero.
- It becomes `FRESH`, due again at `now` plus the origin's `freshFor`.

D2. `missed(key, now)` reports a fetch that failed for now, and returns the segment's state
afterwards. The segment's lifetime miss count rises by one. A segment that has used every
try its origin's policy grants since it last landed is abandoned: it becomes `ABANDONED`
and its origin is flagged unreliable. Any other segment becomes `PENDING`, due at `now`
plus the origin's `backoff`.

D3. `lost(key)` reports that the bytes are gone for good. The segment becomes `ABANDONED`
and its origin is not flagged.

D4. Each of the three needs a `FETCHING` segment. A key the schedule does not hold raises
kind `NOT_TRACKED`, and a segment in any other state raises kind `NOT_FETCHING`. In both
cases nothing changes.

### E. Operator controls

E1. `drop(key)` makes an open segment `DROPPED`. A closed one raises kind `CLOSED`.
`dropUnder(prefix)` drops every open segment whose key starts with `prefix` and returns the
number dropped.

E2. `forget(key)` removes a closed segment from the schedule. An open one raises kind
`STILL_OPEN`.

E3. `pause(origin)` stops new fetches from an origin, and `resume(origin)` allows them
again. Fetches already running carry on. Both answer true only when they changed
something, and both answer false for an origin without a policy. `trust(origin)` clears the
unreliable flag and answers whether it was set.

E4. `postpone(key, until)` holds an open segment back from starting until `until`. A
second call replaces the first. A closed segment raises kind `CLOSED`.

E5. `refreshNow(key, now)` makes a `PENDING` or `FRESH` segment due at `now`. It does not
touch tries, landings or a postponement. A `FETCHING` segment raises kind `FETCHING`, and a
closed one raises kind `CLOSED`.

E6. Where no other kind is named above, any call given a key the schedule does not hold
raises kind `NOT_TRACKED`.

### F. Saving and loading

F1. `save()` returns bytes that hold, for every segment in any state:
- its key, origin and length;
- its state;
- its tries used, landings and misses;
- its due time, its postponement and its last landing time.

They also hold the unreliable origins. Pauses are not saved.

F2. `PrefetchSchedule.load(bytes, settings)` rebuilds a schedule under `settings`, which may
differ from the settings in use when the bytes were saved.
- The settings are checked before the bytes are looked at, so invalid settings raise kind
  `INVALID_SETTINGS` whatever the bytes are.
- Bytes that `save()` did not produce raise kind `CORRUPT`. This includes saved bytes
  that were shortened, lengthened or changed.
- A saved segment whose origin has no policy in `settings` raises kind `NO_POLICY`.

F3. The loaded schedule has the segments that were saved, each with its key, origin,
length, landings, misses, due time, postponement and last landing time. It has the same
unreliable origins, and no origin is paused. A segment that was overdue when it was saved
is overdue when it is loaded.

F4. No segment is `FETCHING` after a load. A fetch begun by the process that saved can no
longer report back, so such a segment is `PENDING` again, with its due time unchanged. The
tries a segment used since it last landed are still used after a load. Loading does not
hand any back.

### G. Queries

G1. Per key, each raising kind `NOT_TRACKED` for a key the schedule does not hold:

| method | returns |
|---|---|
| `state(key)` | the `SegmentState` |
| `originOf(key)` | the origin |
| `lengthOf(key)` | the length |
| `triesUsed(key)` | tries since the last landing |
| `triesLeft(key)` | how many more tries the origin's current policy allows before the next landing; zero when none are left, never negative |
| `landings(key)` | the landing count |
| `misses(key)` | the lifetime miss count |
| `dueAt(key)` | the due time |
| `postponedUntil(key)` | the postponement of an open segment, if it has one |
| `lastLanded(key)` | the time of the most recent landing, if there was one |

G2. Sorted lists:
- `keys()`;
- `withState(state)`;
- `forOrigin(origin)`;
- `paused()`;
- `unreliable()`.

Single checks: `isPaused(origin)` and `isUnreliable(origin)`.

G3. Per origin:
- `bytesInFlight(origin)` is the total length of its `FETCHING` segments;
- `waiting(origin)` counts its `PENDING` segments;
- `stale(origin, now)` counts its `FRESH` segments whose due time is before `now`;
- `landingsFrom(origin)` adds up the landings of its segments.

G4. `nextStart()` looks only at `PENDING` and `FRESH` segments of origins that are not
paused. For each such segment, take its due time, or its postponement when that comes
after the due time. The result is the earliest of these, and empty when there is no such
segment.

G5. `counts()` returns a `PrefetchCounts`: how many segments are tracked, and how many
sit in each state. Its `open()` and `closed()` add up the open and closed states.

G6. `reports()` returns one `OriginReport` per origin in the settings, sorted by origin.
Each report gives:
- the origin;
- its `PENDING` count, its `FETCHING` count and its bytes in flight;
- its `ABANDONED` count;
- whether the origin is paused, and whether it is unreliable.

G7. `view(key)` returns a `SegmentView` of one segment: its key, origin, state, length, tries
used, tries left, landings, misses and due time, and whether it is open and postponed.
`describe()` lists the view of each segment, sorted by key, a line apiece, with `\n`
between lines and no `\n` at the end. It returns `""` when nothing is tracked.

### H. Written forms

H1. `SegmentState.word()` is one of `pending`, `fetching`, `fresh`, `abandoned`, `dropped`.

H2. `PrefetchCounts.toString()`, for example:
`tracked=5 pending=1 fetching=1 fresh=2 abandoned=1 dropped=0`

H3. `OriginReport.toString()` writes the booleans as `yes` or `no`, for example:
`http://a.example pending=1 fetching=1 bytes=4096 abandoned=0 paused=no unreliable=yes`

H4. `SegmentView.toString()` is made of these parts, separated by single spaces:
1. the state word;
2. the key;
3. `tries=` with tries used, a slash, and tries used plus tries left;
4. `landings=` with the landing count;
5. `misses=` with the miss count;
6. `due=` with the due time as `Instant.toString()` writes it.

For example:
`fetching http://a.example/x?offset=0&length=10 tries=1/3 landings=0 misses=0 due=2026-03-01T08:00:00Z`

---

## Interface

Module `dcm4che-core`, package `org.dcm4che3.data`, Java 8 source level. Nothing existing
is removed or changed in shape; `BulkData` gains one method and the rest is new. Extra
package-private code is fine. The public declarations below are binding as written.

```java
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Optional;

// existing class, one new method
public class BulkData implements Value, Serializable {
    public String origin();
}

public final class OriginPolicy {
    public OriginPolicy(int tries, Duration backoff,
                        Duration freshFor, long byteBudget);
    public int tries();
    public Duration backoff();
    public Duration freshFor();
    public long byteBudget();
}

public final class PrefetchSettings {
    public PrefetchSettings();
    public PrefetchSettings put(String origin, OriginPolicy policy);
    public OriginPolicy policy(String origin);              // null if absent
    public List<String> origins();
    public void check();                                     // PrefetchException(INVALID_SETTINGS)
}

public enum SegmentState {
    PENDING, FETCHING, FRESH, ABANDONED, DROPPED;
    public String word();
    public boolean isOpen();
    public boolean isClosed();
}

public class PrefetchException extends IllegalStateException {
    public enum Kind {
        INVALID_SETTINGS, NO_POLICY, ALREADY_TRACKED, NOT_TRACKED, NOT_FETCHING,
        FETCHING, CLOSED, STILL_OPEN, CORRUPT
    }
    public PrefetchException(Kind kind, String detail);
    public Kind kind();
}

public final class PrefetchSchedule {
    public PrefetchSchedule(PrefetchSettings settings);
    public static PrefetchSchedule load(byte[] saved, PrefetchSettings settings);
    public byte[] save();
    public PrefetchSettings settings();

    // tracking, starting and results
    public String track(BulkData bulkData, Instant now);
    public List<String> start(Instant now);
    public List<String> startFrom(String origin, Instant now);
    public int startable(Instant now);
    public void landed(String key, Instant now);
    public SegmentState missed(String key, Instant now);
    public void lost(String key);

    // per key
    public SegmentState state(String key);
    public String originOf(String key);
    public long lengthOf(String key);
    public int triesUsed(String key);
    public int triesLeft(String key);
    public int landings(String key);
    public int misses(String key);
    public Instant dueAt(String key);
    public Optional<Instant> postponedUntil(String key);
    public Optional<Instant> lastLanded(String key);
    public SegmentView view(String key);

    // lists, origins and totals
    public List<String> keys();
    public List<String> withState(SegmentState state);
    public List<String> forOrigin(String origin);
    public List<String> paused();
    public List<String> unreliable();
    public boolean isPaused(String origin);
    public boolean isUnreliable(String origin);
    public long bytesInFlight(String origin);
    public int waiting(String origin);
    public int stale(String origin, Instant now);
    public int landingsFrom(String origin);
    public Optional<Instant> nextStart();
    public PrefetchCounts counts();
    public List<OriginReport> reports();
    public String describe();

    // operator controls
    public void drop(String key);
    public int dropUnder(String prefix);
    public void forget(String key);
    public boolean pause(String origin);
    public boolean resume(String origin);
    public boolean trust(String origin);
    public void postpone(String key, Instant until);
    public void refreshNow(String key, Instant now);
}

public final class PrefetchCounts {
    public int tracked();
    public int pending();
    public int fetching();
    public int fresh();
    public int abandoned();
    public int dropped();
    public int open();
    public int closed();
    public String toString();
}

public final class OriginReport {
    public String origin();
    public int pending();
    public int fetching();
    public long bytesInFlight();
    public int abandoned();
    public boolean paused();
    public boolean unreliable();
    public String toString();
}

public final class SegmentView {
    public String key();
    public String origin();
    public SegmentState state();
    public long length();
    public int triesUsed();
    public int triesLeft();
    public int landings();
    public int misses();
    public Instant due();
    public boolean postponed();
    public String toString();
}
```

`PrefetchCounts`, `OriginReport` and `SegmentView` have no public constructors: the schedule
builds them, and callers use their accessors.
