## Role

You are a senior Java engineer working in the `dcm4che/dcm4che` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in the source.
Your edited working tree at `/app` is what gets graded.

Do not add or modify any file under a `src/test` directory: the graded tests are held out
and are applied over your working tree at grading time. The module builds offline with
`mvn -o -pl dcm4che-net ...` from `/app`.

Held-out tests will grade observable behaviour against the specification below.

## Task

## Surveying which SOP classes and transfer syntaxes remote AEs accept

Before a router or archive forwards images to another DICOM node, someone needs to know what
that node will take: CT but not ultrasound, JPEG Baseline but only Explicit VR Little Endian for
MR, and so on. The only reliable way to find out is to ask the node itself through association
negotiation: propose presentation contexts in an A-ASSOCIATE-RQ and read the result of each one
in the A-ASSOCIATE-AC. dcm4che models both PDUs in `org.dcm4che3.net.pdu` (`AAssociateRQ`,
`AAssociateAC`, `PresentationContext`), but leaves the bookkeeping of such a survey to every
application that needs one.

A survey across a site is large: dozens of called AEs, each with a list of abstract syntaxes and
transfer syntaxes to try. Associations carry a limited number of presentation contexts, only so
many associations should be open at once, a node that is down rejects or drops the association,
and a negotiation that went wrong should be retried later, but not forever. When a node keeps
failing, there is no point in continuing to probe it. The results have to be kept somewhere a
restarted service can pick them up again.

This change adds `AAssociateRQ.addPresentationContextFor(String, String[])`, which proposes
several transfer syntaxes in one presentation context under the lowest free odd ID, and a
`ConformanceSurvey` in the same package. A survey holds probes: one abstract syntax with the
transfer syntaxes to propose, aimed at one called AE. It builds the A-ASSOCIATE-RQs (one open
association per called AE, a bounded number of presentation contexts in each, a bounded number of
open associations overall) and interprets the A-ASSOCIATE-AC, an association rejection or a
cancelled attempt that the caller reports back. An accepted context records the transfer syntax
the node chose; "abstract syntax not supported" and "transfer syntaxes not supported" are final
answers; anything else counts as a failed attempt, retried after a delay, until the probe has no
attempts left and its called AE is marked unreachable. Operators can pause AEs, clear the
unreachable mark, withdraw or retry probes. A snapshot of the survey can be restored after a
restart.

The survey opens no sockets and reads no clock. Callers associate with the nodes themselves and
pass the current time into every call that depends on it. For the common case, a new
`ApplicationEntity.survey` method sends one request over a real association and reports the
outcome back to the survey. Details follow.

---

## Requirements

New code lives in `org.dcm4che3.net.pdu` (module `dcm4che-net`) at source level 8. The caller
supplies every point in time (a `java.time.Instant`) and the retry delay (a `java.time.Duration`).
AE titles given to the survey must contain something other than whitespace and have at most 16
characters; otherwise the call throws `IllegalArgumentException`.

### The new AAssociateRQ method

`int addPresentationContextFor(String as, String[] tss)` adds a presentation context proposing
all of `tss`, in the given order, for abstract syntax `as`, and returns its presentation context
ID. The ID is the smallest odd number from 1 to 255 that no context of the request uses at that
moment, so an ID freed with `removePresentationContext` is used again. The context keeps its own
copy of the array. An empty `tss` is an `IllegalArgumentException`; when all 128 odd IDs are taken
the method throws `IllegalStateException`.

### Limits

`SurveySettings(attempts, retryDelay, contextsPerAssociation, maxOpenAssociations)` is a value
object. `attempts` bounds how often one probe is offered; `retryDelay` is how long a probe rests
after a failed attempt; `contextsPerAssociation` bounds the presentation contexts in one request;
`maxOpenAssociations` bounds the associations handed out and not yet answered.

It has a getter per value, copies `withAttempts`, `withRetryDelay`, `withContextsPerAssociation`
and `withMaxOpenAssociations` that each replace one value, value-based `equals` and `hashCode`,
and the constant `MAX_CONTEXTS = 128`. `validate()` accepts it when `attempts` and
`maxOpenAssociations` are positive, `contextsPerAssociation` is between 1 and 128 inclusive, and
the retry delay is non-null and zero or longer. Otherwise it throws `SurveyException` with kind
`INVALID_SETTINGS`.

`new ConformanceSurvey(settings, callingAET)` validates the settings before anything else, a
`null` value counting as invalid, and then checks the calling AE title. `settings()` and
`callingAET()` return them.

### Probes

`addProbe(id, calledAET, abstractSyntax, now, transferSyntaxes...)` registers a probe. The id
must not be blank, the called AE title follows the rule above, the abstract syntax must be a
non-empty string, `now` must be present, and there must be at least one transfer syntax, none of
them `null` or empty and none repeated. Violations are `IllegalArgumentException`s. An id the
survey already holds, in whatever state, is a `SurveyException` of kind `DUPLICATE_PROBE`.

A new probe is `PENDING`, added and ready at `now`, with no attempt used and no failure.

`ProbeState` lists `PENDING`, `OFFERED`, `ACCEPTED`, `UNSUPPORTED`, `GIVEN_UP` and `WITHDRAWN`.
`PENDING` and `OFFERED` are open (`isOpen()`); the remaining four are settled (`isSettled()`), and
a settled probe keeps its state. `code()` is the lower-case name with `_` replaced by `-`, such as
`given-up`.

### Restarting a survey

`snapshot()` produces bytes with the calling AE title, the unreachable called AEs, and for each
probe its id, called AE, abstract syntax, transfer syntaxes, state, attempts used, failures, the
accepted transfer syntax, the rejection result, and the times it was added, will be ready,
settled and last failed. Paused AEs and open associations are not recorded.

`ConformanceSurvey.restore(bytes, settings)` validates `settings` the way the constructor does
before it reads the bytes. Bytes that are anything but a snapshot exactly as produced (`null`,
empty, cut, extended, any byte altered) make it throw kind `CORRUPT`. From then on the settings
given here apply, whatever the snapshot was taken with.

The restored survey has the same calling AE title, the same unreachable AEs and every probe with
the values above. It has no paused AE and no open association: a probe that was `OFFERED` when the
snapshot was taken can no longer receive an answer, so it is pending again and its ready time
does not change. Attempts are restored as counted; an attempt spent before the restart remains
spent.

### Building requests

`open(now)` returns the A-ASSOCIATE-RQs it hands out, possibly none. Called AEs are visited in
ascending order of their titles. An AE is skipped when it already has an open association, is
paused, or is unreachable, or when none of its probes can be offered. A probe can be offered when

1. it is `PENDING`, and
2. it is ready, that is, its ready time is `now` or earlier.

The ready probes of the AE are sorted by ready time, oldest first, ties broken by ascending id, and up to
`contextsPerAssociation` of them. The call stops visiting AEs once `maxOpenAssociations`
associations are open.

Each request has the AE as called AE title and the survey's calling AE title, and one presentation
context per chosen probe, added in the order above with `addPresentationContextFor(abstract
syntax, transfer syntaxes)`. Each chosen probe turns `OFFERED` and uses one attempt, and the
association counts as open for that AE until one of the three outcome calls closes it.

`openFor(calledAET, now)` does the same for one AE and returns the request, or empty when that AE
gets none or the open-association limit is already reached. `openable(now)` tells how many
requests `open(now)` would return, without changing anything. `outstanding()` lists, ascending,
the AEs with an open association, and `offeredIn(calledAET)` the ids of the probes offered in it,
in presentation context ID order (empty when there is none).

### Outcomes

Each outcome call names a called AE with an open association, otherwise it throws kind
`NOT_OUTSTANDING`, and closes that association. The two calls returning a map list each probe of
the association with its new state, in presentation context ID order.

`accepted(calledAET, ac, now)` reads an `AAssociateAC` (`null` is an
`IllegalArgumentException`). For every probe it looks up the AC's presentation context with the
probe's ID:

- result 0 (acceptance) with a transfer syntax the probe proposed: the probe is `ACCEPTED`, that
  transfer syntax is recorded and `now` is its settle time;
- result 3 or 4 (abstract syntax / transfer syntaxes not supported): `UNSUPPORTED`, with the
  result recorded and `now` as settle time;
- no context with that ID, acceptance of a transfer syntax that was not proposed, or any other
  result: a failed attempt.

`rejected(calledAET, now)` means the association was rejected or aborted: every probe in it has a
failed attempt.

A failed attempt adds one to the probe's failures and makes `now` its last failure time. When a
probe has used up all the attempts the settings allow, it is given up: its state turns to
`GIVEN_UP` and its called AE is marked unreachable. Otherwise it goes back to `PENDING` with a ready
time of `now` plus `retryDelay`.

`cancelled(calledAET)` means the request was never sent. Its probes are `PENDING` again with the
ready time and failures they had, and each gets its attempt back.

### Operator actions

| call | effect |
|---|---|
| `pause(calledAET)` | no new request for that AE until `resume`; an open association stays open. Returns whether the AE was not paused yet; the title rule applies |
| `resume(calledAET)` | ends a pause; returns whether there was one |
| `clearUnreachable(calledAET)` | removes the unreachable mark; returns whether it was set. Given-up probes stay given up |
| `withdraw(id)` | a `PENDING` probe becomes `WITHDRAWN` |
| `withdrawCallee(calledAET)` | withdraws every `PENDING` probe of the AE; returns the count |
| `retryNow(id, now)` | a `PENDING` probe is ready at `now`; its attempts do not change |
| `retryCallee(calledAET, now)` | the same for every `PENDING` probe of the AE; returns the count |
| `forget(id)` | removes a settled probe so its id can be added again; an open one throws kind `OPEN` |

`withdraw` and `retryNow` throw kind `OFFERED` for an `OFFERED` probe and kind `FINAL` for a settled
one.

### Inspecting probes

For one probe: `state`, `calleeOf`, `abstractSyntaxOf`, `transferSyntaxesOf` (the proposed list in
its original order), `addedAt`, `readyAt`, `attemptsUsed`, `failures`; `acceptedSyntax` and
`settledAt`, empty until set; `rejection`, the recorded result while the probe is `UNSUPPORTED`
and empty otherwise; `lastFailureAt`, empty before the first failure; `attemptsLeft`, the attempts
the current settings still allow, never below zero.

`view(id)` returns a `ProbeView` with `id`, `callee`, `abstractSyntax`, `state`, `attemptsUsed`,
`attemptsLeft`, `failures`, `readyAt` and `acceptedSyntax` (an `Optional`). Views agree under
`equals` and `hashCode` when all of these agree. Its `toString()` reads

    ct-1 @PACS_A: offered (try 1/3, 0 failed) next 2024-09-20T07:30:00Z

id, ` @`, called AE, `: `, state code, ` (try `, attempts used, `/`, used plus left, `, `, failures,
` failed) next `, ready time; an accepted probe adds ` = ` and the accepted transfer syntax.

### Inspecting the survey

`probes()`, `inState(state)` and `forCallee(calledAET)` give ids in ascending order. `callees()`
gives, ascending, the called AEs that have probes; `unreachableCallees()` and `pausedCallees()`
are ascending too, and `isUnreachable` / `isPaused` test one AE. `nextReady()` returns the soonest moment at which a `PENDING` probe of an AE that is neither paused nor unreachable becomes ready, or empty.
`supported(calledAET)` maps abstract syntaxes, in ascending order, to the transfer syntax accepted
for them by that AE; when two accepted probes share an abstract syntax, the one with the smaller
id wins.

`tally()` returns a `SurveyTally`: `probes()`, `count(state)`, `pending()`, `offered()`,
`accepted()`, `unsupported()`, `givenUp()`, `withdrawn()`, `open()` and `settled()`. Two tallies holding
identical numbers compare `equals` and hash alike. Its `toString()`:

    pending 0 | offered 1 | accepted 4 | unsupported 1 | given-up 1 | withdrawn 1 (8 probes)

`calleeReports()` returns a `CalleeReport` per entry of `callees()`, same order: `callee()`,
`accepted()`, `unsupported()`, `givenUp()`, `withdrawn()`, `open()`, `paused()`, `unreachable()` and
`outstanding()`. Its `toString()` lists the flags that are set, in the order paused, unreachable,
outstanding, in parentheses, and nothing when none is set:

    PACS_B accepted 0, unsupported 0, given-up 0, withdrawn 1, open 1 (paused, outstanding)

`render()` is the `toString()` of every probe's view in id order, separated by `\n`, without a
final newline, and `""` for a survey without probes.

### Sending a request over an association

`ApplicationEntity.survey(survey, remote, rq, now)` sends `rq`, a request that `survey` handed out
for `rq.getCalledAET()`, from a local connection of the AE compatible with `remote` (the called
AE's connection), and reports the outcome back to the survey:

- the association is established: it returns what `survey.accepted(calledAET, ac, now)` returns
  for the A-ASSOCIATE-AC received, then releases the association (aborting it if the release
  fails);
- the association cannot be established, an `IOException` (an A-ASSOCIATE-RJ, an A-ABORT, a
  refused connection) or a `GeneralSecurityException`: it returns what
  `survey.rejected(calledAET, now)` returns;
- no local connection of the AE is compatible with `remote`: the request was never sent, so it
  calls `survey.cancelled(calledAET)` and rethrows the `IncompatibleConnectionException`;
- the thread is interrupted while associating: it calls `survey.rejected(calledAET, now)` and
  rethrows the `InterruptedException`.

### Error kinds

All `SurveyException`s (a subclass of `IllegalStateException`) carry `kind()`:
`CORRUPT` for unusable snapshot bytes; `DUPLICATE_PROBE` when `addProbe` reuses an id; `FINAL`
and `OFFERED` from `withdraw` and `retryNow` as described; `INVALID_SETTINGS` from `validate`, the
constructor and `restore`; `NOT_OUTSTANDING` from an outcome call without an open association;
`OPEN` from `forget`; `UNKNOWN_PROBE` whenever an id is passed that the survey does not know.

---

## Interface

Everything is in `org.dcm4che3.net.pdu` of `dcm4che-net` (Java 8), except `ApplicationEntity`,
which is in `org.dcm4che3.net`. `AAssociateRQ` and `ApplicationEntity` are existing classes that
each receive one public method; the other types are new. `Instant` and `Duration` are
from `java.time`; `List`, `Map` and `Optional` from `java.util`. Non-public helpers are allowed.

| type | kind | public members |
|---|---|---|
| `AAssociateRQ` | existing class | `int addPresentationContextFor(String as, String[] tss)` |
| `ApplicationEntity` | existing class (`org.dcm4che3.net`) | `Map<String, ProbeState> survey(ConformanceSurvey survey, Connection remote, AAssociateRQ rq, Instant now) throws IncompatibleConnectionException, InterruptedException` |
| `SurveySettings` | final class | constructor `(int attempts, Duration retryDelay, int contextsPerAssociation, int maxOpenAssociations)`; `static final int MAX_CONTEXTS`; `attempts()`, `retryDelay()`, `contextsPerAssociation()`, `maxOpenAssociations()`; `withAttempts(int)`, `withRetryDelay(Duration)`, `withContextsPerAssociation(int)`, `withMaxOpenAssociations(int)`; `void validate()`; `equals`, `hashCode`, `toString` |
| `ProbeState` | enum | `PENDING`, `OFFERED`, `ACCEPTED`, `UNSUPPORTED`, `GIVEN_UP`, `WITHDRAWN`; `boolean isOpen()`, `boolean isSettled()`, `String code()` |
| `ProbeView` | final class | `String id()`, `String callee()`, `String abstractSyntax()`, `ProbeState state()`, `int attemptsUsed()`, `int attemptsLeft()`, `int failures()`, `Instant readyAt()`, `Optional<String> acceptedSyntax()`; `equals`, `hashCode`, `toString` |
| `SurveyTally` | final class | `int probes()`, `int count(ProbeState)`, `int pending()`, `int offered()`, `int accepted()`, `int unsupported()`, `int givenUp()`, `int withdrawn()`, `int open()`, `int settled()`; `equals`, `hashCode`, `toString` |
| `CalleeReport` | final class | `String callee()`, `int accepted()`, `int unsupported()`, `int givenUp()`, `int withdrawn()`, `int open()`, `boolean paused()`, `boolean unreachable()`, `boolean outstanding()`; `toString` |
| `SurveyException` | class extending `IllegalStateException` | constructor `(SurveyException.Kind kind, String detail)`; `Kind kind()`; nested enum `Kind { CORRUPT, DUPLICATE_PROBE, FINAL, INVALID_SETTINGS, NOT_OUTSTANDING, OFFERED, OPEN, UNKNOWN_PROBE }` |

`ProbeView`, `SurveyTally` and `CalleeReport` instances come from the survey; their constructors
need not be public.

`ConformanceSurvey` is a public final class. Each per-probe query takes the probe id as its only
argument (`String id`): `state` → `ProbeState`; `calleeOf`, `abstractSyntaxOf` → `String`;
`transferSyntaxesOf` → `List<String>`; `acceptedSyntax` → `Optional<String>`; `rejection` →
`Optional<Integer>`; `attemptsUsed`, `attemptsLeft`, `failures` → `int`; `addedAt`, `readyAt` →
`Instant`; `settledAt`, `lastFailureAt` → `Optional<Instant>`; `view` → `ProbeView`. Its other
public members, by purpose:

```
setup        ConformanceSurvey(SurveySettings settings, String callingAET)
             static ConformanceSurvey restore(byte[] snapshot, SurveySettings settings)
             byte[] snapshot()
             SurveySettings settings()
             String callingAET()
             void addProbe(String id, String calledAET, String abstractSyntax, Instant now,
                           String... transferSyntaxes)

requests     List<AAssociateRQ> open(Instant now)
             Optional<AAssociateRQ> openFor(String calledAET, Instant now)
             int openable(Instant now)
             List<String> outstanding()
             List<String> offeredIn(String calledAET)

outcomes     Map<String, ProbeState> accepted(String calledAET, AAssociateAC ac, Instant now)
             Map<String, ProbeState> rejected(String calledAET, Instant now)
             void cancelled(String calledAET)

operators    boolean pause(String calledAET)
             boolean resume(String calledAET)
             boolean clearUnreachable(String calledAET)
             void withdraw(String id)
             int withdrawCallee(String calledAET)
             void retryNow(String id, Instant now)
             int retryCallee(String calledAET, Instant now)
             void forget(String id)


survey-wide  List<String> probes()
             List<String> inState(ProbeState state)
             List<String> forCallee(String calledAET)
             List<String> callees()
             List<String> unreachableCallees()
             List<String> pausedCallees()
             boolean isUnreachable(String calledAET)
             boolean isPaused(String calledAET)
             Optional<Instant> nextReady()
             Map<String, String> supported(String calledAET)
             SurveyTally tally()
             List<CalleeReport> calleeReports()
             String render()
```
