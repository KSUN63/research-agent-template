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
  plan page refuses such a row. Since the review below, `/notebook` still publishes the
  research map when the plan page is refused, as it did before the plan page existed, so the
  research map can carry this skip again. `notebook.py` itself is unchanged.
- The generality hook of this repository runs from the main checkout, so in a git worktree
  it reads the main checkout's log and not the worktree's. A write with a file tool to a
  worktree path is then not checked at all, and a shell command that writes under
  `template/` is refused although the worktree's own log covers it.

## Independent review, 2026-12-12

A reviewer that had not written the tool was given the code and the question, and not the
author's conclusion. It ran about 80 adversarial plans and 12 mutants of the tool. Its
scripts and cases stayed in a scratch folder; this table records what it found and what
became of each finding.

| Finding | Severity | What was wrong | Now |
| --- | --- | --- | --- |
| C1 | critical | `Status: draft (was approved …)`, `not approved` and `unapproved` were shown as approved, because the page looked for the word anywhere | Fixed: the page reads approval through `step_record.plan_approved`, as the phase gate does |
| C2 | critical | A result waiting for acceptance was coloured as settled, and "Waiting on you" listed no step record | Fixed: a verdict colours a row only after acceptance; a waiting result has its own style; records to approve, to accept or to read, and proposed steps, are listed |
| C3 | critical | An Answer of `TBD`, `pending`, `?` or `*not yet*` counted as answered | Fixed: placeholders count as open |
| M1 | major | A verdict in a record whose registration nobody approved coloured the row; a dropped row lost its style | Fixed: refused; a dropped row stays dropped |
| M2 | major | A misnamed record such as `1-loader.md` was skipped silently | Fixed: refused |
| M3 | major | A crash, for example on a superscript row number, kept the earlier page | Fixed: any failure deletes the page; `CLAUDE.md` is read with replacement |
| M4 | major | The goal panel shows the first paragraph under "End goal and its test", which can be the template's instructions | Left; see below |
| M5 | major | After `copier update`, the template's example Overview refuses an older plan, the message told the agent to invent parts, and `/notebook` stopped publishing the research map | Fixed: the message names the template's example and sends the change to a planning session; `/notebook` publishes the research map alone and removes `plan.html` |
| M6 | major | The rules said the user approves what the map shows, while the map hid the budget and the expectation | Fixed: each row's panel shows its budget and expected outcome; the rule and `/plan-project` say the approval covers the whole file |
| M7 | major | A test asserted a class name that the stylesheet always contains, and 12 mutants passed every test | Fixed: the class is read from the row's node; 22 new cases fail on the unfixed tool |
| M8 | major | A second `## Steps` section is ignored; `report.py` and `notebook.py` do the same | Left; see below |
| m1, m2 | minor | A cell holding `@@DATA@@` or `<!--<script>` changed the page's structure | Fixed: one substitution pass; every `<` in the page data is escaped |
| m3 | minor | A range such as `3-200000` was expanded | Fixed: a range wider than 500 rows is refused |
| m8 | minor | `3, 3` read "row 3 is in both 'Method' and 'Method'" | Fixed: "lists row 3 twice" |
| m4-m7, m9, m10 | minor | An optional section with prose only is refused; a part with no rows cannot be drawn; the goal heading is matched as a substring; nothing checks that a committed page is current; two skills word the closing commit differently; two long functions | Left; see below |

The 22 new cases in `template/tests/test_tools.py` were run against the tool before the fix,
and every one of them failed there.

### Left for later

- M4, the goal panel's paragraph, and M8, a second `## Steps` section, affect all three
  readers of the plan, which also disagree on an escaped pipe, an indented row and reordered
  columns. One shared reader of the Steps table would end the disagreement.
- `notebook.py` skips a short row silently, and its page data escapes `</` and not `<!--`.
- The generality hook reads a trailing `;` after a guarded path as part of the path, and then
  refuses a command that only reads that file.
