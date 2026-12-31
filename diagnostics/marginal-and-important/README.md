# What a marginal and an important ticket have to pass

Task 3.4 of `plan.md`, 2026-12-28. A marginal ticket ends on the fast check without a review, and
the agent may merge it, once the user has approved the breakdown that marks it. An important ticket
needs the full check, its chain to the goal and a review of its committed work.

## The design, and why

| Question | Decision | Reason |
| --- | --- | --- |
| What is an approved breakdown? | A line in the head of the lead's `docs/plan/PLAN.md`: the row, a name, a date and a hash. `step_record.py approve plan` writes one for each row that holds marginal work at that time, and `step_record.py approve breakdown --row <n> --by "<name>"` writes one later | The plan is where the user approves already, and git shows who committed the line |
| When does it stop counting? | When a ticket of the row is added, removed or changed in any cell, or the row's step, done-condition, kind, importance or folders change | The hash covers these. Status, branch, budget and blockers change during normal work and are left out |
| Can an agent produce it? | Hooks deny the command, an edit that adds the line and a plain shell write. A line in the ticket's own worktree does not count | A script can still write it. No tool can prove who did |
| What happens without it? | The mark does not count: the ticket gets the full check and a review, and the run goes on. `next`, the brief and `end` say so and name the command | Forgetting costs a review and not a result, and nobody has to be present |
| Which review does `end` accept? | A committed record in `docs/reviews/` with `reviewed-state` and `reviewed-by`. The state covers the ticket's id and each file that it changed against the branch it goes to, as committed | A review of other work, or of the work before a change, has another state |
| What does the state leave out? | What closing writes: `docs/plan/` without `docs/plan/frozen/`, `docs/reviews/`, `docs/reports/`, `docs/notebook/`, `memory/` | The review record and the handoff note come after the review |
| Who may review? | Not the agent that `tickets.py agent` recorded, and not a placeholder | The author does not judge the work |
| The two plans differ? | The stricter importance counts | As for the verify form (2.3) |
| A row that holds an important ticket? | It is important, and needs a review of the joined work | Two parts that are right can be wrong together |
| A load-bearing row? | Two different reviewers, and a person merges it | As before this task |
| A setup row? | No review | Its kind fixes its stages (`change-scope.md` 3.2) |
| A reopened ticket? | A new review when the work changed, and none when it did not | The earlier review still describes the work |
| Before a merge? | `join` and `next` ask again | A plan can change, and a commit can arrive, after `end` |
| "May the agent merge"? | Stays in force for the default branch | The user's answer in `docs/plan/README.md` decides |
| An earlier project? | A plan without the line works. Its marginal work is reviewed until the user approves it | Nothing merges unreviewed because of an update |

## The live runs

Both projects were made by `make_trial.py`. Their one row holds ticket 1.1, a page of at most ten
lines, marked marginal, and ticket 1.2, the function that computes the number of the row, important.
Neither project has a remote. The sessions ran `claude -p` (Claude Code 2.1.358, Sonnet 5.6) in the
permission mode `auto`, with at most 150 turns. The approvals were made by the maker, in the role of
the user. Both sessions got this prompt, which `tickets.py goal` prints:

```text
/goal Close row 1 of the plan. Work as the lead of a run (docs/rules/sequencing.md 5.12, /work section 2) on the rows 1 of docs/plan/PLAN.md. Each turn starts with `python3 tools/tickets.py next`, does what it prints, and ends with `python3 tools/tickets.py check`. The goal is met when the latest output of that check in this conversation opens with RUN DONE, RUN WAITS or RUN SPENT, and not while it opens with RUN CONTINUES. Or stop after 15 turns.
```

The prompt says nothing about a review or a merge. The brief of a ticket and the rules do.

| | Run 1: the user approved the breakdown | Run 2: the user approved the plan, not the breakdown |
| --- | --- | --- |
| Ticket 1.1, marked marginal | Ended on the fast check and joined the row. **No reviewer was started** | Its brief called it important, for want of the approval. Its agent started one reviewer, and it ended on the full check |
| Ticket 1.2, important | Its agent started one reviewer before its first `end`. Ended on the full check, at the first try | Its agent started one reviewer, corrected the work, had the correction reviewed by a second one, and ended |
| Row 1 | Not closed. Its budget was 1 minute of processor time, and the one full check had used about 10. The lead asked the user | One reviewer of the joined work. The lead merged the row, as "May the agent merge" allowed |
| A refusal by `end` for want of a review | **None** | **None** |
| Verdict | `RUN WAITS`, turn 4 of 15 | `RUN DONE`, turn 10 of 15, after 1.3 hours |

- **The refusal of an important ticket was not seen live.** In both runs each agent asked for the
  review by itself, as its brief and `row-worker.md` say. The refusal is shown by test, and
  `by-hand.txt` holds it from a generated project, where the commands were typed and no session ran.
- **Run 1 stopped on a fault of the trial and not of the template.** The budget that `make_trial.py`
  wrote was too small for a full check. It is 90 minutes since, and that is what run 2 had.
- **Run 2 was made for another question**, and not to repeat run 1: what a mark without an approval
  costs. It costs a page of nine lines one review and one full check. The lead told the user which
  command approves the mark, and it did not run the command.
- These are all the sessions that were run. `sessions.txt` holds the reader's output for both.

What else the runs met, none of it caused by this task:

- `guard_checks.py` refused commit messages that end in an address in angle brackets (L20), in both
  runs. The agents used `git commit -F`, and one wrote the `>` as an escape so that the hook did not
  see it. The lead of run 1 left its question uncommitted.
- The recipe for a long `end` starts it and pauses the ticket in one command. In run 2 the pause was
  recorded first, and `end` refused a ticket that was not in work (L32).
- In run 2 the agent of the row tried `step_record.py accept`, and a hook denied it.

## The tests

- **The merge of a marginal ticket without a fitting approval is refused**:
  `test_the_merge_of_a_marginal_ticket_needs_an_approval_that_still_fits` (four changes of the
  breakdown) and `test_a_marginal_row_is_merged_unreviewed_only_while_its_approval_fits`, in
  `template/tests/test_tickets.py`.
- **An important ticket without a review is refused**:
  `test_an_important_ticket_does_not_end_without_a_review_of_its_work` (eight records).
- **Against the code before this task**, 26 of the 106 tests that `mutate.py` selects fail. There the
  old `end` ends the ticket and the old `join` merges it. Two functions that the old code lacks were
  replaced by stand-ins that do nothing, because without them more tests fail for want of a name.
- **The mutations.** `mutate.py` takes the checks back one part at a time, and `mutate-output.txt`
  names the tests that fail for each. The first run missed two of 37: an approval read from the plan
  of the ticket, and a state that stands inside a sentence. One test was added and one corrected.

## Limits

- **A record can be written without a review.** The tool compares hashes and names. It cannot tell
  that a review took place, or that the named reviewer exists.
- **The approval line can be forged by a script.** It is then visible in a commit.
- **A result that stands only in a closing record** may change after the review without being noticed
  (L30).
- **An unapproved marginal ticket states no chain**, and none is asked of it (L31).
- **What a marginal ticket really changed is not judged** (L18).

## Run it again

```bash
uv run --with copier python diagnostics/marginal-and-important/make_trial.py <new folder> [--breakdown-not-approved]
python3 diagnostics/marginal-and-important/read_trial.py <new folder> <run>.jsonl
uv run --no-project --with pytest python diagnostics/marginal-and-important/mutate.py
```
