# Notebook entry: <step number> <step title>

<!--
Draft of docs/templates/notebook-entry.md (plan step C1), second version. The first version
was tried by two agents on three closed step records on 2026-12-01; their reports are in
diagnostics/notebook-examples/README.md.

One entry per step of the plan, written when the step record is closed. The step record is
the contract: what was expected, locked before the work, and the verdict. The notebook entry
is the lab record around it: what was run, on which code and data, what came out, what else
was found on the way, and what it means for the end goal.

Blocks between <!-- generated:NAME --> and <!-- /generated --> are written by
`notebook.py skeleton` and kept current by `notebook.py refresh`. They are never edited by
hand, and `notebook.py check` fails when one differs from its source. The agent writes
everything else, in plain English, following .claude/rules/writing-style.md sections 1 to 5.
A notebook entry is not a shared report, so the four-part structure of section 7 of that
rule does not apply; the entry starts with its summary and the end goal instead.
-->

## Summary (agent)

Three to five sentences: the question of the step, what was done, the verdict with its main
number, and what the result means for the end goal. A reader who stops here knows the outcome.

## 1. Header (generated)

The header gives the end goal at the commit that closed the record, the plan row, the
record's path and first commit, and its state. It names who approved and who accepted the
record, with their dates, and gives the registration hash and the closing commit as the code
version. It ends with the data files that the record names, with their SHA-256, and the
verdict.

## 2. Question and expectation (generated)

The expected outcome and the table of what each outcome will mean, quoted word for word from
the locked registration, with a pointer to the full registration and its hash.

## 3. Method as run (agent)

- The commands in the order they ran, in code blocks. A command that no file records is
  rebuilt from the record and marked as rebuilt.
- The job scripts, where a scheduler was used; "no jobs" otherwise.
- The parameters that mattered, with the frozen values they came from.
- Each departure from the registration, labeled **Deviation:**, with the reason and what it
  may change. Each amendment of the record that changes the method is a deviation; an
  amendment that only adds open items is not.

## 4. Results (agent)

- Tables and figures. Each number cites its ledger row as `[run ROW_ID]`, a log path, or the
  command that prints it. `check` fails on a `[run …]` that is not in the ledger.
- A number derived from cited numbers shows its formula.
- A number that nothing produces is written `not-verified`.
- A failed run, a crash or a value that cannot be interpreted is reported like any other
  result.

## 5. Analysis (verdict and assumption table generated, the rest agent)

- Generated: the verdict, and the assumption table of the record's analysis (each assumption
  as held, not held or not tested, with its observation), so locked wording is never retyped.
- The reason for the verdict, in one or two sentences.
- Any assumption whose state needs more than the table says.
- What the result does not show.

## 6. Exploratory analyses (agent)

Everything that the registration did not name: extra runs, review findings, mutation tests,
checks added on the way. Each item starts with "Exploratory:" and says whether it changed
the method (then it is also a deviation in section 3) or only added information. An
exploratory finding may lead to a proposed step; it is not a result of this step.

## 7. Consequence for the plan (quoted from the record, then agent)

- The consequence as the record states it, quoted.
- The status of each proposal: proposed, accepted or declined, with where that is recorded.
- The re-evaluation against the end goal: closer, further or no change, and why.

## 8. Open questions (agent)

Each question with what would answer it.

## Length

The generated blocks are about 600 to 1,000 words. The agent's text aims at 1,000 to 2,000
words; long run histories go into one table rather than prose. A step with many runs or
versions may need more, and that is acceptable when the summary and the analysis stay short.
