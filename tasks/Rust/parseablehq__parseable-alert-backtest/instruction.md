# Parseable: alert backtesting

Before turning an alert on, or after tuning its threshold, a user wants to know how the alert *would have behaved*
on the data that is already stored: when it would have fired, for how long, which groups caused it, which
notifications it would have sent, and what its time to recovery would have been. Parseable can only evaluate an alert
at the current moment. Add **alert backtesting**: replay an alert definition over a historical time range, one
evaluation at a time, and report every evaluation, the incidents it would have opened and resolved, their
notifications and a summary.

- Work in the repository at `/app` (the `parseable` crate, Rust). There is no network access.
- When you are done, the code must compile and the existing tests must still pass. Your work is graded with hidden
  tests that call the public function and types listed under **Interface** directly, on DataFusion tables they create
  themselves (the server's global state is not available to them); they compare JSON (as produced by
  `serde_json::to_value`; numbers are compared numerically) and error variants.

## Interface

A new public module `parseable::alerts::backtest` (the crate's library target is `parseable`) with:

```rust
/// Request body; deserialized from JSON (field names below).
#[derive(serde::Deserialize)]
pub struct BacktestRequest { /* fields of your choice */ }

/// Response body; serialized to JSON (field names below).
#[derive(serde::Serialize)]
pub struct BacktestReport { /* fields of your choice */ }

#[derive(Debug)]
pub enum BacktestError {
    /// The request is invalid (see "Validation").
    InvalidRequest(String),
    /// The query could not be planned or executed (for example, its dataset does not exist).
    Query(String),
}

/// Replays the alert described by `request`, reading its dataset as the table of that name in `ctx`.
pub async fn run_backtest(
    ctx: &datafusion::prelude::SessionContext,
    request: BacktestRequest,
) -> Result<BacktestReport, BacktestError>;
```

The server also exposes the capability as `POST /api/v1/alerts/backtest`: the body is a request, the reply is the
report with status 200, or status 400 for `InvalidRequest` and 500 for `Query`. It requires the same permission as
creating an alert, the caller must be allowed to query the alert's dataset, and it runs against the same query session
as the existing query endpoint. Existing alert routes keep working (`/api/v1/alerts/{alert_id}` included).

## Request (JSON)

| field | type | required | meaning |
|---|---|---|---|
| `query` | string | yes | the alert query (see "The query") |
| `thresholdConfig` | object | yes | as for alerts: `{"operator": ">", "value": 10}`; operator one of `>`, `<`, `=`, `!=`, `>=`, `<=` |
| `evalConfig` | object | yes | as for alerts: `{"rollingWindow": {"evalStart": "5m", "evalEnd": "now", "evalFrequency": 1}}` |
| `startTime`, `endTime` | string | yes | the backtest range, RFC 3339 with a timezone |
| `triggerAfter` | integer | no, default `1` | consecutive breaching evaluations needed to open an incident |
| `resolveAfter` | integer | no, default `1` | consecutive non-breaching evaluations needed to resolve it |
| `noData` | string | no, default `"ok"` | what an evaluation without data counts as: `"ok"`, `"breaching"` or `"ignore"` |
| `notificationConfig` | object | no | `{"interval": <minutes>, "times": <integer or "infinite">}`; `interval` defaults to `1`, `times` to `1` |
| `mutes` | array | no | mute windows `[{"start": <RFC 3339>, "end": <RFC 3339>}]` |

`evalStart` is the length `W` of the window each evaluation looks at: one or more `<number><unit>` parts with units
`s`, `m`, `h` or `d`, optionally separated by spaces (`90s`, `5m`, `1h 30m`). `evalEnd` must be `"now"`.
`evalFrequency` is the number of minutes `F` between evaluations.

## Validation

All of these are `InvalidRequest`:

- `startTime` or `endTime` that is not RFC 3339 with a timezone, or `endTime` not after `startTime`.
- `evalStart` that is not in the format above, or that is not a whole number of seconds greater than zero;
  `evalEnd` other than `"now"`; `evalFrequency` of `0`.
- More than 10000 evaluations (see "Evaluations").
- `triggerAfter` or `resolveAfter` of `0`; `notificationConfig.interval` of `0`; `notificationConfig.times` of `0`.
- A mute whose `start` or `end` is not RFC 3339 with a timezone, or whose `end` is not after its `start`.
- A query that reads more than one dataset, or whose result does not have exactly one aggregate column.
- A dataset without a `p_timestamp` column.

A query that cannot be planned or executed (for example, its dataset does not exist) is `Query`.

## The query

The query is SQL over exactly one dataset. Its result must have exactly one *aggregate column*: a column whose value
is an aggregate function (`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `COUNT(DISTINCT ...)`, ...), aliased or not. Every
other result column is a *group column* (from `GROUP BY`).

## Evaluations

The alert is evaluated at every instant `t` that is a whole multiple of `F` minutes since the Unix epoch (UTC) with
`startTime <= t < endTime`, in increasing order. There may be none.

The evaluation at `t` runs the query on the records with `t - W <= p_timestamp < t`: every read of the dataset by the
query (including reads in `WITH` clauses and in subqueries in `FROM`) sees only those records, in addition to the
query's own conditions (including any conditions of its own on `p_timestamp`).

Each row of the query's result is one *result*:

- `group`: an object mapping each group column's name to its value as a string (text unchanged, integers in decimal
  notation, booleans `true`/`false`), or to `null` when the value is null; `{}` for a query without group columns.
- `value`: the aggregate value as a number, whatever its numeric type (signed or unsigned integer, float, decimal),
  or `null` when it is null (for example `AVG` over no records).
- `breached`: `true` when `value` is not null and `value <operator> thresholdConfig.value` holds.

Results are ordered by their group: compare the group columns' values one column after another, in the order of the
result's columns, as strings (byte-wise); `null` comes after every non-null value.

An evaluation has **no data** when it has no result, or when every result's `value` is null. It is **breaching** when
it has data and at least one result is breached, or when it has no data and `noData` is `"breaching"`.

## Alert state, incidents

The alert starts `not-triggered`. Each evaluation, in order, updates it:

- `not-triggered`: a breaching evaluation adds one to a breach count; when the count reaches `triggerAfter` the alert
  becomes `triggered` at that evaluation and an **incident** opens. Any other evaluation resets the count to `0`.
- `triggered`: an evaluation that is not breaching adds one to a recovery count; when the count reaches
  `resolveAfter` the alert becomes `not-triggered` at that evaluation and the incident is resolved. A breaching
  evaluation resets the recovery count to `0`.
- With `noData` `"ignore"`, an evaluation without data changes neither the state nor either count. With `"ok"` it is
  a non-breaching evaluation.
- Both counts start from `0` whenever the state changes.

An incident has:

- `startedAt`: the time of the evaluation that opened it.
- `firstBreachAt`: the time of the first breaching evaluation counted towards opening it (equal to `startedAt` when
  `triggerAfter` is `1`).
- `resolvedAt`: the time of the evaluation that resolved it, or `null` if it is still open after the last evaluation.
- `durationSeconds`: `resolvedAt - startedAt` in seconds, or `null` if it is open.
- `breachedGroups`: the distinct `group`s of the breached results of the evaluations from `firstBreachAt` up to,
  but not including, `resolvedAt` (up to the last evaluation if it is open), in the result order above.
- `notifications`: see below.

## Notifications

For each incident, in time order:

- a `"triggered"` notification at `startedAt`;
- a `"repeat"` notification at a later evaluation of the incident after which the alert is still `triggered`, when
  fewer than `times` `"triggered"` and `"repeat"` notifications have been made for the incident and at least
  `interval` minutes have passed since the previous one;
- a `"resolved"` notification at `resolvedAt` (not counted in `times`).

A notification is `muted` when its time lies in a mute window (`start <= time < end`). A muted notification still
counts for `times` and `interval`.

## Response (JSON)

| field | type | meaning |
|---|---|---|
| `evaluations` | array | one object per evaluation, in order: `time`, `results` (array of `{group, value, breached}`), `noData` (boolean), `breached` (boolean: the evaluation is breaching), `state` (`"triggered"` or `"not-triggered"`: the state after the evaluation) |
| `incidents` | array | one object per incident, in order: `startedAt`, `firstBreachAt`, `resolvedAt`, `durationSeconds`, `breachedGroups`, `notifications` (array of `{time, kind, muted}`, `kind` one of `"triggered"`, `"repeat"`, `"resolved"`) |
| `summary` | object | see below |

`summary` has:

- `evaluations`, `breachedEvaluations`, `noDataEvaluations`: numbers of evaluations, of breaching evaluations, and of
  evaluations without data.
- `incidents`: number of incidents; `openIncident`: whether the last one is still open.
- `triggeredSeconds`: total time spent `triggered`: the sum of the incidents' durations, an open incident counting
  until `endTime`.
- `notificationsSent`, `notificationsMuted`: numbers of notifications that are not muted and that are muted.
- `mttr`: the time-to-recovery statistics of the resolved incidents, in the format of the existing alert MTTR
  statistics: `totalIncidents`, `meanSeconds`, `medianSeconds` (the mean of the two middle values for an even
  count), `minSeconds`, `maxSeconds`, `recoveryTimesSeconds` (the durations in the order the incidents resolved);
  all zero and an empty list when no incident was resolved.

All times in the response are RFC 3339 in UTC with `Z` and no fraction of a second (`2026-06-18T07:40:00Z`).

Existing behaviour is unchanged; the existing tests must still pass.
