---
name: reevaluate
description: After a piece of work has a result, append the result to the step record, analyze it against the registration that was locked before the work, and propose the changes to the remaining plan - without rewording the assumptions or the expectation. Use when a step has produced its result, when an approach inside a step is abandoned, when the Stop hook reports a record without analysis, and before /ship-slice.
argument-hint: "[plan row]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# Re-evaluate after the result

`docs/rules/sequencing.md` 5.8 is the authority.

The registration of the step is locked. This skill adds three sections below it, in this
order, and changes nothing above them. The order matters: the result is written before it is
interpreted, and the plan changes only after the interpretation.

```bash
python3 tools/step_record.py status
```

## 1. Result: what was observed

Write facts only, each with evidence that a reader can open: the command and the file that
holds its output, ledger row ids, the commit, the CI run, the id of the entry in
`memory/attempts.jsonl`. Give numbers with their denominators. A value that was not measured
is `not-verified`.

No "because" in this section. The reason belongs in the analysis.

An observation that a reviewer or another agent made, and that the author did not
reproduce, is a result too. Record it with who observed it and how, so that a reader does
not take it for the author's own run.

When an approach inside the step was abandoned, add a dated entry here for that approach and
continue the step. The registration is the same for every approach of the step.

For an **exploratory** row, open the Result with one account of the whole run: what was
tried, what was seen, which assumptions did not hold and what each changed, and what this
means for the next rows. The user reads that account instead of several partial ones. A
setup row needs no `/reevaluate`; `step_record.py done` closes it (5.8).

## 2. Analysis: the result against the registration

Read the registration again before writing. Then state:

1. **The verdict**, on the line `Verdict:`. Use the table "What each outcome will mean" as it
   was written.

   | Verdict | Use when |
   | --- | --- |
   | `confirmed` | The observation is the expected outcome, within the stated tolerance |
   | `contradicted` | The observation is the outcome that the registration called contrary |
   | `undecided` | The result does not decide between the two, or it was not obtained |

2. **Whether the step still reaches the end goal**, on the line `Reaches the end goal:`.
   Write `yes` when the branch of this step still leads to the end goal, alone or through the
   rows that follow it. Write `no, because <the observation>` when the step failed in a way
   that no later row can route around: the method cannot do the job, a route was ruled out,
   or what the step was to produce cannot be produced. A `no` makes the step a **dead end**
   on both maps once the user accepts the record. The verdict and this line answer different
   questions: a contradicted result can still lead to the goal, and a confirmed one can show
   that a route ends.
3. **Each assumption**, by its number: held, did not hold, or not tested, with the
   observation that shows it. An assumption that nothing tested is `not tested`, never
   `held`.
4. **The difference** between the expected and the observed outcome, as a number where there
   is one.
5. **The published number**, when `docs/plan/prior-work.md` holds one for this step: the
   observed value beside it, with the difference in conditions.
6. **What the result does not show.**

A contradicted expectation is a result, and it is reported with the same detail as a
confirmed one. The registration itself may now look wrong, for example because an
assumption was badly stated or the expectation used the wrong unit. Then say so in the
analysis and add a dated entry under **Amendments**. Do not edit the registration; `guard_step_record.py` denies the edit,
and `tools/step_record.py check` fails in pre-commit and in CI.

## 3. Consequence for the plan

Read `docs/plan/PLAN.md` again. For each remaining step, decide whether the result leaves it
as it is, changes it, takes away its reason, or requires a new step before it. Write the outcome in the
section **Consequence for the plan** as a table:

| Plan row | Proposal | Reason, from the analysis above |
| --- | --- | --- |
| 4 | keep | … |
| 5 | change the done-condition to … | … |
| new | add before row 5: … | … |

Check the connections as well as the rows. When this step is a dead end, every remaining
row that waits for it, directly or through other rows, has lost its way to the goal; propose
for each one whether it is restarted or reached another way. When neither holds, flag the row:
state that it no longer reaches the goal, with the evidence, and leave it in the plan. The goal
is the user's, so only the user drops a row. The flag is text, and no tool reads it: a flagged row
that does not wait for the dead end may still start, so say so and ask the user whether to drop
it. Read the closed records again too. This result may show that an earlier finished step no longer leads to the
goal, or leads to it again. Then add a dated entry under that record's **Amendments** with
the line `Reaches the end goal: no, because ...` or `yes, because ...`, and name it to the
user. The last such line counts on the map.

Propose a change or a new step only when a remaining step cannot reach its done-condition
as it is written. Write each such proposal under **Proposed steps** in `PLAN.md`. Do not edit
the rows of other steps. "None: the remaining steps stand" is a valid consequence when the
reason is stated.

A follow-up that the result suggests and that no remaining step needs goes into the task
queue with `python3 tools/task_queue.py add`, not into the table above (`change-scope.md`
3.7). Examples are a further check, a second data set and a cleaner method.

## 3a. Assess the queue

Read the open items: `python3 tools/task_queue.py list --open`. For each, ask one question:
does the next step fail to reach its done-condition without it, or does it show something
broken that worked before? An item for which the answer is now yes is raised: change its
Blocks cell to the step it blocks and its status to `raised`, and name it in step 5 below.
Leave every other item as it is, and do not list it.

A verdict of `contradicted` or `undecided` usually changes the plan. When it changes
nothing, state why the plan did not depend on the outcome.

## 4. Update the two memories (6.8)

Sort what this step taught by one question: would it be true for a collaborator who clones
the repository onto another machine?

- **Yes**: add it to `memory/PROJECT.md`, in the section where it belongs — the finding with
  its verdict, the state of the method, the approach that was dropped, the convention that
  was decided, the question that opened. Each line cites this step record or an attempt id.
  This file is a deliverable of the project and is committed with the step.
- **No**: add it to the untracked file `.local/notes.md` with the date — the memory use on
  this GPU type, the behavior of a partition, a module that must be loaded first.

`memory/PROJECT.md` holds no partition, no account, no host name and no absolute path.

Some lessons are of neither kind: how a hook, a skill or a check of this repository behaved.
Such a lesson is a trap in the local plan and in the handoff (5.5). When it is a defect of
the check, it is also a proposed step.

A procedure of the step that worked and would help again (a figure, a way to split a job, a
cleaning recipe) becomes a how-to in `docs/playbook/` (6.11). Name it to the user in one
line; the user decides later whether it becomes a skill.

## 5. Stop and present

Run `python3 tools/step_record.py check`, `python3 tools/task_queue.py check` and
`/notebook`, which rebuilds the research map from the records. Then give the user the
verdict in one sentence, and one sentence on whether the step still reaches the end goal;
say "dead end" when it does not. Add the proposals, and the raised queue items with their
evidence. **Do not guess what the acceptance lets start.** Run this, and give the user what it
prints: the rows that start, the rows that stay held and why, and the rows that never waited.

```bash
python3 tools/step_record.py effect <plan row>
```

Also give the line that `python3 tools/task_queue.py summary` prints, the link or path of
the map, and everything that waits on the user, which `python3 tools/waiting.py` lists with
the age of each item, oldest first (5.8). Name the items that are older than this run, with
their age, and not only the record that this step produced.

**The row belongs to a task that the user approved.** Nothing waits for the user after one
row. Go on to `/ship-slice` whatever the verdict, and decide what the result means for the
other rows of the task: add a row, reword one that has not started, or drop one with
`python3 tools/tasks.py drop <row> --reason "<why>"`. A dead end is the one result that the
rows behind it cannot pass: drop them, or add a row that does not wait for it. Then check the
task:

- Its budget is used up: `python3 tools/tasks.py stop <task> --because budget --reason "<what was found>"`.
- Its endpoint cannot be reached: the same command with `--because endpoint`.
- Every row has a result or is dropped: `python3 tools/tasks.py end <task>`.

After a stop or an end, show the user what `python3 tools/tasks.py report <task>` prints, and
ask them with the question that `python3 tools/approve.py ask` prints (5.8).

**The row belongs to no task.** For a `contradicted` or `undecided` verdict, end the turn:
the user accepts the record, or asks for a change to the analysis or the proposals, before
the next step. A `confirmed` record goes on to `/ship-slice`, and the user accepts it with
the others at the end of the run (5.8). `python3 tools/approve.py` lists what waits, and the
question of `python3 tools/approve.py ask` asks for it. A change of the plan rows of another
task, or of rows outside the tasks, is a planning session (5.0).

## Done when

The record holds the result, the verdict, the line `Reaches the end goal:` and the
consequence for the plan, and
`python3 tools/step_record.py status` reports it as `awaiting acceptance` or `closed`. The
next step of a row outside the tasks may start before the acceptance only when the verdict is
`confirmed`; inside an approved task it starts whatever the verdict, unless the result is a
dead end (5.8).
