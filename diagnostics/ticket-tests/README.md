# Where the time of the ticket tests goes

`diagnostics/ci-time/` found that the test suite of a generated project sets the length of the
CI run, and gave that suite several worker processes. This folder looks inside the suite. The
tests of the ticket tool are 171 of its 790 tests and about 60 percent of its work, and the
time is spread over many of them, so there is no single slow test to repair.

| Script | What it does |
| --- | --- |
| `profile_tests.py` | A pytest plugin that sorts the time by the processes that the tests start. `profile_before.txt` and `profile_after.txt` hold the same 29 ticket tests in both versions. |
| `compare.py` | It runs the same tests in two generated projects, in turns. Its output is `compare.txt`. |
| `time_commands.py` | It times single commands of the ticket tool in two projects, in turns. Its output is `commands.txt`. |
| `break_the_tool.py` | It breaks the ticket tool on purpose and shows which tests notice. Its output is `broken.txt`. |
| `parts.py` | It shows which tests each job of this repository's CI runs, and fails when a test runs in no job or in two. |

The old version is `dev` at `6b66af4`, before the Python 3.9 fix (#53) was merged, and the new
version is that commit with this change. The figures come from a machine with twelve cores that
other work was using too. For that reason they include the number of git processes, which
hardly depends on the load.

## What the time went into

| Finding | What it cost |
| --- | --- |
| Each test built the same repository from nothing: a copy of the tools, one start of Python and five git commands | 122 ms for each of the 171 tests, against 24 ms for a copy |
| `tickets.py next` asked git for the list of worktrees once for each question about each row | 19 git processes in a plan of five rows and 205 ms, against 2 and 68 ms now |
| Each command of `tickets.py` asked git which checkout is the main one | one call of git for each command |
| After each commit, git started a second process that looks whether its store needs packing | 5 of the 18 ms of a commit, timed on its own |
| The workflow ran the tests marked `adversarial` inside the whole suite, and then again as a step of their own | 507 of the 790 tests ran twice in CI, in `tools/verify.py` and in `tools/local_ci.py` |

The rest is Python starting and loading the tool, about 45 ms for each command, and the work
that the commands exist to do.

## The change

- **The tool.** One reading of the step records keeps the list of worktrees. `start` makes a
  new reading for each row, so a row that started a moment ago is seen, and a test holds that.
  A checkout whose `.git` is a folder is the main one, which the hooks of the template already
  read in the same way. An agent that calls `next` in each turn waits less too.
- **The tests.** A worker process builds the repository once, and each test works on a copy.
  Every test still runs the real commands as separate processes, as an agent does.
- **The workflow.** The second test step now counts the adversarial tests instead of running
  them. pytest exits with 5 when it finds none, so a project whose battery is gone still fails.
  The first step is as it was, so one run still shows every test that fails.
- **This repository's own CI.** The slowest job held one test that runs the full `verify` three
  times: on broken code, on the corrected code, and after the merge. It is now two tests in two
  jobs, and each test of `test_generate.py` runs in exactly one job.

## What it saves on one machine

| Measured in turns | Old | New |
| --- | --- | --- |
| the full `tools/verify.py`, all 25 checks, two rounds | 62.4 and 66.0 s | 36.7 and 36.2 s |
| 29 of the ticket tests, one after another, two rounds | 24.8 and 25.1 s | 19.6 and 19.9 s |
| git processes in those 29 tests | 1,524 and 1,532 | 925 |
| the whole suite, one test after another, one round | 241.4 s | 184.4 s |
| git processes in the whole suite | 10,155 | 6,702 |

The old suite holds 790 tests. The new one held 792 when the whole suite and `verify` were
timed, and one more test came after that. With the tests of #53 it holds 832, and `verify`
passes all 25 checks on it. The ticket tests also pass with the tools started under the Python
3.9.6 of macOS.

## What it saves in CI

| Job | `dev`, run 52881949102 | `dev`, run 52881997349 | This change, run 52883476067 |
| --- | --- | --- | --- |
| `tests (ticket)`, now two jobs | 390 s | 492 s | 212 s and 108 s |
| `tests (rest)` | 251 s | 385 s | 257 s |
| `tests (projects)` | 301 s | 301 s | 329 s |
| the whole run | 409 s | 510 s | 361 s |

The gain is in the ticket jobs. Their test runs the full `verify` three times, which took 384 and
486 s before and takes 292 s now, on two machines at once. The two other jobs did not become
faster than in the quicker run of `dev`. Each job runs on a machine of its own, and these differ
in speed by a third or more, so one run cannot show a small gain. A smaller gain than on the
machine above is likely, because Linux starts a git process faster than macOS does. That was
not measured on its own.

After that change `tests (projects)` was the slowest job. It tested three generated projects one
after another, and the one whose suite keeps a single process took about half of its time.

## The jobs split again (task 4.7)

The single-process project now has a job of its own. Two tests of about 70 s each filled most
of `rest`, so one of them moved to the job of the refused ticket, now `failing checks`. The first
two columns give the lowest and highest time of the five runs 52883476067, 52884444768,
52885334498, 52886289985 and 52895330109. The last two describe run 52904140341.

| Job before | Five runs before | Job now | One run after |
| --- | --- | --- | --- |
| `projects` | 283 to 403 s | `project in one process` | 180 s |
| | | `other projects` | 134 s |
| `ticket ended` | 145 to 212 s | `ticket ended` | 217 s |
| `ticket refused` | 80 to 110 s | `failing checks` | 188 s |
| `rest` | 173 to 257 s | `rest` | 101 s |
| the whole run | 309 to 422 s | the whole run | 234 s |

The two slowest single tests, the end of a ticket and the single-process project, now have a job
each. Another split of the jobs would therefore not shorten the wait. That needs a shorter test.

## Whether the tests still notice what they should

`break_the_tool.py` breaks the ticket tool in six ways, runs the ticket tests on each, and
restores it. Its output is `broken.txt`. Each defect is noticed, and no test had changed the
repository that all of them copy.

In the first run one defect passed every test: a linked worktree that is taken for the main
checkout, so that a command there reads the plan as it was when the row started. The older
tests did not notice it either. The new test changes the plan of the lead after the start and
runs `next` in the worktree.

## What was tried and dropped

- **Running the tool inside the test process** would save the start of Python for each command,
  which is most of what is left. The tests would then no longer run the command as an agent
  does, with its own arguments, working folder and exit code, so they stay as they are.
- **Compiled files in the copied repository** would save about 11 ms for the first command of
  each test, which is between one and two percent of the time of a test.
- **Two disjoint test steps**, one without and one with the adversarial tests, would run each
  test once as well. A CI service stops at the first step that fails, so a failure in the first
  half would hide those of the second.

## Three measurements that misled

- `PYTHONDONTWRITEBYTECODE=1` was set in the shell of the first profile. Python then compiles
  every tool again in each command, which GitHub does not do. `compare.py` removes the setting.
- With eight workers the same version took 25 s in one run and 42 s in another, because other
  work was running. The figures above for the tests come from one process at a time.
- Even then one pair of runs is not enough. The same 29 tests fell from 27.9 to 18.7 s in one
  pair, and in another the new version came out slower, together with commands that this
  change does not touch. The two rounds in the table were taken when the machine was quieter,
  and they agree within 0.3 s. The whole suite was timed once, so its figure is less certain.
