## Role

You are a senior rust engineer working in the `quickwit-oss/quickwit` repository, checked out at `/app` and
pinned to its base commit. Implement the feature described below in the source. Your edited working
tree at `/app` is what gets graded.

## Task

# Async search for the Elasticsearch-compatible API

Quickwit's Elasticsearch-compatible API answers a search inside the request that asked for it. A
client that issues a query too expensive to finish quickly has two options today: wait on an open
connection until it is done, or give up and lose the work.

Add the async search API. A client submits a search, gets an identifier back as soon as the
search has taken longer than it is willing to wait, and polls that identifier until the search is
finished.

The identifier is the whole feature. Everything that makes this hard follows from the fact that a
search now outlives the request that started it: something has to own the running search, decide
how long to keep its result, hand the result back more than once, and let a client throw it away.

## Requirements

### Submitting

**R1 — A submit answers within the time the client allows.** `wait_for_completion_timeout` is how
long the client will wait for the search itself. When the search finishes inside that budget the
answer is the finished search. When it does not, the answer comes back **at the deadline anyway**,
carrying an identifier the client can poll. Waiting for the search regardless of the budget is not
an implementation of this.

**R2 — A search that is still running says so.** `is_running` is true, `is_partial` is true, and
the search results carried in the answer are empty rather than absent.

**R3 — Not every submit produces an identifier.** `keep_on_completion` asks for the result to be
kept once the search finishes. When it is not asked for and the search finished inside the budget,
the client already holds the whole answer, so there is nothing to poll: the answer carries **no
identifier at all** and nothing is kept. Keeping it anyway, and handing back an identifier nobody
asked for, is the common reading and is wrong.

**R4 — A search that outran the budget is always kept**, whatever `keep_on_completion` says.
The client cannot have the answer any other way.

### Polling

**R5 — Fetching a kept search returns it.** While it runs, the same shape as R2. Once it has
finished, the full results, `is_running` false, and the time it completed.

**R6 — Finished is not the same as complete.** `is_running` says whether the search is still
going. `is_partial` says whether the results are everything the query asked for. A search that has
finished but could not read part of what it was asked about is `is_running` false and `is_partial`
true at the same time.

**R7 — A fetch may wait as well.** A client that knows its search is nearly done should not have
to poll in a loop to find out. A fetch carrying `wait_for_completion_timeout` waits that long for
the search to finish before answering, and answers with the finished search when it does. Waiting
for an identifier that is not there is not waiting for anything: that answer comes back at once
rather than holding the connection for the client's whole budget.

**R8 — A search that failed is still fetchable.** The failure is reported when the client fetches
it, not by dropping the search on the floor.

### Keeping and discarding

**R9 — A kept search expires.** `keep_alive` is how long past *now* the result stays fetchable.
The answer always states when the search expires.

**R10 — Fetching extends the life of a search.** A client that is still polling is still
interested. A fetch that carries its own `keep_alive` extends by that instead.

**R11 — An expired search is gone, not re-run.** Re-running the query for an identifier that has
expired looks helpful and is wrong: the client asked about results from an instant that has
passed, and would silently receive results from a different one. An identifier that has expired,
one that was deleted, and one that never existed are the same answer.

**R12 — A client can throw a search away.** Deleting it releases it: it can no longer be fetched,
and whatever the gateway was holding for it is no longer held.

**R13 — Deleting stops the work.** A search nobody will fetch is work being done for nobody.

### Bounds

**R14 — How many searches may be kept at once is bounded**, because every client may submit and
none is obliged to come back.

**R15 — A full gateway refuses rather than evicts.** Making room by discarding the oldest kept
search is the obvious choice and is wrong: it destroys a result some other client is in the middle
of polling, and that client's next fetch cannot tell the difference between "your search was
thrown away to make room for someone else's" and "your search never existed". Refusing the new
submit is visible to the client that can still do something about it.

### Surface

**R16 — The status of a search can be asked for without its results.** The same metadata, without
the results, plus — once the search has finished — the status code the search itself answered.

**R17 — Identifiers are opaque and validated.** An identifier this gateway did not issue is
refused; it is never treated as the identifier of a search that might exist.

**R18 — How long a submit may be made to wait is bounded.** `wait_for_completion_timeout` decides
how long a connection is held open, and this API exists precisely so a client does not have to
hold one. A budget beyond what this gateway allows is refused rather than silently shortened: a
client that asked to wait ten minutes and got an identifier after one would conclude its search
was slow, when in fact its request was.

**R19 — No regression.** Every other endpoint the Elasticsearch-compatible API already serves is
unchanged, including the existing synchronous search and scroll.

## Interface

The held-out tests drive the REST API over HTTP against a real cluster. **They name no new Rust
symbol**: every type, trait and function they touch already exists at the base commit. The surface
under test is the wire contract below.

```
POST   /_elastic/{index}/_async_search
GET    /_elastic/_async_search/{id}
GET    /_elastic/_async_search/status/{id}
DELETE /_elastic/_async_search/{id}
```

The submit accepts the query parameters and request body the existing `_search` endpoint accepts,
plus `wait_for_completion_timeout`, `keep_alive` and `keep_on_completion`. The fetch and the status
endpoints accept `keep_alive`.

The answer to a submit, a fetch and a status request is a JSON object with these fields:

```jsonc
{
  "id": "...",                       // absent exactly when R3 applies
  "is_partial": true,
  "is_running": true,
  "start_time_in_millis": 1700000000000,
  "expiration_time_in_millis": 1700000432000,
  "completion_time_in_millis": 1700000001000,  // only once the search has finished
  "response": { /* the same object the synchronous search answers with */ }
}
```

A status request answers the same object without `response`, and with `completion_status` once the
search has finished.

Deleting answers `{"acknowledged": true}`.

Everything else is yours to shape. The existing `_search`, `_msearch`, `_count` and scroll handlers
keep their current behaviour and signatures.

## Verification

```bash
cargo fmt --all
cargo clippy --workspace --all-targets -- -D warnings
cargo test -p quickwit-integration-tests
cargo test -p quickwit-serve
```

All must be clean. The existing suites are part of the grade.

## What is graded

Your implementation in `/app` is graded by a held-out test suite that exercises the behavior above.
Existing tests must keep passing (no regressions). Do not read the network. Do not modify the tests.
