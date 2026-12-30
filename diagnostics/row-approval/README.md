# A row approves itself, and nobody sees what waits

Tasks 5.1 and 5.2 of `plan.md`, 2026-12-30. Two defects, found by reading a live project that was built
from this template and by running its own tools against a fresh copy of the template.

1. **The approval of a plan covered rows that nobody had read.** `step_record.py approve plan`
   wrote `Status: approved` at the top of the plan, and from then on
   `step_record.py new <row> <name> --from-plan` created a locked record from any row that
   stated the five parts, including a row that an agent had written after the approval. The
   file `before.txt` records three ways through, run against the template as `dev` held it.
2. **Nothing listed what waits on a person.** A record that awaits acceptance, a decision with
   no answer, a raised queue item, marginal work with no approved breakdown and a row that the
   approval no longer covers are held in different files, and only the last message of a run
   named any of them. In the live project 25 decisions had gone unanswered for 11 to 12 days,
   and 11 of them blocked a row that was still open.

## The design, and why

| Question | Decision | Reason |
| --- | --- | --- |
| What does an approval cover? | One line `Row approved` per row at the top of `docs/plan/PLAN.md`: the row, a name, a date and a hash of the row's text. `approve plan` writes one for every row that states a registration or is a setup row | The approval of a plan is read as the approval of the rows that the plan held at that moment, which is what a person actually read |
| What does the hash cover? | The `### Row n` block for a row that states a registration, and the step, done-condition, kind and budget cells for a setup row | These are the texts that `--from-plan` copies into a record, so a change to either changes what the record would claim was approved |
| What happens to a row that is added later? | `--from-plan` refuses it and names the command that approves that one row | The agent can still write the row and propose it; what it cannot do is start the work |
| What happens to a row that is reworded? | The same refusal, with the reason that the row has changed since the approval | A reworded expectation is a different expectation |
| How does the person settle it? | `python3 tools/step_record.py approve row --row <n> --by "<name>"`, which writes or replaces that one line | One row costs one command. A re-approval of the whole plan would re-bless every other row at the same time |
| What does that command refuse? | A row that already has a record, a row that states no registration and is no setup row, a plan that is not approved, a missing `--row` or `--by` | A record is locked to the text of the row as it was, so work that has started is corrected by a row that opens with `Restarts row <n>:` (`sequencing.md` 5.8) |
| Can an agent produce the line? | `guard_step_record.py` denies the command, an edit that adds a line, a `Write` that adds one and a plain shell write. It also denies the removal of a line | A removal would take a started row back out of the approval. A script can still write the line, and git shows who committed it |
| An earlier project? | A plan whose head holds no such line is read exactly as before | A project that updates the template mid-run is not stranded, and nothing it has already locked breaks |
| What lists the five kinds of waiting? | `tools/waiting.py`, one line per item, oldest first, each with its age and the command that settles it | A person who was away reads one list from the top, instead of five files |
| Where does the age come from? | `git blame` on the line, or the last commit of a record. An item that is not committed says so | The date of the commit is the only record of when the item appeared |
| Who sees the list? | The SessionStart hook prints the count and the age of the oldest, when there is one; `/work` section 8 and `/reevaluate` step 5 name the items that are older than the run | The last message of a run is where a person looks, and the start of a session is where they look next |
| Does the list block anything? | No. It prints and exits 0 | Marginal work that waits for an approval still runs, with a review (`change-scope.md` 3.2); a run never waits for this list |

## The recorded runs

`self_lock.py` is given a project generated from the template and a work folder. It copies the
project for each case, approves the plan in the copy as a person would, and then does what an
agent could do between that approval and the work. Nothing in it is specific to any project.

```bash
uvx copier copy --defaults --trust --vcs-ref HEAD -d project_name="Verify Me" \
    -d end_goal="State X is reached at a cost below Y on system Z." \
    -d author_name="A. Author" -d author_email="a@example.org" . <a new folder>
python3 diagnostics/row-approval/self_lock.py <that folder> <a work folder>
```

| File | The template it ran against | What it shows |
| --- | --- | --- |
| `before.txt` | `dev` at `0b8c2c4` | Cases A, B and C each produce a locked record, and `check` exits 0. The hook says nothing |
| `after.txt` | this branch | The same three cases are refused, each naming the row and the command. Case D is the way out: the person approves row 3 alone, `waiting.py` stops listing it, and the record is created |

The hook still allows the edit that adds the row, as case A shows in both files. That is the
point: an agent may propose a row in a planning session, and what it may not do is start the
work on a row that nobody read.

## What this does not fix

- **Nothing runs a done-condition.** `cmd_done` requires only a code block in the Result, so
  the agent still decides whether its own setup step passed. That is question 6 of the Open decisions in `plan.md`.
- **A record whose verdict is undecided still frees the next row** once a person accepts it.
  Whether it should is question 7 of the Open decisions.
- **The list of what waits cannot say which item matters most.** It sorts by age alone.
