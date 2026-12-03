# Pace mirror fetches: retry waits, per-host pacing and host suspension that survive a restart

Gitblit can keep mirrors of repositories hosted elsewhere. When mirroring is enabled
(`git.enableMirroring`), a background service wakes up every `git.mirrorPeriod` and fetches every
mirror from its origin, one after another.

That works while every origin is healthy. It goes badly when one is not:

- When an origin host is down or refusing the credentials, every one of its mirrors is fetched again on
  every pass, forever. Each pass logs the same stack traces and spends connections on requests that
  are going to fail. Nobody is told that those mirrors have stopped being mirrors.
- After a failure the service has no notion of waiting a little and trying again soon; the only retry
  is the next full period.
- All mirrors of one big host are fetched back to back with nothing else in between, which is exactly
  what hosts rate-limit. There is no way to say "do not fetch from this host at all".
- Gitblit forgets everything when it restarts. A mirror that was being retried starts from scratch,
  and a restart in the middle of a fetch loses track of the attempt it was making.

Administrators want the mirror service to pace itself:

- Fetch only the mirrors that are due, at most a configurable number at once, never two mirrors of the
  same origin host at the same time, and never from a host on a block list.
- Treat the origin host as the thing that is up or down. A mirror whose fetch failed is tried again
  after a short wait that doubles with each further failure at its host, but never exceeds the normal
  period. Once the host answers, its mirrors go back to the normal period.
- Cap the number of fetches in a row a host may be sent without answering. A host whose last allowed
  fetch fails is suspended, and none of its mirrors is fetched until an administrator resumes it.
- Keep all of this in a small plan file next to the other Gitblit data, so that a restart, including
  one in the middle of a fetch, picks up where the service left off instead of starting over.

The decisions (which mirrors are due, when a failed mirror is retried, when a host is suspended, what
is kept across a restart) should live in one deterministic component that the mirror service drives. It
is handed the current time on every call rather than reading a clock, so it can be tested without
waiting, and it can write its state to bytes and read it back. The new settings go in
`defaults.properties` next to `git.mirrorPeriod`, and the repository manager runs the mirror service
through this component.

The behaviour is specified under Requirements and the public surface under Interface.

## Requirements

The fetch plan is the component that decides which mirrors the mirror service fetches and when. It is
`com.gitblit.service.fetchplan.FetchPlanner`, working under the limits of a
`com.gitblit.service.fetchplan.FetchPolicy`. Exact signatures are in the interface section. Times are
milliseconds as `long`; the plan never reads a clock and every time-dependent call is given `now`.

### R1. The policy

1. A policy has: `maxConcurrent`, the most fetches in progress at once; a `failureLimit`; a
   `retryDelay`; a `period`; and a set of blocked hosts.
2. The public constructor takes `maxConcurrent`, `failureLimit`, `retryDelay` and `period`, and has no
   blocked hosts. It throws `IllegalArgumentException` when `maxConcurrent` or `failureLimit` is
   below 1, when `retryDelay` is negative, or when `period` is below 1.
3. `withBlockedHost(host)` returns a copy of the policy in which `host` is blocked as well. It throws
   `IllegalArgumentException` when `host` is null or empty.
4. Policies are immutable: `withBlockedHost` never changes the policy it is called on.
5. `isBlocked(host)` tells whether the host is blocked. Host names are compared exactly as given
   (case-sensitive), here and everywhere in the plan.

### R2. The policy from Gitblit settings

`FetchPolicy.fromSettings(settings)` builds a policy from an `IStoredSettings`:

| setting | meaning | default |
|---|---|---|
| `git.mirrorMaxConcurrentFetches` | `maxConcurrent`; a value below 1 means 1 | `4` |
| `git.mirrorFailureLimit` | `failureLimit`; a value below 1 means 1 | `5` |
| `git.mirrorRetryDelay` | `retryDelay`, a frequency like `git.mirrorPeriod` | `5 mins` |
| `git.mirrorPeriod` | `period` (existing setting) | `30 mins` |
| `git.mirrorBlockedHosts` | blocked hosts, a space-delimited list | empty |

1. `git.mirrorRetryDelay` and `git.mirrorPeriod` are read with
   `TimeUtils.convertFrequencyToMinutes`, with a minimum of 1 minute for the retry delay and 5
   minutes for the period (the period minimum is the one the repository manager already uses), and
   converted to milliseconds (`minutes * 60000`).
2. The new settings are documented in `src/main/distrib/data/defaults.properties`, after
   `git.mirrorPeriod`, together with `git.mirrorPlanFile` (R12). The constants `FetchPolicy.DEFAULT_*`
   hold the defaults in the table.

### R3. Mirrors

1. `enroll(repository, host, now)` adds a mirror of `repository` whose origin is on `host`. It throws
   `IllegalArgumentException` when `repository` or `host` is null or empty.
2. A newly enrolled mirror is `WAITING`, eligible from `now`, and has never been answered.
3. `enroll` returns `true` when the repository was added and `false` when the plan already knows the
   repository; in that case nothing changes (the `host` argument is ignored).
4. `withdraw(repository)` removes the mirror from the plan and returns `true`; a fetch it had in
   progress no longer counts against any limit. For a repository the plan does not know it returns
   `false`.
5. A mirror is `WAITING` (not being fetched) or `FETCHING` (a fetch has been started and not yet
   settled).

### R4. Hosts

1. The hosts of the plan are the hosts of its mirrors. A host enters the plan with its first mirror,
   as `ACTIVE` (or `BLOCKED`, see 5). A host leaves the plan, with everything the plan knew about it,
   when its last mirror is withdrawn.
2. A host is in exactly one stage:
   - `ACTIVE`: the plan fetches its mirrors;
   - `SUSPENDED`: fetching from the host has been given up until it is resumed;
   - `BLOCKED`: the host is blocked.
3. `ACTIVE` hosts are open; `SUSPENDED` and `BLOCKED` hosts are closed. The plan never starts a fetch
   of a mirror on a closed host.
4. At most one mirror of a host is fetched at a time.
5. A host that the policy the plan works under blocks is never `ACTIVE`: it is `BLOCKED`.
6. A closed host stays closed whatever policy the plan works under. Only `resume` (R8) opens a
   `SUSPENDED` host again; nothing opens a `BLOCKED` host.

### R5. The series

1. A series is the run of fetches the plan starts at a host between answers from that host. An answer
   is the outcome `UPDATED` or `UNCHANGED` of a fetch of any of the host's mirrors; `FAILED` is not an
   answer.
2. Starting a fetch of a mirror uses one attempt of its host's series. If the host has an open series,
   the attempt belongs to it; otherwise starting opens a new series and the attempt is its first.
3. An answer closes the host's series. A failed fetch leaves it open.
4. A series allows at most the policy's `failureLimit` attempts.
5. Because an answer closes the series, the attempts a series has used are the cost of the series in
   progress, not a lifetime total, and a host whose series is closed has the whole `failureLimit`
   ahead of it, however many attempts its last series used.
6. `HostStatus.used()` is the number of attempts used by the host's latest series, open or closed. A
   closed series keeps its count until the next start opens a new series. A host at which no fetch
   has been started reports 0.

### R6. Starting fetches

1. `ready(now)` starts every mirror that meets all of these conditions, and no other:
   1. it is `WAITING`;
   2. its eligible instant is at or before `now`;
   3. its host is `ACTIVE`;
   4. no other mirror of its host is being fetched;
   5. fewer fetches are in progress in total than the policy's `maxConcurrent`.
2. Mirrors are considered in order of eligible instant, earliest first, and then by repository name
   (`String.compareTo`). Conditions 4 and 5 count the fetches started earlier in the same call. A
   mirror that cannot start because of conditions 3 or 4 is passed over and later mirrors are still
   considered.
3. A started mirror is `FETCHING`, and its host's series has used one more attempt (R5).
4. `ready` returns the started repositories as a `List<String>` in the order they were started; it
   returns an empty list when nothing starts.

### R7. Settling fetches

1. `settle(repository, outcome, now)` records how the mirror's fetch ended. It throws
   `IllegalArgumentException` when the plan does not know the repository or `outcome` is null, and
   `IllegalStateException` when the mirror is not `FETCHING`.
2. In every case the mirror is `WAITING` afterwards.
3. `UPDATED` and `UNCHANGED`: the host's series closes; the mirror is eligible from `now + period`;
   the last answer of both the mirror and the host is `now`.
4. `FAILED`, when the host's series has an attempt left: the mirror is eligible from `now + backoff`,
   where `backoff` is the policy's `retryDelay` doubled once for every attempt the host's series has
   used after its first, and never more than the policy's `period`:
   `backoff = min(period, retryDelay * 2^(used - 1))`. The series stays open. Other mirrors of the
   host keep their eligible instants.
5. `FAILED`, when the host's series has no attempt left: the host becomes `SUSPENDED`. The eligible
   instant of the mirror is not specified.

### R8. Resuming

1. `resume(host, now)` makes a `SUSPENDED` host `ACTIVE` again: it has no series (`used()` is 0) and
   its full `failureLimit` ahead of it, and its last answer is unchanged. Every mirror of the host
   whose eligible instant is later than `now` becomes eligible from `now`; the others keep theirs. It
   returns `true`.
2. For a host in any other stage (including `BLOCKED`) `resume` returns `false` and nothing changes.
   For a host the plan does not have it throws `IllegalArgumentException`.

### R9. Looking at the plan

1. `status(repository)` returns a `MirrorStatus` for the mirror as it is at the time of the call, or
   `null` when the plan does not know the repository. `hostStatus(host)` returns a `HostStatus`, or
   `null` when the plan does not have the host. A status does not change afterwards.
2. `MirrorStatus` reports the repository, host, stage, eligible instant, and the instant of the latest
   answer to a fetch of that mirror (`-1` if there was none).
3. `HostStatus` reports the host, its stage, `used()` (R5.6), the instant of its latest answer (`-1`
   if it never answered), and `mirrors()`, the number of the plan's mirrors on the host. `isOpen()`
   and `isClosed()` follow R4.3.
4. `attemptsLeft(host)` is the number of fetches the plan may still start at the host: 0 for a
   closed host; `failureLimit - used`, but not below 0, for a host with an open
   series; `failureLimit` for an open host without an open series. It throws
   `IllegalArgumentException` for a host the plan does not have.
5. `repositories()` lists every repository in the plan, `hosts()` every host, and `fetching()` the
   `FETCHING` repositories, all sorted by name.
6. `policy()` returns the policy the planner works under.

### R10. Writing the plan down and picking it up

1. `write()` returns the plan as bytes. The format is the implementation's choice.
2. `FetchPlanner.read(data, policy, now)` returns a planner holding the mirrors and hosts of the plan
   that `data` was written from. It works under the `policy` given to `read`, which need not be the
   policy the plan was written under; from then on every limit, delay and period comes from that
   policy.
3. Every mirror comes back with its repository, host, eligible instant and last answer. Every host
   comes back with its latest series (the attempts it has used and whether it is open) and its last
   answer.
4. Nothing is fetching after a read. A fetch that was in progress when the plan was written did not
   finish and has no outcome; the eligible instant of its mirror becomes `now`.
5. What a series has used, it has used. The attempts a host's series took before the plan was
   written, including the one an unfinished fetch started, are carried across unchanged, and no series
   is given back an attempt it had already taken. An unfinished fetch is not an answer and does not
   close the series.

### R11. Damaged plan data

1. `read` throws `IllegalArgumentException` for `null` data.
2. For data that is not something `write()` produced (junk, a cut-short copy, a copy with bytes
   changed or appended) `read` either throws `IllegalArgumentException` or returns a planner that obeys
   R10.4 (nothing is fetching). It never throws anything else.

### R12. Order, determinism and the mirror service

1. The plan's answers depend only on the calls made and the `now` values given; it reads no clock and
   uses no randomness. Every list the plan returns is a new `List<String>`; changing it does not
   change the plan.
2. A new `com.gitblit.service.MirrorFetchService` (a `Runnable`, like the existing `MirrorService`)
   fetches mirrors through a `FetchPlanner` built with `FetchPolicy.fromSettings`. On every pass it
   enrolls each repository that has a mirror remote, with the remote URL's host in lower case
   (`localhost` for a URL without a host); withdraws repositories that no longer exist; fetches the
   repositories `ready` starts; and settles each one as `UPDATED` (refs updated), `UNCHANGED` (no ref
   updates) or `FAILED` (the fetch threw).
3. The service reads the plan from its plan file when it is created (starting an empty plan if the
   file is missing or cannot be read) and writes the plan to the file after every pass. The file is
   the `git.mirrorPlanFile` setting, default `${baseFolder}/mirrors.plan`.
4. `MirrorFetchService` offers `getStatus(repository)`, `getHostStatus(host)` (the plan's statuses, or
   null) and `resume(host)` (resumes a suspended host and writes the plan; false for an unknown host).
5. `RepositoryManager` runs `MirrorFetchService` in place of `MirrorService`, every
   `min(git.mirrorPeriod, git.mirrorRetryDelay)` minutes, so retry waits shorter than the period are
   honoured. The existing `MirrorService` class stays as it is.

## Interface

Java 8 source level (the repository compiles with `source`/`target` 1.8): no records, no `var`, no
switch expressions. Everything below is public; anything else the implementation needs may be
package-private or private. All exceptions are unchecked. Times are `long` milliseconds.

### Package `com.gitblit.service.fetchplan`

#### `public enum FetchOutcome`

| constant | `label()` | answer |
|---|---|---|
| `UPDATED` | `"updated"` | yes |
| `UNCHANGED` | `"unchanged"` | yes |
| `FAILED` | `"failed"` | no |

```java
public String label()
public boolean isAnswer()          // true for UPDATED and UNCHANGED
```

#### `public enum MirrorStage`

Declared in this order:

| constant | `label()` |
|---|---|
| `WAITING` | `"waiting"` |
| `FETCHING` | `"fetching"` |

```java
public String label()
```

#### `public enum HostStage`

Declared in this order:

| constant | `label()` | `isClosed()` |
|---|---|---|
| `ACTIVE` | `"active"` | `false` |
| `SUSPENDED` | `"suspended"` | `true` |
| `BLOCKED` | `"blocked"` | `true` |

```java
public String label()
public boolean isClosed()
```

#### `public final class FetchPolicy`

```java
public static final int DEFAULT_MAX_CONCURRENT = 4;
public static final int DEFAULT_FAILURE_LIMIT = 5;
public static final String DEFAULT_RETRY_DELAY = "5 mins";
public static final String DEFAULT_PERIOD = "30 mins";

public FetchPolicy(int maxConcurrent, int failureLimit, long retryDelay, long period)
        // throws IllegalArgumentException as in R1.2

public static FetchPolicy fromSettings(com.gitblit.IStoredSettings settings)   // R2

public FetchPolicy withBlockedHost(String host)   // returns a copy; IllegalArgumentException as in R1.3

public int maxConcurrent()
public int failureLimit()
public long retryDelay()
public long period()
public boolean isBlocked(String host)
```

#### `public final class MirrorStatus`

No public constructor. A snapshot; it never changes after it is returned.

```java
public String repository()
public String host()
public MirrorStage stage()
public long eligibleAt()
public long lastAnswered()    // -1 if no fetch of this mirror was ever answered
```

#### `public final class HostStatus`

No public constructor. A snapshot; it never changes after it is returned.

```java
public String host()
public HostStage stage()
public int used()             // attempts used by the host's latest series, open or closed (R5.6)
public long lastAnswered()    // -1 if the host never answered
public int mirrors()          // number of the plan's mirrors on this host
public boolean isOpen()       // stage is ACTIVE
public boolean isClosed()     // stage is SUSPENDED or BLOCKED
```

#### `public final class FetchPlanner`

Not thread-safe.

```java
public FetchPlanner(FetchPolicy policy)       // IllegalArgumentException if policy is null

public FetchPolicy policy()

public boolean enroll(String repository, String host, long now)
        // true if added; false if already known (no change); IllegalArgumentException for null/empty arguments
public boolean withdraw(String repository)    // true if it was known

public List<String> ready(long now)           // started repositories in start order; empty list if none

public void settle(String repository, FetchOutcome outcome, long now)
        // IllegalArgumentException: unknown repository or null outcome
        // IllegalStateException: mirror not FETCHING

public boolean resume(String host, long now)
        // true if the host was SUSPENDED; false otherwise (no change); IllegalArgumentException if unknown

public MirrorStatus status(String repository) // null if unknown
public HostStatus hostStatus(String host)     // null if the plan has no mirror on that host
public int attemptsLeft(String host)          // IllegalArgumentException if unknown
public List<String> repositories()            // all, sorted by name
public List<String> hosts()                   // all, sorted by name
public List<String> fetching()                // FETCHING ones, sorted by name

public byte[] write()
public static FetchPlanner read(byte[] data, FetchPolicy policy, long now)
        // IllegalArgumentException for null or damaged data (R11)
```

`List` is `java.util.List`.

### Package `com.gitblit.service`

#### `public class MirrorFetchService implements Runnable`

```java
public MirrorFetchService(IStoredSettings settings, IRepositoryManager repositoryManager)
        // no plan file: the plan lives in memory only
public MirrorFetchService(IStoredSettings settings, IRepositoryManager repositoryManager, java.io.File planFile)

public boolean isReady()                          // git.enableMirroring
public boolean isRunning()
public void close()
public void run()
public MirrorStatus getStatus(String repositoryName)   // null if not a known mirror
public HostStatus getHostStatus(String host)           // null if no known mirror is on that host
public boolean resume(String host)                     // false if not suspended or unknown
```

### Settings (`src/main/distrib/data/defaults.properties`)

```properties
git.mirrorMaxConcurrentFetches = 4
git.mirrorFailureLimit = 5
git.mirrorRetryDelay = 5 mins
git.mirrorBlockedHosts =
git.mirrorPlanFile = ${baseFolder}/mirrors.plan
```

`com.gitblit.Keys` is generated from this file by the build, so each key is available as
`Keys.git.<name>` once it is in the file.

## Working in this repository

- The repository is checked out at `/app`. Gitblit normally builds with Moxie/Ant; in this environment
  it builds with Maven through `/app/pom.xml`, which mirrors `build.moxie` (same sources, resources and
  dependencies, Java 8 source level, JUnit 4). Maven runs offline: use `mvn -o`.
- The build generates `com.gitblit.Keys` from `src/main/distrib/data/defaults.properties` on every
  run, so a setting added to that file is available as a `Keys` constant on the next build.
- Compile with `mvn -o -q compile`; run a test class with, for example,
  `mvn -o -q test -Dtest=TimeUtilsTest`.
- Held-out tests will grade observable behaviour against the specification above.
