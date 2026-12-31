# Step records

One file per step of `PLAN.md`, named `<plan row>-<short-name>.md`. `docs/rules/sequencing.md`
5.8 states the rule, and `tools/step_record.py` creates and checks the files.

Every record has the same format, so that a reader finds the same thing in the same place.

| Section | Written | By | Changes afterwards |
| --- | --- | --- | --- |
| Header: `Status`, `Approved by`, `Registered`, `Plan reviewed by` | At the lock and at acceptance | The tools: `new --from-plan` and `register` record the lock, and the user's approval or acceptance sets the rest | No |
| **Registration**: Investigation, Assumptions, Expected outcome, What each outcome will mean, Discretion | Before the work | Copied from the approved plan row by `new --from-plan`, or written by the agent with `/register-step` | No, once locked |
| **Result** | After the work | The agent, `/reevaluate` | Until the record is closed |
| **Analysis**, with `Verdict: confirmed`, `contradicted` or `undecided`, and `Reaches the end goal: yes` or `no, because ...` | After the result | The agent, `/reevaluate` | Until the record is closed |
| **Consequence for the plan** | After the analysis | The agent, `/reevaluate` | Until the record is closed |
| **Amendments** | When a correction is needed | Anyone, with a date | Additions only |

## The states of a record

| State | Meaning | What moves it on |
| --- | --- | --- |
| `draft` | The registration is being written | Inside a task that the user approved, `python3 tools/step_record.py register <row>`, which the agent runs and which locks the registration before the work (5.8). For a row outside the tasks, the user's approval, for which `python3 tools/approve.py` lists the record. A record created with `new <row> <name> --from-plan` skips this state, because the approved task or plan row already locks it |
| `open` | Approved and locked; the work may run | The result is written |
| `awaiting analysis` | A result exists | The verdict and the consequence for the plan are written |
| `awaiting acceptance` | The analysis and the proposals are complete | The user's acceptance of the task at its endpoint, which closes every record of the task that has a result. For a row outside the tasks, the user's acceptance of the one record. `python3 tools/approve.py` lists both |
| `closed` | The user accepted it, with its task or on its own | — |

## The record of a setup row

A setup row (`docs/rules/change-scope.md` 3.2) has a short record. Its header adds the lines
`Kind: setup` and `Done`, and its registration holds only the done-condition and the budget
of the plan row, locked to those cells. It has three states: `open` while the work runs,
`closed` once `python3 tools/step_record.py done <row>` has set the line `Done`, and `draft`
only if it was not made from the plan. `done` refuses until the Result holds the output of
the done-condition command in a code block. A setup record states no verdict and is never
accepted, and `guard_step_record.py` denies an edit that writes `Done` by hand.

The record of an exploratory or reportable row made from a plan that has a Kind column holds
the line `Kind:` too. The line is part of what the approval locks, so a row cannot be moved
to a lighter kind after its approval.

A record that is `open` or `awaiting analysis` is a row in work. In a plan whose Steps table
has a Touches column, several rows may be in work at once, up to the cap of
`docs/plan/README.md`, when their folders do not overlap (5.1). In a plan without the
column, one record at a time is in work. A record in `awaiting acceptance` whose verdict is
`confirmed` holds up no row, and the user reads those acceptances together at the end of the
run. A verdict of `contradicted` or `undecided` holds up the rows that list its row under
`Blocked by`, because the result may move them (5.8). In a plan without the column it holds
up every later row. Inside a task that the user approved, the rows of the same task start
whatever the verdict, unless the result is a dead end. A row of another task starts after a
`confirmed` result and otherwise waits until the user has accepted the task.

The line `Reaches the end goal:` says whether the branch of the step still leads to the end
goal. A `no` in a record that a person accepted makes the step a **dead end** on the plan map
and the research map, whatever its verdict. A later result can change the answer through a
dated entry under **Amendments** that repeats the line; the last answer counts.
The acceptance notes a record that does not say, and the plan map lists such steps as not
re-evaluated.

The **Discretion** part states what the agent decides alone inside the step, the bound on
each decision, and what turns it into a stop (`docs/rules/sequencing.md` 5.10). Its first
row states the budget, and `approve` and `check` both refuse a record without one. The
approval therefore covers the envelope as well as the expectation, so that inside the
envelope the agent records its decisions instead of asking. They are read at the acceptance.

A row `Checks that change` lists, in backticks, the committed tests and other checks that the
step may edit. Without it they stay locked while the step is in work
(`docs/rules/working-method.md` 4.10).

## Commands

```bash
python3 tools/step_record.py new 3 scorer-baseline --title "The scorer reproduces table 2"
python3 tools/step_record.py status
python3 tools/step_record.py ready           # the rows in work and the rows that may start
python3 tools/step_record.py done 1           # the agent closes a setup row's record
python3 tools/step_record.py check            # the format and the locks
```
