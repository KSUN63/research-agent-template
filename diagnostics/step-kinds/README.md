# The kind of a step sets its process

This folder holds the trial of the second pull request of the design in
`diagnostics/humanize-book-study/design.md`, section 1 (U1). The user chose option (a) of C1
on December 21, 2026: the kind is a new column beside the tier. C2 and C3 follow their
recommendations: a setup row gets a short record that the agent closes, and an exploratory
row records a false assumption and continues.

## What changed in a generated project

| Part | Change |
| --- | --- |
| `docs/plan/PLAN.md` | The Steps table has a Kind column. Row 1 (CI) is a setup row and loses its five-part registration. Row 2 is exploratory |
| `tools/plan_steps.py` | Reads the Kind column when the plan has one, and names a cell outside setup, exploratory and reportable as a problem |
| `tools/step_record.py` | `new --from-plan` writes a short record for a setup row, locked to its step, done-condition, kind and budget. A new command, `done <row>`, closes it once the Result holds a fenced code block. Every other record from a plan with kinds holds a `Kind:` line, which the registration hash covers |
| `tools/report.py` | Lists setup rows apart from the results and leaves them out of the count of result rows |
| `tools/plan_map.py` | Shows the kind in the details of a row |
| `.claude/hooks/stop_gate.py` | Does not ask for a review while every record in work belongs to a setup row |
| Rules | `change-scope.md` 3.2 has a table of the three kinds and lists as load-bearing only the checks that guard a reported result; 3.3 asks for a kind on every row; `sequencing.md` 5.2, 5.8 and 5.10 describe setup records and exploratory rows |
| Skills and agents | `/work`, `/plan-project`, `/reevaluate`, `/register-step`, `/adopt` and the `plan-critic` agent |

A plan without the Kind column works as before. Every row is treated as reportable, and a
record made from it has no `Kind:` line, so its registration hash does not change.

## The scenario

`scenario.py` copies `template/tools/` into a temporary project, writes an approved plan with
a setup row, an exploratory row and a reportable row, and runs the commands that an agent and
a person would run. `scenario-output.txt` holds the output of the last run.

```bash
python3 diagnostics/step-kinds/scenario.py
```

| Case | Result |
| --- | --- |
| A setup row gets a short, approved record without the five-part registration | Held |
| `done` refuses while the Result holds no output | Held |
| `accept` refuses a setup record | Held |
| `done` closes the record once the output is in the Result | Held |
| An agent's edit of the Done line is refused by the rule that the guard applies | Held |
| An exploratory row's record carries its kind, is locked, and passes check | Held |
| Changing the kind of an approved record breaks its lock | Held |
| Changing the setup row in the plan breaks the lock of its record | Held |
| Changing the status of the setup row keeps the lock | Held |
| The report lists the setup row apart and counts only result rows | Held |
| A Kind cell outside the three kinds is a problem of the plan | Held |
| A plan without the Kind column creates the same record as before, with no Kind line | Held |

## Tests in the template

Nine tests were added to `template/tests/test_tools.py` and one to `template/tests/test_hooks.py`.
Six of them are marked adversarial and fail on a forged or mis-kinded record. The stop-gate
test also shows that the gate blocks again once the setup record is done and no setup row is
in work. All 330 tests of the two files pass.

## What this change does not check

No tool can tell whether a row is honestly a setup row. A setup row that changes the code
that computes a reported number escapes review. The `plan-critic` agent treats such a row as
a CRITICAL comment, `/work` tells the agent to stop when it meets one, and the user approves
the kinds with the plan. Whether an exploratory row really runs to its done-condition after
a false assumption is a matter of the agent following 5.10. The small test project before
v0.1.0 checks both in practice.
