# Where the minutes of CI go

Seven recent runs of this repository's CI took between 9 and 33 minutes, with a median of
16. The three test jobs run at the same time, so the wall clock is the slowest of them. This
folder holds the measurements that found the cause and the change that followed.

## What the clock showed, before the change

One run, 52461182370, by job:

| Job | Took | What it runs |
| --- | --- | --- |
| `tests (ticket)` | 18.3 min | one test, which runs a generated project's whole `verify` twice |
| `tests (projects)` | 10.5 min | three generated projects, one per language version, one after another |
| `tests (rest)` | 9.0 min | every other test of `tests/test_generate.py` |

Inside `tests (rest)` of a later run, two tests took 359.87 s and 348.51 s of the job's
732.77 s. Both generate a project and run its checks. The pattern repeats in every job: the
time is spent inside the generated project, not in the template's own code.

## Where the time goes inside a generated project

`time_checks.py` generates one project and times the checks that its CI workflow runs. The
recorded run is `before.txt`, taken on a ten-core machine with an earlier form of the
script, which also timed `ruff`, `mypy` and `verify.py --fast` on their own:

| Check | Took |
| --- | --- |
| the test suite, 788 tests, one after another | 217.7 s |
| `mypy` | 2.0 s |
| `copier copy` | 1.5 s |
| `pre-commit run --all-files` | 1.3 s |
| everything else together | 3.3 s |

The suite is 96 percent of the 226 seconds. No other check is worth touching.

## The change

The suite now runs with `-n auto`, one worker per core. `after.txt` holds a run of
`time_checks.py` that times the suite both ways in one go on a ten-core machine:

| Run | Took |
| --- | --- |
| the suite, test after test | 254.1 s |
| the same suite, one worker per core | 47.0 s |
| `tools/verify.py` of the project, every check, without the flag | 7 min 21 s |
| `tools/verify.py` of the project, every check, with the flag | 1 min 32 s |

The last two lines are the figure that matters, because the job that decides the wall clock
runs `verify` twice. All 25 checks passed in both runs.

Two smaller things went with it:

- `tests/subset_count.py` printed `selected 0 of 0 collected tests` under `-n`, because each
  worker collects and counts the suite while the process that prints the summary has none of
  its own. The worker now hands its counts over at the end of its session. The test
  `test_the_counts_of_the_subset_hold_when_workers_split_the_run` was seen to fail against
  the old plugin and to pass against the new one, as rule 4.6 asks.
- A new push to a pull request now stops the run of the push before it. Pushes to `dev` and
  `main` keep a run each, so a merge never cancels the run of the merge before it.

## What the trial caught

The first run of the changed template failed three checks. The new test had written
`pytest.importorskip("xdist")`, and the project's own rule check refused it:
`skipped-test: 1, baseline 0`, "pytest.importorskip hides a test that does not run". The rule
is right, because a test that skips itself is a test that never ran. The package is a
declared dependency of every generated project, so the test now uses it outright and fails if
it is absent. `after.txt` is the run after that repair, where every check passes.

## What was tried and dropped

`--dist loadfile` keeps every test of one file in one worker, which would protect a suite
whose tests share state within a file. It had not finished the suite after six minutes,
against 44 seconds for the default split, because one file holds a large share of the tests.
The default split stands, and `sequencing.md` 5.2 says what to do when two tests cannot run
at the same time.

A new key for the package cache was tried and dropped as well. `setup-uv` warns on every run
that the key of this repository never changes, because there is no `uv.lock` here. The
warning is true and costs almost nothing. On the ten-core machine an environment built from
an empty cache took 2.2 s, the next one with the same cache took 0.1 s, and one built after
the prune took 1.4 s. `setup-uv` prunes the cache before it saves it, which cut 127 MB to
1 MB, so a new key would not have kept the downloaded packages in any case.

## What this does not fix

- Each heavy test still generates a project and builds an environment of its own. A shared
  environment would save more, and would need the tests to stop assuming a fresh folder.
- The job `tests (rest)` runs its two long tests one after another. Running the outer file
  with two workers would overlap them, at the cost of running eight processes on a four-core
  runner. It is worth measuring once the figures from the change itself are in.
