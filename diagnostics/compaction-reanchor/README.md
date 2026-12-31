# Re-anchoring a session after a compaction

This folder holds the trial of choice C9 in `diagnostics/humanize-book-study/design.md`
section 3.2, which the user approved on December 21, 2026. Claude Code runs the
SessionStart hook with the source `compact` after it compacts a conversation, and it adds
the hook's output to the context, up to 10,000 characters
(https://code.claude.com/docs/en/hooks.md). The generated project's
`.claude/hooks/session_start.py` now uses that event.

## What the hook does

| Event | What the hook adds |
| --- | --- |
| `startup`, `resume` or `clear` | The usual summary of the project, as before |
| `compact`, and no step record is in work | The usual summary, and nothing more |
| `compact`, the first in this session for a record in work | The summary, then the record's registration, the five most recent attempts that did not work, and the open decisions of `docs/plan/PLAN.md` |
| `compact`, the second or a later one in this session for the same record | The same text, followed by the statement that the session finishes its edit, writes `docs/plan/handoff.md` and ends the turn, with the line to give the user |

A record is in work when `StepRecords.in_work()` lists it. A record without registration
parts, such as the short record that a setup row may get, is shown by its title and the
**Done when** cell of its plan row, which `tools/plan_steps.py` reads. The open decisions are
the rows under **Open decisions** whose **Answer** cell is empty, `—`, `TODO` or `open`.

The count lives in `.local/compactions.json`, which git ignores. It is keyed by the session
id and the record's file name, so a fresh session that continues the step starts again at
one. Without that key, the fresh session would be told to hand off at its first compaction.
The file keeps the 50 most recent keys.

The added text stays under 9,500 characters. The registration gets at most 4,500 characters,
split between the records in work, the attempts 1,500 and the decisions 1,200. The usual
summary gets what is left. Any text that is cut ends with a line that gives the number of
characters cut and the file that holds them, so nothing is cut without notice. The startup
summary used to be cut at 9,000 characters without a note, and it now gets the same line.

## The scenario

`scenario.py` generates a project from the working tree with copier, puts it in the
implementation phase with step record 2 approved and open, two attempts that did not work
and one open decision, and runs the hook four times.

```bash
python3 diagnostics/compaction-reanchor/scenario.py <output-folder>
```

The run on December 21, 2026 printed the following. A startup added 2,266 characters and
nothing about a compaction. The first compaction added 4,094 characters in all; the part
after the usual summary was this:

```text
The conversation was compacted (compaction 1 of this session while
docs/plan/steps/02-first-unit.md is in work). The registration, the recent attempts that did
not work and the open decisions follow from the files, because a summary of the
conversation can drop them. An approach that is rejected during the step is recorded with
/record-attempt when it is rejected (memory-and-data.md 6.1).

Registration of docs/plan/steps/02-first-unit.md (Step 2: One unit runs from input to ledger row):

### Investigation

Run the method on the 12 inputs of the shipped test set and record one ledger row per input.

### Assumptions

A1. The reference values use the units that the frozen config states.

### Expected outcome

At least 10 of 12 inputs end within the tolerance of the frozen config.

### What each outcome will mean
(the table of three outcomes)

### Discretion
(the table with the budget row, 2 CPU hours)

The most recent attempts that did not work, from memory/attempts.jsonl:
- a-001 [failed] Run the method with the default settings on all 12 inputs Lesson: The default step size diverges on 3 of 12 inputs; start from a smaller step.
- a-002 [abandoned] Reuse the cached intermediate files from the earlier run Lesson: The cache was written by an older version of the code; rebuild it.

Open decisions under **Open decisions** in docs/plan/PLAN.md:
- May row 2 drop the 2 inputs that the reference set marks uncertain? (blocks step 2; needed by Row 3)
```

The second compaction in the same session added 4,503 characters. It held the same text with
"compaction 2", and it ended with this paragraph:

```text
This is compaction 2 of this session in the same step record. Under memory-and-data.md
6.10, a session that is compacted a second time in one step finishes the edit in progress,
writes docs/plan/handoff.md as 6.10 describes, and ends the turn. Its last message tells the
user in one line: "This session was compacted 2 times in step 2, so a fresh session should
continue the step from docs/plan/handoff.md."
```

The first compaction of a fresh session added the text of the first compaction again,
without the handoff, and `.local/compactions.json` then held
`{"session-1 02-first-unit.md": 2, "session-2 02-first-unit.md": 1}`.

## The tests, and that each can fail

The template's `tests/test_hooks.py` gained six tests at its end. The first checks that the
first compaction adds the registration, an attempt and the unanswered decision, and that it
counts one. The second checks that the second compaction ends with the handoff and that a
fresh session does not. The third checks that a startup, resume or clear adds nothing and
writes no count. They also check that a compaction
with no record in work adds nothing, that a long registration and 40 long attempts stay
under 10,000 characters with the cut named, and that a record without a registration shows
its done-condition.

`mutations.py` copies `template/` once per mutation, breaks the hook in one way and runs the
six tests. On December 21, 2026 the unchanged copy passed all six, and each of the ten
mutations made at least one test fail:

| Mutation | Tests that failed |
| --- | --- |
| The compact branch is never taken | first, second, long registration, no registration |
| Every source counts as a compaction | startup adds nothing |
| A record that is not in work counts | no record in work |
| The handoff never comes | second, long registration |
| The handoff comes at the first compaction | first, second |
| The count ignores the session | first, second |
| The registration is not cut | long registration |
| A cut is not named | long registration |
| Open decisions are left out | first |
| A record without a registration shows nothing of its plan row | no registration |

```bash
python3 diagnostics/compaction-reanchor/mutations.py <output-folder>
```

## What this does not settle

- That the agent stops after the second compaction is not enforced. The hook states it, and
  the agent acts on it. No live session has been compacted twice with this hook yet; the
  trial project of design section 5.2 is the first place to see it.
- The Stop gate blocks once per state while the code folders hold changes without a review
  record. A session that hands off in the middle of a step will usually meet that block once
  before the turn ends. The handoff names the uncommitted files, and the second stop passes.
  Whether the Stop gate should allow a turn that ends with a fresh handoff is a question for
  the pull request that changes the stop gates, which this one does not touch.
- With parallel rows, more than one record may be in work. The hook cannot tell which record
  the session works on, so it restores all of them and counts each.
