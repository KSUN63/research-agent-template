---
name: register-step
description: Before the work of a step starts, write its step record - the investigation, the assumptions, the expected outcome, and what each possible outcome will mean for the plan - and stop for the user's approval. Use for an exploratory or reportable step whose plan row states no registration; a setup row has no registration, before any code, any run and any job submission; a row that states one is locked by the approval of the plan and starts with `step_record.py new <row> <name> --from-plan` instead. Also use when the user asks what a step is expected to show.
argument-hint: "[plan row]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# Register the step

`docs/rules/sequencing.md` 5.8 is the authority.

A result is read against what was expected before it existed. An expectation that is written
after the result agrees with the result every time, and so it shows nothing. This skill
writes the expectation first, for a person to examine, and the approval locks it.

**Do not write code in the code folders and do not start a run during this skill.** The step gate
denies an edit there until the record is approved.

## 1. Create the record

```bash
python3 tools/step_record.py status
python3 tools/step_record.py new <plan row> <short-name> --title "<the step in one sentence>"
```

The short name is the one that the branch of the step uses (`step/<plan row>-<short-name>`).
When another record is approved and not closed, stop. That step is closed first (5.1).
A row that holds tickets has one registration for all of them, and a ticket has none (5.12).

When the plan row already states the five parts and `--from-plan` refused it because the
approval of the plan does not cover that row, this skill is the long way round. Tell the
user that the row reads otherwise than the plan they approved, and show what changed.
`python3 tools/approve.py` lists that row, and the user's approval of it leaves the rest of
the plan as it is (5.8). This happens only for a row outside the tasks: inside a task that
the user approved, `--from-plan` locks a row as it now reads. Write a record by hand only
when the row states no registration at all.

The file has a fixed format: four header lines, and the sections Registration, Result,
Analysis, Consequence for the plan, and Amendments. Keep every heading as it is. Every
record has the same format so that a reader finds the same thing in the same place.

## 2. Fill the five parts of the registration

Write each part for a reader who has none of this conversation.

| Part | What it states | It is too weak when |
| --- | --- | --- |
| **Investigation** | What will be done, on which inputs, with which command, and what will be measured. The done-condition of the plan row is here. | A reader could not repeat it. |
| **Assumptions** | A numbered list (A1, A2, …). Each assumption states what is taken as true, where that comes from (a file, an attempt id, an entry of `docs/plan/prior-work.md` such as `P3`, or `not-verified`), and what observation would show that it is false. When the expected outcome already says what follows if the assumption fails, the line adds "covered by the expectation" and how: its failure then does not stop the step (5.10, third edge). | An assumption has no way to turn out false, or one that the work depends on is missing. |
| **Expected outcome** | The predicted result as something that can be observed: a number with its unit and tolerance, a file, a row count, an exit code. State the reason for the prediction in one sentence. | No result would contradict it (4.6). "The scorer works" is not an expectation. |
| **What each outcome will mean** | The table of three rows: as expected, contrary to the expectation, undecided. For each row, the conclusion that will be drawn and what happens to the remaining plan. | Every row leads to the same next step. Then the step decides nothing, and the plan needs a different step. |
| **Discretion** | What the agent decides alone inside this step: what may be decided, the bound on it, and what turns it into a stop (5.10). The first row states the budget, in the unit that the `Resource` column of the plan row uses; where the step spends nothing that can be measured, it states that the done-condition bounds the step. A row `Checks that change` lists, in backticks, the committed tests and other locked checks that the step will edit (`working-method.md` 4.10). | A row states no bound, or states "whatever the work needs". A decision that cannot be bounded belongs in **Open decisions**. |

State also what the step does **not** show, in the Investigation part. A step that passes on
three test systems does not show the behavior on the fourth.

A design choice is not an assumption, because no observation makes it false. "The endpoint
abstains on an empty list" is a choice. State the choices in a table in the Investigation
part, and keep the Assumptions for what could turn out to be untrue.

Take the values of thresholds and references from `docs/plan/frozen/`. A threshold that is
not frozen there is an open decision, not a number to choose now. When the plan row itself
fixes a reference that is not frozen yet, follow the plan row, and state the gap and the
open decision in the Investigation part.

## 3. Check the record against these questions

- Is there an observation that would make the expectation false? Name it.
- Does the Discretion part hold a budget row, and is every other row bounded? The tool
  checks that the row is there; whether its bound is real is read here. A step whose
  envelope is wide and whose budget is "whatever the work needs" has no stopping point.
- Which question that this step will meet is answered by the Discretion part rather than by
  the user? When the answer is "none", the part is too narrow and the work will stop to ask.
- Does an assumption repeat the expectation in other words? Then it is not an assumption.
- Did `/recall-attempts` find an attempt that already answers this? Cite its id.
- Does `docs/plan/prior-work.md` hold a published number for this? Then that number, with
  its conditions, is the expected outcome or is compared with it. When the step implements
  or compares a method and the file has no entry for it, stop: the survey belongs in a
  planning session (5.9).
- Would the user learn something from the result that the user does not know now? For a
  step that builds one unit with a known answer the honest reply is "little". Write that in
  one sentence. The record is still needed, because the step can still fail, and the
  failure is what the user would learn.

## 4. Lock the registration

Run `python3 tools/step_record.py check`.

**The row belongs to a task that the user approved.** Lock the record yourself, before any
work of the step:

```bash
python3 tools/step_record.py register <plan row>
```

The tool locks the registration as it reads, records the lock in
`docs/plan/task-log.jsonl`, and the work starts. Tell the user the expectation in one
sentence; nothing waits for an answer. The tool refuses while the task is not approved as it
now reads, is stopped or is accepted. That refusal is a stop for the user.

**The row belongs to no task.** Give the user the path of the record and the expectation in
one sentence. Show them what `python3 tools/approve.py` lists, and ask them with the question
that `python3 tools/approve.py ask` prints, word for word, in the question prompt. The hook
`record_approval.py` records the answer `Approve`. Run none of the user's terminal commands
(`step_record.py approve`, `approve.py sign`); `guard_step_record.py` denies them. When the
user asks for a change, edit the draft and present it again.

## Done when

`python3 tools/step_record.py status` reports the record as `open`.
