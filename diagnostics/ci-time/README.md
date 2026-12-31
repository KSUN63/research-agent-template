# Where the minutes of CI go

Seven recent runs of this repository's CI took between 9 and 33 minutes, with a median of
16. The three test jobs run at the same time, so the wall clock is the slowest of them. This
folder holds the measurements that found the cause and the change that followed.

## Where the time goes inside a generated project

Every job generates a project and runs its checks. `time_checks.py` does the same once and
times each check. The recorded run is `before.txt`, taken on a machine with twelve cores and
an earlier form of the script, which also timed `ruff`, `mypy` and `verify.py --fast` alone.
The first version of this record, and the text of #51, said ten cores, which was wrong.

| Check | Took |
| --- | --- |
| the test suite, 788 tests, one after another | 217.7 s |
| `mypy` | 2.0 s |
| `copier copy` | 1.5 s |
| `pre-commit run --all-files` | 1.3 s |
| everything else together | 3.3 s |

The suite is 96 percent of the 226 seconds, so it is the only check worth making faster.

## The change

The suite runs with `-n auto --maxprocesses 8`, which starts one worker process per core and
at most eight. The figures come from the same machine. `after.txt` holds the first
two lines, and the other three were timed on their own:

| Run | Took |
| --- | --- |
| the suite, test after test | 254.1 s |
| the suite with `-n auto`, twelve workers | 47.0 s |
| the suite with the limit, eight workers | 36.6 s |
| `tools/verify.py`, all 25 checks, without workers | 7 min 21 s |
| `tools/verify.py`, all 25 checks, with the limit | 1 min 16 s |

Each figure is one run, so the difference between eight and twelve workers may be chance. There
is no sign that the limit costs time on this machine. The limit is there because `verify` runs
on the machine where the work happens, and one worker per core would take the whole of a
cluster node that other people share.

## What CI showed

| Job | Before, run 52837077320 | First version, run 52844687088 | Final version, run 52847266721 |
| --- | --- | --- | --- |
| `tests (ticket)` | 16 min 30 s | 5 min 59 s | 8 min 25 s |
| `tests (rest)` | 12 min 32 s | 6 min 25 s | 5 min 14 s |
| `tests (projects)` | 7 min 39 s | 8 min 2 s | 4 min 53 s |
| the whole run | 16 min 47 s | 8 min 24 s | 8 min 44 s |

`tests (projects)` did not become faster in the first version. It runs a list of commands in
`tests/test_generate.py` and not the workflow of the project, and that list still ran the
suite in one process. In the final version two of its three projects use the workers. The
third keeps one process, because that is what a person who types `pytest` gets. The ticket
job ran the same commands in both versions, and it took 350 s in one run and 495 s in the
other. The probable cause is that GitHub's machines differ in speed.

## The two plugins that count or hold tests

- `subset_count.py` printed `selected 0 of 0 collected tests` with workers. Each worker
  collects and counts the suite, and the process that prints the summary has no count of its
  own. The worker now hands its counts over at the end of its session. The new test failed on
  the old plugin and passes on the new one, as rule 4.6 asks.
- `known_failures.py` needed no change. `known_failures_probe.py` runs five cases and the
  option `--known-failures-out` with and without workers, and `known-failures.txt` shows the
  same answer each way. One case is a listed test that is gone, where the error is raised
  inside a worker and the run still ends with exit code 4. The test of the plugin now runs
  both ways, and its new variant failed on a plugin that ignores the list inside workers.

## What the trial caught

The first run of the changed template failed three checks. The new test had written
`pytest.importorskip("xdist")`, and the project's own rule check refused it:
`skipped-test: 1, baseline 0`, "pytest.importorskip hides a test that does not run". The rule
is right, because a test that skips itself is a test that never ran. The package is a
declared dependency of every generated project, so the test now uses it outright and fails if
it is absent. `after.txt` is the run after that repair, where every check passes.

## What was tried and dropped

`--dist loadfile` keeps every test of one file in one worker, which would protect a suite
whose tests share state within a file. It took 2 min 38 s with twelve workers, against 47 s for
the default split, because `test_tools.py` alone holds 317 of the 789 tests. The default split
stands, and `sequencing.md` 5.2 says what to do when two tests cannot run at the same time.

A new key for the package cache was dropped as well. `setup-uv` warns on every run that the
key of this repository never changes, because there is no `uv.lock` here. The warning is true
and costs almost nothing. On the same machine an environment built from an empty cache
took 2.2 s, the next one with the same cache took 0.1 s, and one built after the prune took
1.4 s. `setup-uv` prunes the cache before it saves it, which cut 127 MB to 1 MB, so a new key
would not have kept the downloaded packages in any case.

## Two smaller changes

- A new push to a pull request now stops the run of the push before it. Pushes to `dev` and
  `main` keep a run each, so a merge never cancels the run of the merge before it.
- The README, the CI page and the adopt skill of a generated project give the command that CI
  runs. The adopt skill proves its first row with that command, so a folder whose tests cannot
  run at the same time shows it there and not on the first push.

## What this does not fix

`tests (ticket)` was one test that ran the full `verify` three times, and `tests (rest)` holds
two tests of more than two minutes each. The next saving had to come from the suite of a
generated project itself. `diagnostics/ticket-tests/` measures which of its tests are the slow
ones, and holds the change that followed.
