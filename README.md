# Last Mile SWE

Last Mile SWE is a benchmark of 29 feature-implementation tasks. Each task asks a coding agent to add a
substantial new feature to an established open-source codebase without breaking what already works. The
tasks are written from scratch; none is derived from a merged pull request.

This repository contains the 29 tasks and the run records of seven models on them: each attempt's
trajectory, per-test results and reward.

## Contents

| Language | Tasks |
|---|--:|
| Go | 4 |
| Java | 6 |
| PHP | 4 |
| Python | 8 |
| Rust | 7 |
| **Total** | **29** |

```
tasks/
├── Go/
├── Java/
├── Php/
├── Python/
└── Rust/
    └── <task>/
        ├── task.toml
        ├── instruction.md
        ├── environment/
        ├── tests/
        ├── solution/
        └── trajectory/
```

Each language folder holds one folder per task, laid out as shown under `Rust/`.

## Task structure

Tasks use the Harbor task format:

```
task.toml         Metadata (repo, base commit, language, image, limits)
instruction.md    The prompt the agent sees
environment/      Dockerfile reproducing the task image
tests/            Verifier entry point, held-out tests, and grader config
solution/         Reference solution (held out from the agent)
```

### `task.toml`

Names the source repository and the base commit the task starts from, the programming language, and the
resource and time limits for the environment, the agent and the verifier.

### `instruction.md`

The feature request, exactly as the agent receives it. It describes the required behaviour; it does not
show the held-out tests.

### `environment/`

A `Dockerfile` that builds the task image at the base commit. Where the build needs it, the folder also
carries a git bundle of the repository so the image can be built without fetching the source.

### `tests/`

Everything the verifier uses. None of it is visible to the agent.

```
test.sh             Verifier entry point
run_script.sh       Runs the test suites inside the task image
parser.py           Turns the raw test output into per-test results
grade.py            Computes the reward from the per-test results
test_patch.diff     The held-out tests, applied after the agent finishes
fail_to_pass.json   Feature tests: fail at the base commit, pass with the feature
pass_to_pass.json   Regression tests: pass at the base commit and must keep passing
rubric.json         The reward rule and the number of feature and regression tests
```

### `solution/`

`patch.diff` is the reference implementation and `solve.sh` applies it. The reference solution passes every
feature test and every regression test.

## Scoring

Each attempt receives a reward between 0 and 1:

- **0** if any regression test fails;
- **1** if every feature test passes and no regression test fails;
- otherwise, the **fraction of feature tests passed**.

A reward of 1 is a full solve. An attempt that runs out of time is graded on the state of the code at that
moment, and counts as a failure if it does not reach 1.

## Trajectories

Every task carries the run records of the models evaluated on it, grouped by model:

```
trajectory/
└── <model>/
    └── <attempt>/
        ├── agent/
        │   ├── trajectory.json    Every step: the agent's message, its commands, and what it observed
        │   └── terminus_2.pane    Terminal log of the session
        ├── verifier/
        │   ├── reward.txt         The reward
        │   ├── reward.json        The reward, as JSON
        │   ├── grading_details.json   Feature and regression tests passed and total
        │   └── output.json        Per-test results
        ├── result.json            Outcome, timings, token counts and cost
        ├── config.json            The configuration the attempt ran with
        └── trial.log              Harness log
```

Two tasks differ slightly: for `gitblit-mirror-fetch` the per-test results file is `results.json`, and
`phpmyadmin__sql-parser-semantic-resolution-vA` has `output.json` without a separate `grading_details.json`.

Paths inside `config.json`, `result.json` and `trial.log` (for example `/workspace/tasks/…` and
`/workspace/jobs/…`) refer to locations on the machine where the attempt ran, not to locations in this
repository.

Each model made three attempts per task. All attempts used the same agent harness (Terminus 2) with a
four-hour limit per attempt and terminal recording turned off (see [Known limitations](#known-limitations)). The limit was applied by the harness at run time, and `timeout_sec` under
`[agent]` in each task's `task.toml` is set to the same four hours, so a task run from this repository uses
the limit the results were produced with.

| Model | Languages | Attempts |
|---|---|--:|
| `gpt-6.2-astra` | all five | 87 |
| `gpt-6-astra` | all five | 87 |
| `tencent-hy4` | all five | 87 |
| `claude-opus-5-5` | all five | 87 |
| `claude-fable-5-2` | all five | 87 |
| `deepseek-v4-pro` | all five | 87 |
| `gemini-4-carbon` | all five | 87 |
| **Total** | | **609** |

Models ran with their provider's default settings and no reasoning effort set, with one exception:
`claude-fable-5-2` ran at medium reasoning effort; its provider default is high.

## Running a task

With Harbor installed, the reference solution can be checked against a task with:

```bash
harbor run -p tasks/Go/gh-labelmatrix -a oracle
```

and an agent can be run on it with:

```bash
harbor run -p tasks/Go/gh-labelmatrix -a terminus-2 -m <provider>/<model> --ak record_terminal_session=false
```

The last option turns terminal recording off, as in the recorded attempts.

The first run of a task builds its image, which can take from a few minutes to over an hour depending on
the codebase.

## Instruction format

Task instructions generally follow a common structure: role and task context, a description of the
requested change, the interfaces to implement, and explicit behavioral requirements, typically numbered.

## Known limitations

### Terminal recording (agent harness)

Terminus 2, the agent harness included in Harbor, has a known, open bug in which its terminal can stall when
an agent writes a large file in a single command
([harbor-framework/harbor#2677](https://github.com/harbor-framework/harbor/issues/2677)).
After the write, the terminal stays at the `>` continuation prompt and does not recover.

The attempts in this repository were run with terminal recording turned off (the Terminus 2 setting
`record_terminal_session`), which avoids the stall. No recorded attempt ended with a stalled terminal. For
the same reason, attempts have no terminal recording file; the terminal log is in `agent/terminus_2.pane`.

With recording off, the agent types into the session's only shell, so a command that runs `exit` ends the
terminal session. An attempt that does this is graded on the work done up to that point. In these results,
any attempt that ended this way was run again, so no recorded attempt was cut short by it.

### `quickwit__es-async-search`

Two points concern this task:

- **Timing assumption in the feature tests.** Twelve of its 16 feature tests need a search that is still
  running when the first response comes back. They reach that state by giving the search a budget of one
  millisecond over an index of 5,000 documents; nothing holds the search open. An implementation that finished
  the search within that millisecond would fail those tests. This did not occur in any recorded attempt or
  with the reference solution.
- **One regression test is flaky.** `quickwit-integration-tests::tests::ingest_v1_tests::test_ingest_v1_happy_path`
  is one of the project's own integration tests. It occasionally fails with `index ... not found`, a race
  between creating an index and sending documents to it. Because any failed regression test sets the reward
  to 0, a run of this task can score 0 for this reason alone. The test passed in every recorded attempt. If
  a run scores 0 with only this test failing, run it again.

## License

Our original benchmark materials are licensed under GPL-3.0-or-later; see [`LICENSE`](LICENSE). Task
implementations and their tests use the license of the upstream project each task is built on, and
upstream code keeps its own license wherever it appears. [`PROVENANCE.md`](PROVENANCE.md) lists the
upstream project and license for every task.
