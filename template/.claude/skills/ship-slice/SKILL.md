---
name: ship-slice
description: Close a step in order - tests and battery, independent review, gap analysis, attempt entry, accepted step record, commit on its own branch by explicit path, plan updated in the same commit, pull request text. Use before committing or merging, and when deciding whether a piece of work is finished.
argument-hint: "[step-name]"
allowed-tools: Read, Write, Grep, Glob, Bash, Task
---

# Close the step

`docs/rules/sequencing.md` 5.3 is the authority and fixes the order.
`docs/rules/change-scope.md` 3.4 states what one pull request contains.

## Before anything: is this one step?

A step is one sentence with a done-condition. When the diff exceeds the limits of 3.4, or
mixes a refactoring with a behavior change, split it before closing.

```bash
git status --short
git diff --stat
```

## The order

1. **Tests and battery pass** (4.3). Run the selection that covers the change, once per
   state of the code. Write the output to a file and read the file.
   ```bash
   uv run pytest tests/test_<module>.py -q | tee .scratchpad/checks.txt
   uv run pytest tests/test_<module>.py -m adversarial -q | tee -a .scratchpad/checks.txt
   uv run python tools/baseline.py check <paths> && uv run lint-imports
   uv run python contracts/build.py --check && uv run python contracts/selftest.py
   ```
   Then run the full verify once, on the state that will be committed. It includes the CI-safe
   suite. A failure ends the closing until its cause is corrected (4.10).
   ```bash
   python3 tools/verify.py > .scratchpad/verify.txt; tail -n 1 .scratchpad/verify.txt
   ```
   For a marginal step (3.2), run it with `--fast` instead.
   The Result section of the step record cites the `RESULT` line and the recorded unit. It
   states each number that it reports in the table `### Reported values`, or the line
   `Reported values: none`, and `python3 tools/recompute.py check <row>` passes (4.4). A
   reportable row also has the numbers of a `result-verifier`.
2. **Independent review** (4.4) — `/review-component`. A marginal step has none inside a task that
   the user approved, or once the user approved that mark (3.2), and a load-bearing one has two.
   The reviewer files the review itself. A change of the work after the review needs another
   look, by a reviewer of the new state.
3. **Gap analysis** (4.5) — `/gap-analysis`. A marginal step has none.
4. **Attempt entry** (6.1) — `/record-attempt`, for the step and for each approach that was
   abandoned inside it.
5. **Step record** (5.8) — `/reevaluate`. `python3 tools/step_record.py status` reports the
   record of this step as `awaiting acceptance` or `closed`. Inside a task that the user
   approved, the record is committed whatever its verdict, and the user accepts the task at
   its endpoint. Outside the tasks, a `confirmed` record is committed before the user accepts
   it, and a `contradicted` or `undecided` one waits for the acceptance first.
6. **Commit on its own branch**, staging only the files of this step, by explicit path. The
   step record is one of them:
   ```bash
   git switch -c step/<plan row>-<short-name>
   git add -- <path> <path>
   git commit -m "<type>(<scope>): <summary>"
   ```
   A parallel row (5.1) already has its branch in its own worktree, so commit there and skip
   `git switch`. Its pull request holds only the folders of its Touches cell, its own step
   record, its handoff note and its own cells of the plan (`change-scope.md` 3.4). When all is
   committed, `python3 tools/tickets.py end <row>` closes the ticket (5.12). It runs the verify command
   again, on the commit: with `--fast` for a marginal ticket, and in full for any other. It also
   compares the committed work with the review record of item 2. A ticket
   inside a row, such as 3.1, does items 1, 2 and 4, commits and ends; the other items are for the
   agent that closes the row.
   `git add -A`, `git add .` and `git commit -a` are denied in `.claude/settings.json`.
7. **Update the plan in the same commit** — the status of the row, the branch. Change only
   this row's cells. When another row's pull request changed `PLAN.md` first, rebase onto it
   and keep the cells of both rows.
8. **Write the pull request text** from `.github/pull_request_template.md`. The section
   "Not done, not run" is required.

## What is committed as what

Only what works is committed as working. Code that passed its tests and has not run against
real inputs ends its commit message with `Not run: <what>`. Code that does not work stays
uncommitted, and its attempt entry is committed.

## Pushing

The repository's own rules decide. Where pushing is reserved to the user, the step ends at a
committed branch and the pull request text. When PR tooling is absent, push the branch,
record the compare URL in the global plan, and state so. Never improvise credentials.

## Checklist

- [ ] One sentence, one done-condition, one concern, within the size limits of 3.4
- [ ] Importance stated as in the plan row; tests of 3.5 for this kind of change are in the diff
- [ ] Contract complete, `build.py --check` and `selftest.py` pass
- [ ] Each check has an input for which it fails
- [ ] The full `tools/verify.py`, or `--fast` for a marginal step, ends with `RESULT  PASS`; no locked check changed without an agreement
- [ ] `python3 tools/review.py status` names a review that a reviewer filed for the present state; CRITICALs fixed, MAJORs answered in writing below the reviewer's text (not for a marginal step)
- [ ] `python3 tools/recompute.py check <row>` passes: each reported number is printed by its command, and a reportable row has the number of a `result-verifier` (not for a setup row)
- [ ] Gap analysis written, with denominators (not for a marginal step)
- [ ] Attempt entries recorded, failed approaches included
- [ ] Step record analyzed: the registration is unchanged, and the analysis is accepted or waits for the acceptance of its task
- [ ] `memory/PROJECT.md` updated and staged; machine details are in `.local/notes.md` only
- [ ] Staged by explicit path; plan updated in the same commit
- [ ] A parallel row changed only the folders of its Touches cell
- [ ] Every dropped row and every file outside the folders of the task has its entry in `docs/plan/task-log.jsonl`, and that file is staged
- [ ] No frozen value changed, or the decision log has the entry, and `tools/tasks.py note` recorded the reason inside an approved task that names the file, or the user approved the change
- [ ] No data file, no run output
