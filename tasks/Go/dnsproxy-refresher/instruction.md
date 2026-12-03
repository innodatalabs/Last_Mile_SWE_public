## Role

You are a senior go engineer working in the `AdguardTeam/dnsproxy` repository, checked out at
`/app` and pinned to its base commit. Implement the feature described below in
the source. Your edited working tree at `/app` is what gets graded.

Do not add or modify any `_test.go` file: the graded tests are held out and are
applied over your working tree at grading time.

Held-out tests will grade observable behaviour against the specification below.

## Task

# Keep bootstrapped upstream addresses fresh in dnsproxy

An encrypted upstream such as `tls://dns.example:853` or `https://dns.example/dns-query`
is addressed by a hostname, and before dnsproxy can dial it that hostname has to be
resolved through a bootstrap resolver. Today `CachingResolver` keeps whatever the last
lookup returned until its TTL runs out and then resolves again on the next dial, in the
request path. A long-running proxy wants the opposite: look each upstream host up again
shortly before its addresses go stale, back off when a bootstrap resolver fails, keep
the number of lookups in flight to each resolver small, tell a resolver that says the
name does not exist (`NXDOMAIN`, `REFUSED`) apart from one that is failing (`SERVFAIL`,
no reply), and stop asking a bootstrap resolver that answers nothing. When the proxy
restarts, it should pick up where it was instead of starting cold.

Add a `Renewer` to package `upstream`. Hosts are tracked against the bootstrap resolver
they are looked up through, either by name or straight from an upstream address with
`Adopt`. `Start` hands back the hosts to look up now under a per-resolver cap and an
overall cap; the caller then reports the response it got, or the rcode the lookup failed
with. The refresh interval follows the answer's TTL and the retry interval a quarter of
it, both clamped by a policy. Nudges, deferrals, moving a host to another resolver, reviving
stale hosts, unbarring resolvers and dropping hosts are supported, and the renewer saves
itself as zone-file text that a new process loads.

Two helpers come with it: `AnswerAddrs` pulls the addresses and the smallest TTL out of
a response (the lookup code in `resolver.go` uses it too), and `BootstrapHost` tells which
hostname, if any, an upstream address needs bootstrapped.

The renewer sends no query and never reads the clock; each instant is an argument.

---

# Requirements

Everything below lives in package `upstream` (`github.com/AdguardTeam/dnsproxy/upstream`).
Errors are the package's `Err...` constants, usually wrapped with the host or resolver
they concern, so test them with `errors.Is`. A call that returns an error changes nothing.
Host names are canonicalized with `dns.CanonicalName` (lower case, trailing dot) wherever
they are accepted, so `Dns.Example` and `dns.example.` are one host, and hosts are always
reported in that form. Resolvers are opaque, non-empty strings compared as given. Unless a
row says otherwise, naming a host that is not tracked fails with `ErrHostUnknown`.

## Helpers

- `AnswerAddrs(resp)` returns the valid IP of every A and AAAA record in the answer
  section, whatever its owner name, in record order (repeats kept), together with the
  smallest TTL among those records as a duration. Other record types, CNAME included, are
  ignored. With no such record it returns `nil` and `0`. The lookup in `resolver.go`
  takes its addresses and expiry from this function and behaves as it did.
- `Disowns(rcode)` is true for `dns.RcodeRefused` and `dns.RcodeNameError` and for
  nothing else. `RcodeNoReply` (−1) stands for a lookup that got no reply.
- `BootstrapHost(addr)` accepts `addr` in every form `AddressToUpstream` does (a bare
  `host:port` means plain DNS) and returns `(host, true, nil)` with the hostname the
  upstream must resolve before dialing, canonicalized. An address whose host is an IP
  literal (bracketed IPv6 included) and any `sdns://` stamp return `("", false, nil)`.
  An address `AddressToUpstream` would reject — a bad host, a bad port, a scheme it does
  not know — returns a non-nil error and `false`.

## Policy

`RenewPolicy` holds `Attempts` (lookups a host may make in one round), `MinRefresh` and
`MaxRefresh`, `MinRetry` and `MaxRetry` (clamping bounds), `Grace` (how long addresses
stay usable after their TTL has run out), `PerResolver` (lookups in flight to one
resolver) and `Slots` (lookups in flight overall). `Check()` fails with `ErrRenewPolicy`
if `Attempts`, `PerResolver` or `Slots` is below 1, if `MinRefresh` or `MinRetry` is not
positive, if a maximum is below its minimum (equal is fine), or if `Grace` is negative
(zero is fine). `NewRenewer(p)` returns `nil` and that error, or an empty renewer whose
`Policy()` is `p`.

## Host states

`HostState` values, printed by `String()`: `HostUnresolved` "unresolved",
`HostResolving` "resolving", `HostResolved` "resolved", `HostRetrying` "retrying",
`HostStale` "stale", `HostRemoved` "removed"; any other value prints as `HostState(<n>)`.
A host counts the *lookups* of its current round; its misses and changes count over its
whole life. It keeps the answer codes of its four latest lookups, oldest first: the
`dns.RcodeToString` name, `NOREPLY` for `RcodeNoReply`, `RCODE<n>` for a code without a
name.

## Operations

| Call | Allowed from | Result |
|---|---|---|
| `Track(host, resolver, at)` | — | new host, unresolved, due at `at`, no lookups. Empty host or resolver: `ErrHostName`. A host already tracked, even removed: `ErrHostKnown`. |
| `Adopt(addr, resolver, at)` | — | `Track` of the host `BootstrapHost(addr)` names; returns that canonical host. An address it rejects: `ErrHostName`; an address that needs no bootstrap: `ErrNoBootstrap`. Otherwise the errors of `Track`. On any error the returned host is `""`. |
| `Start(at)` | unresolved, resolved, retrying | see below |
| `Learned(host, at, resp)` | resolving | → resolved, see below |
| `Missed(host, at, rcode)` | resolving | see below |
| `Revive(host, at)` | stale (else `ErrNotStale`) | → retrying, no lookups, due at `at`; a bar on its resolver stays |
| `Drop(host)` | anything but resolving (`ErrResolving`) and removed (`ErrHostRemoved`) | → removed |
| `Rehome(host, resolver)` | as `Drop` | new resolver and a new round there: lookups back to zero; state, due time and history unchanged. Empty resolver: `ErrHostName`, checked first. |
| `Nudge(host, at)` | resolved, retrying | due at `at`, lookups untouched, returns `true`. In any other state nothing happens and it returns `false` with a nil error. |
| `Defer(host, until)` | any | not started while `until` is after the time given to `Start`; a newer deferral replaces the older; a lookup in flight goes on |
| `Wake(host)` | — | lifts the deferral; reports whether there was one (false for unknown hosts) |
| `Unbar(resolver)` | — | the resolver is asked again; reports whether it was barred. Stale hosts stay stale. |
| `Purge()` | — | deletes removed hosts and their deferrals; returns how many |

`Learned` and `Missed` on a host that is not resolving fail with `ErrNotResolving`.

**Start.** The candidates are hosts that are unresolved, resolved or retrying, due at
or before `at`, not deferred past `at`, on a resolver that is not barred. They are taken
earliest due first, then by name. A candidate is skipped while its resolver already has
`PerResolver` lookups in flight, and `Start` stops as soon as `Slots` lookups are in
flight. Each host taken becomes resolving with one more lookup this round. The names
taken are returned in order; the slice is never nil.

**Learned.** The response must be NOERROR, carry exactly one question whose name is the
host (compared canonically) and hold at least one address by `AnswerAddrs`; `nil` or
anything else fails with `ErrNoAddrs` and the host stays resolving. On success the host's
addresses become that set, each address once, sorted by `netip.Addr.Compare` (so IPv4
before IPv6). With `ttl` the TTL
`AnswerAddrs` reports, the refresh interval is `ttl` clamped into
`[MinRefresh, MaxRefresh]`, the retry interval is `ttl/4` clamped into
`[MinRetry, MaxRetry]`, and the addresses stay usable until `at + ttl + Grace` (no
clamping there). Lookups go back to zero, the host is due at `at` plus the refresh
interval and `NOERROR` is logged. The first answer, and any answer whose address set
differs from the one held, counts as a change; order and repeats in the response do not
matter.

**Missed.** The miss is counted and the code logged. If `Disowns(rcode)`, the host goes
stale: the resolver will not resolve this name, other hosts on it are unaffected and no
bar is set. Otherwise, when the host has used every lookup the policy allows in this
round, it goes stale and its resolver is barred. Otherwise it is retrying, due at `at`
plus its retry interval, or plus `MinRetry` if it has never been answered.

`BarredBy(resolver)` names the host whose round first barred the resolver; a later stale
round on the same resolver keeps that name.

## Reading

- For one host, `(zero, false)` when untracked: `HostStateOf`, `ResolverOf`, `Lookups`,
  `LookupsLeft` (lookups the policy still allows this round, never below zero), `Misses`,
  `Changes`, `DueAt` and `Rcodes` (a copy, non-nil for a tracked host). `AddrsOf` (a
  sorted copy), `ExpiresAt` and `Intervals` (refresh, retry, ok) also return false
  while the host has never been answered.
- Lists, all sorted and never nil: `Hosts()` (removed hosts too), `HostsIn(state)`,
  `HostsOn(resolver)` (not removed), `BarredResolvers()`, and `Lapsed(at)`, the hosts that
  are not removed and whose addresses are usable only until a moment not after `at`.
- `InFlight(resolver)` counts lookups in flight to a resolver; `Barred(resolver)` reports a
  bar.
- `NextStart()` is the earliest moment a host that is unresolved, resolved or retrying,
  on a resolver that is not barred, could start: for each such host the later of its due
  time and its deferral. False when there is none.
- `Census()` is `HostCensus{Hosts, Unresolved, Resolving, Resolved, Retrying, Stale,
  Removed, Misses, Changes}`; `Usable()` is the resolved count and `String()` prints
  `hosts=4 unresolved=1 resolving=0 resolved=1 retrying=0 stale=1 removed=1 misses=1 changes=1`.
- `Resolvers()` gives a `ResolverLoad{Resolver, Hosts, Resolving, Stale, Barred}` for each
  resolver with a host that is not removed, or with a bar, sorted by resolver, never nil;
  removed hosts are not counted.
- `Row(host)` prints
  `<host> via <resolver> <state> addrs=<addresses or -> lookups=<n>/<Attempts> misses=<n> due=<due>`,
  addresses comma-separated in sorted order, due time in RFC 3339 and UTC — for example
  `b.test. via 192.0.2.2:53 resolved addrs=192.0.2.53,2001:db8::53 lookups=0/2 misses=0 due=2026-11-10T09:01:00Z` —
  and `""` for an untracked host. `Report()` is `Row` of every host in name order, each
  followed by a newline.

## Saving and loading

`Save()` writes the renewer as zone-file text: every host in every state with its
addresses, intervals, expiry and deferral, and the barred resolvers with the hosts that
barred them. Which records it writes is up to the package.

`LoadRenewer(data, p)` checks `p` exactly as `NewRenewer` does, then rebuilds the renewer
from `Save` output under `p`, which need not be the policy the saved renewer had. Input
that `Save` did not produce, truncated input included, fails with `ErrRenewerSave`. The
refresh and retry intervals are clamped again by `p`.

Hosts, resolvers, states, addresses, intervals, expiry, lookups, misses, changes, answer
codes, due times, deferrals and bars all carry over. A host that was resolving comes back
retrying, still due when it was, since the process that sent its lookup has gone and its
reply can never be recorded; the lookups it made this round stay made.

---

# Interface

The held-out tests use these declarations, grouped by purpose. Unexported details,
the record layout of `Save` included, are up to you. Existing API the tests also use:
`dns.Msg` (`SetQuestion`, `Answer`, `Rcode`, `Response`) and `dns.A`, `dns.AAAA` and
`dns.CNAME` from `github.com/miekg/dns` to build responses, and `netip.Addr`'s `Is4` and
`AsSlice`.

```go
// in resolver.go, next to the lookup code that now uses it
func AnswerAddrs(resp *dns.Msg) (addrs []netip.Addr, ttl time.Duration)

// in upstream.go, next to AddressToUpstream
func BootstrapHost(addr string) (host string, ok bool, err error)

// policy and construction
type RenewPolicy struct {
	Attempts               int
	MinRefresh, MaxRefresh time.Duration
	MinRetry, MaxRetry     time.Duration
	Grace                  time.Duration
	PerResolver, Slots     int
}
func (p RenewPolicy) Check() error
func NewRenewer(p RenewPolicy) (*Renewer, error)
func LoadRenewer(data []byte, p RenewPolicy) (*Renewer, error)

// codes and errors (errors.Error constants)
const RcodeNoReply = -1
func Disowns(rcode int) bool
const ErrRenewPolicy, ErrHostName, ErrNoBootstrap, ErrHostKnown, ErrHostUnknown,
	ErrNotResolving, ErrResolving, ErrHostRemoved, ErrNotStale, ErrNoAddrs, ErrRenewerSave

type HostState int // HostUnresolved = 0, HostResolving, HostResolved, HostRetrying, HostStale, HostRemoved
func (s HostState) String() string

type Renewer struct{ /* unexported */ }

type renewerChanges interface { // the methods of *Renewer that change it
	Track(host, resolver string, at time.Time) error
	Adopt(addr, resolver string, at time.Time) (host string, err error)
	Start(at time.Time) []string
	Learned(host string, at time.Time, resp *dns.Msg) error
	Missed(host string, at time.Time, rcode int) error
	Revive(host string, at time.Time) error
	Rehome(host, resolver string) error
	Nudge(host string, at time.Time) (bool, error)
	Defer(host string, until time.Time) error
	Wake(host string) bool
	Unbar(resolver string) bool
	Drop(host string) error
	Purge() int
	Save() ([]byte, error)
}

type renewerReadings interface { // the methods of *Renewer that only read
	Policy() RenewPolicy
	HostStateOf(host string) (HostState, bool)
	ResolverOf(host string) (string, bool)
	AddrsOf(host string) ([]netip.Addr, bool)
	Lookups(host string) (int, bool)
	LookupsLeft(host string) (int, bool)
	Misses(host string) (int, bool)
	Changes(host string) (int, bool)
	DueAt(host string) (time.Time, bool)
	ExpiresAt(host string) (time.Time, bool)
	Intervals(host string) (refresh, retry time.Duration, ok bool)
	Rcodes(host string) ([]string, bool)
	Hosts() []string
	HostsIn(s HostState) []string
	HostsOn(resolver string) []string
	Lapsed(at time.Time) []string
	InFlight(resolver string) int
	Barred(resolver string) bool
	BarredBy(resolver string) (string, bool)
	BarredResolvers() []string
	NextStart() (time.Time, bool)
	Census() HostCensus
	Resolvers() []ResolverLoad
	Row(host string) string
	Report() string
}

type HostCensus struct {
	Hosts                                                     int
	Unresolved, Resolving, Resolved, Retrying, Stale, Removed int
	Misses, Changes                                           int
}
func (c HostCensus) Usable() int
func (c HostCensus) String() string

type ResolverLoad struct {
	Resolver                string
	Hosts, Resolving, Stale int
	Barred                  bool
}
```
