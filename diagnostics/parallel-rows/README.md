# Independent rows run in parallel

This folder holds the trial of the third pull request of the design in
`diagnostics/humanize-book-study/design.md`: U2 in section 2, with choices C4 to C6 at their
recommendations, and U3.3 in section 3.3. A plan states the folders that each row changes in
a Touches column. Ready rows whose folders do not overlap run at the same time, each in its
own worktree, up to a cap of three by default. A step that stops at an edge no longer stops
the run, because the agent goes on with the next ready row and asks its questions together.

## What changed in a generated project

| Part | Change |
| --- | --- |
| `docs/plan/PLAN.md` | The Steps table has a Touches column, and a paragraph says what a ready row is and what the column allows |
| `docs/plan/README.md.jinja` | The line `Rows in work at once: 3` stands under Budget, beside the limit that every row in work spends from |
| `tools/plan_steps.py` | Reads the Touches column when the plan has one. `StepRow.settled`, `waits_for` and `ready` say whether a row may start, and `shared_folders` says whether two rows change the same folder |
| `tools/step_record.py` | The class `Parallel` replaces the limit of one record in work. `new --from-plan` and `approve` refuse a row that is not ready or past the cap. They also refuse a row whose folders overlap a row in work. `check` refuses records in work that break the cap or overlap. A new command, `ready`, lists the rows in work and the rows that may start |
| `tools/report.py` | Lists rows in work in other worktrees, and names the rows that a `contradicted` or `undecided` result holds up |
| `tools/plan_map.py` | Shows each row's Touches folders, and names the steps that a waiting result holds up |
| `tools/notebook.py` | Draws rows without a blocker side by side rather than in a chain, and states the cap beside the budget |
| Rules | `sequencing.md` 5.1 allows ready rows side by side; 5.6 says that it concerns the parts of one step; 5.8 says that a waiting verdict holds up only its dependents; 5.10 adds that a stop holds up its own row and that questions are asked together. `change-scope.md` 3.3 asks for a Touches cell, and 3.4 gives each parallel row its own pull request |
| Skills and agents | `/work` gains a section on finding ready rows and starting each one; `/plan-project`, `/ship-slice` and the `plan-critic` agent cover the column and the cap. `CLAUDE.md` and `README.md` say it in two sentences |

A plan without the Touches column works as before. One record holds up the next step, and a
`contradicted` or `undecided` result holds up every later row.

## One decision that the design did not state

A parallel row works in a worktree of its own, so its record is on its own branch until the
branch is merged. A check that read only the records of the current checkout would therefore
see no other row in work, and the cap and the overlap would mean nothing. The tools read the
records in work from every worktree of the repository, with `git worktree list`. Of two
copies of one record, the one whose state is furthest on counts, because a record only moves
on.

Readiness is different. A row is ready only when the rows it waits for are settled in the
current checkout, because a later row needs their merged code as well as their verdict. And
`check`, which runs in pre-commit and CI, reads only the current checkout, so that its result
does not depend on the machine.

## The scenario

`scenario.py` copies `template/tools/` into a temporary git repository, writes an approved
plan of seven rows and a cap of two, and runs the commands that a lead session and a person
would run. Rows 3 and 4 each work in a worktree of their own. `scenario-output.txt` holds the
output of the last run.

```bash
python3 diagnostics/parallel-rows/scenario.py
```

| Case | Result |
| --- | --- |
| An exploratory row does not start while the setup rows that it waits for are open | Held |
| The two setup rows change different folders, so both are in work at once | Held |
| Each setup row closes with `done`, and no person is asked | Held |
| `ready` lists rows 3, 4, 6 and 7 as ready, and row 5 as not ready | Held |
| Row 6 is refused from the main checkout, because its folder lies inside row 3's and row 3 is in work in another worktree | Held |
| The lead starts row 4 in a second worktree beside row 3, because their folders differ | Held |
| Row 7 is refused past the cap of two rows in work | Held |
| `check` passes in each worktree and in the main checkout | Held |
| Row 5 waits for row 3's contradicted result, and not for row 4's confirmed one | Held |
| Row 7, which does not wait for row 3, starts while row 3 waits to be read | Held |
| The report lists the setup rows apart and names the row that waits for row 3 | Held |
| The same plan without the Touches column keeps one row at a time | Held |

## Tests in the template

Eleven tests were added to `template/tests/test_tools.py` and one to
`template/tests/test_hooks.py`, and three older tests now say that they cover a plan without
the column. Seven of the new tests are marked adversarial, and the new hook test also
checks a failure path. `mutate.py` removes one check at a
time from a copy of the template and runs the tests that guard it; all seven mutations were
caught, as `mutate-output.txt` shows.

```bash
uvx --with pytest python diagnostics/parallel-rows/mutate.py template <scratch folder>
```

All 342 tests of the two files pass.

## What this change does not check

- **Worktrees on another machine.** The tools see the worktrees of this machine only. A row
  in work on another machine, or in a cloud session, is not counted against the cap. `/work`
  tells the lead to record each row's branch in the plan for that reason.
- **Whether a Touches cell is complete.** No tool can tell that a row changes a folder that
  its cell leaves out. The user approves the cells with the plan, the `plan-critic` agent
  treats a missing folder as a MAJOR comment, and a parallel session is told to change only
  its own folders.
- **A start in two sessions at the same moment.** Two `new --from-plan` commands run at the
  same instant could both pass. `/work` has the lead start rows one after the other and run
  `ready` between them, which avoids this in practice.
- **Merges of `PLAN.md`.** Two parallel pull requests that change adjacent rows of the plan
  can conflict. `change-scope.md` 3.4 and `/ship-slice` tell the later one to rebase and keep
  both rows' cells; no tool does it.
- **The live layer of design section 5.2**, in which an agent runs the rows, has not run.
