# diagnostics/plan-map-tree

The plan page, `docs/notebook/plan.html` in a generated project, was redrawn as a tree on
2026-12-18 and tested here before it was merged into the template. The user asked for a
page that reads as a tree and stays readable when a plan grows. They also asked for each
part to show how many steps it holds, with numbers and colors, and for a step that finished
and cannot reach the end goal to get its own color.

## What the user decided

| Question | The user's answer |
| --- | --- |
| What a dead end is | A step that failed and cannot reach the end goal. It is not the same as a contradicted verdict |
| Where that judgment is recorded | A line in the analysis of the step record, `Reaches the end goal: yes` or `no, because ...`, written by `/reevaluate` when the step finishes and accepted by the user with the rest of the record |
| How a finished or dead-end step is restarted | A planning session adds a new row whose step opens with `Restarts row <n>:`. The old row and its record stay as they were |
| Scope | One pull request for the tree, the dead-end color, the line and the restart rule |

The user also asked that the connections be checked again whenever a step finishes.
`/reevaluate` now names every remaining row that waits for a dead end. It also amends a
closed record when a new result changes whether that earlier step still leads to the goal.

## What changed

| File | Change |
| --- | --- |
| `template/tools/plan_map.py`, `plan_map_page.html` | The page draws a left-to-right tree with elbow connectors. Each part shows a count badge, its closed steps and a bar with one colored piece for each state, labeled with its count. A plan of more than 12 rows starts with every part folded; a click or Enter on a part unfolds it, and "Show all steps" and "Fold all parts" do the same for all. A link such as `#row-9` unfolds the part of row 9. The arrow keys move between nodes and fold or unfold a part. Every row is still in the page when folded, and the counts of each part are checked against its rows |
| `template/tools/step_record.py` | A record has the line `Reaches the end goal:`. The last answer in the analysis and the amendments counts. `accept` prints a note when the line is missing |
| `template/tools/plan_steps.py` | A closed record whose line says `no` makes the row a dead end on both maps, whatever its verdict. A row that opens with `Restarts row <n>:` names the row it restarts |
| `template/tools/notebook.py`, `notebook_page.html` | The research map has the dead-end color and counts a dead end as an accepted result |
| `template/.claude/skills/reevaluate/SKILL.md`, `plan-project/SKILL.md`, the rules and the record README | Write the line at every finished step, check the rows that wait for a dead end, and restart a step with a new row |

The plan page refuses three new things: a row that restarts itself, a row that restarts a
row the plan does not have, and a row that restarts a step that is still open or in progress.
No earlier refusal changed.

## Files

| File | Content |
| --- | --- |
| `build_samples.py` | Writes two sample plans into `out/`, then runs `check` and `build` on each |
| `git show v0.0.2:diagnostics/plan-map-tree/output.txt` | The recorded output of `build_samples.py`, in the tag |
| `mutations.py` | Removes one protection at a time from a copy of the tools and runs the plan map and step record tests against it |
| `git show v0.0.2:diagnostics/plan-map-tree/mutations.txt` | The recorded output of `mutations.py`, in the tag |
| `out/` | The sample folders and pages of the last run, not tracked. `out/large/docs/notebook/plan.html` is the 34-row example |

```bash
python3 diagnostics/plan-map-tree/build_samples.py
uvx --with pytest python diagnostics/plan-map-tree/mutations.py
```

## What was tested, and what it found

| Test | Result |
| --- | --- |
| A plan of 4 rows in 2 parts | Builds; its parts start unfolded |
| A plan of 34 rows in 4 parts that holds every status and every record state. Among them are two dead ends, a contradicted result that still leads on, a finished step that is not re-evaluated, a row that waits for a dead end, and a row that restarts one | Builds; every part starts folded; all 34 rows have a node. The part "Candidate methods scored" reads "1 finished, 2 dead ends, 1 contradicted, 1 undecided, 1 waiting for you, 1 in progress, 3 open". "Waiting on you" names step 12, which waits for the dead end at step 9 that step 34 restarts. The summary names step 3 as finished and not re-evaluated |
| The large page in the browser pane | A link to step 9 unfolded its part and opened its panel, which says why the step is a dead end and links to step 34. The keyboard moved from the goal to the parts and the rows, and folded and unfolded a part. "Show all steps" showed 34 rows, "Fold all parts" showed none, and a click on part 2 showed its 10. The page stayed readable in dark mode |
| The template's tool and hook tests | 305 passed in `template/`, with 18 new test cases for folding, counts, dead ends, the end-goal line and restarts |
| 9 mutations of the tools | 9 of 9 caught by at least one test (`git show v0.0.2:diagnostics/plan-map-tree/mutations.txt`) |

## Not tested

- The page on a phone, and with a screen reader. The part nodes carry `aria-expanded` and an
  `aria-label` that states the counts, but no screen reader read them.
- Publishing the page as an Artifact and commenting on a folded node.
- A plan of more than 40 rows. The test suite builds 40 rows; the samples build 34.
- `tools/report.py` does not print the line `Reaches the end goal:` next to the verdict.
