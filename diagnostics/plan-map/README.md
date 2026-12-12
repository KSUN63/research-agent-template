# diagnostics/plan-map

The plan at a glance, `template/tools/plan_map.py`, tested here before it was merged into
the template on 2026-12-12. The user asked that every plan start with its overall goal and a
short mind map they can click and comment on, shown as a subpage of the research map, so
that they can learn the gist of a plan without reading all of it.

## The design the user agreed

| Question | The user's choice |
| --- | --- |
| What "interact" means | Each node opens the row's gist, and the user comments on nodes of the published Artifact; the next session reads and answers the comments. Approval stays the `Status` line of `PLAN.md` |
| Where it sits | A second page, `plan.html`, in the same Artifact as the research map, linked both ways |
| How rows are grouped | By the parts of the goal, from a new `## Overview` table in `PLAN.md` that `/plan-project` writes; every row is in exactly one part |

## Files

| File | Content |
| --- | --- |
| `run_checks.py` | Writes 16 sample repositories into `out/`, runs `check` and `build` on each, and parses the script of each built page with `node --check` |
| `output.txt` | The recorded output of the last run of `run_checks.py` |
| `mutations.py` | Removes one protection at a time from a copy of the tool and runs the template's plan map tests against it |
| `mutations.txt` | The recorded output of the last run of `mutations.py` |
| `out/` | The sample repositories and pages of the last run; not tracked by git. `out/sample/docs/notebook/plan.html` is the twelve-row example |

```bash
python3 diagnostics/plan-map/run_checks.py | tee diagnostics/plan-map/output.txt
uvx --with pytest python diagnostics/plan-map/mutations.py | tee diagnostics/plan-map/mutations.txt
```

## What was tested, and what it found

| Test | Result |
| --- | --- |
| Two valid plans, of 2 rows in 1 part and of 12 rows in 4 parts with two step records | Both build; every row has a node; `node --check` parses the page script |
| 14 plans that the map cannot show in full: a row in no part, in two parts, a part naming a missing row, an unreadable row list, a short row, a row number `3a`, a duplicate row, an unknown status, a blocker that is not a row, a row after a blank line that is in no part, no Overview, no end goal, two records for one row, a record whose row was deleted | Each exits 1 from `check` and from `build`, names the reason with the line of `PLAN.md`, and `build` deletes the earlier page |
| The page in the browser, at 800 pixels wide | First look: the part "Working skeleton" read "3 of 3 rows closed" while one of the three was dropped, which flatters the plan. It now reads "2 of 3 rows closed, 1 dropped". The map was cut off beside the panel, so the panel now moves below the map under 1240 pixels and scrolls into view on a click. Row text was cut after about 40 characters; it now wraps to two lines |
| Clicking row 2 of the sample | The panel shows the part, the done-condition, the tier, the blocking row with its status, whether the registration is in the plan, and the step record with its verdict `contradicted`; the node is red although the plan's status is `closed` |
| Mutations of the tool against the template tests | 4 of 4 caught: a row in no part left out, a short row skipped, an unknown status shown, an earlier page kept |

## Not tested

- Publishing the two pages as one Artifact from inside a project session (`/notebook`
  step 2), and comments left on `plan.html`. The skill describes both; no project session
  has run them yet.
- The page on a phone. Dark mode was checked only by setting `data-theme="dark"` on the
  sample page in the browser, where every node and the panel stayed readable.
- A plan of more than 12 rows. The map grows downwards by 70 pixels a row.

## Found in passing

- `tools/notebook.py` skips a steps row with fewer than eight cells, without a warning. The
  plan page refuses such a row, and `/notebook` builds the plan page first and stops when it
  refuses, so a published Artifact cannot carry the silent skip. `notebook.py` itself is
  unchanged.
- The generality hook of this repository runs from the main checkout, so in a git worktree
  it reads the main checkout's log and not the worktree's. A write with a file tool to a
  worktree path is then not checked at all, and a shell command that writes under
  `template/` is refused although the worktree's own log covers it.
