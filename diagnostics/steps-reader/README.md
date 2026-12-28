# diagnostics/steps-reader

The research map (`template/tools/notebook.py`), the plan page (`template/tools/plan_map.py`)
and the run report (`template/tools/report.py`) each read the Steps table of
`docs/plan/PLAN.md` in their own way. As a result, one plan could show a row on one page and
leave it out of another. The research map also colored a verdict before anyone had accepted
the record. This branch gives the three tools one reader, `template/tools/plan_steps.py`.
It closes the items N3, M8 and the page-data item that `diagnostics/plan-map/README.md` left
for later.

An independent review later found regressions in this change. Their fixes are in
`diagnostics/steps-reader-review/`.

## The design the user agreed

The user agreed the design on 2026-12-12, with the condition that the research map stays
clear, clickable and written in plain English.

- One module, `tools/plan_steps.py`, reads the Steps table and pairs each step record with
  its row. It uses only the standard library.
- A line counts as part of the table when it starts with `|`, whatever its indentation. The
  trailing `|` is optional, `\|` stays inside its cell, and columns are found by name.
- A `### ` heading inside Steps does not end the table. A second table under that heading
  cannot pass for steps, because its header and separator lines fail as rows and are named.
- A second `## Steps` section is a problem in all three tools.
- A verdict colors a row only once a person has accepted its record. A record that waits
  for acceptance is shown as `awaiting`, and a dropped row stays dropped.
- When a row or record cannot be shown, the plan page and the report refuse, as before. The
  research map still builds, leaves that row or record out, and names it in a box at the top
  of the page; `notebook.py check` then exits 1. The map still builds because `/notebook`
  publishes it alone when the plan page is refused.

## Files

A name that starts with `v0.0.2:` is a file in that tag and no longer in this folder.
`git show <name>` prints it.

| File | What it holds |
| --- | --- |
| `probe.py` | Runs the three tools on seven plan variants and prints the rows that each reads |
| `v0.0.2:diagnostics/steps-reader/probe-before.txt` | The probe on the tools of `main` at 80f9a33 |
| `v0.0.2:diagnostics/steps-reader/probe-after.txt` | The probe on this branch |
| `v0.0.2:diagnostics/steps-reader/tests-before.txt` | The new tests run against the old tools: 14 failed, 3 passed |
| `v0.0.2:diagnostics/steps-reader/tests-after.txt` | `template/tests/test_tools.py` on this branch: 134 passed |
| `v0.0.2:diagnostics/steps-reader/clean-clone-tests.txt` | `tests/test_generate.py` (13 tests, which run the generated project's pytest, ruff and strict mypy) and `tests/test_generality.py` (12 tests) on a clean clone of 44452f3: 25 passed |
| `sample-map.html` | A research map built from the test fixtures: one accepted row, one row waiting for acceptance, a short row and a misnamed record |

Re-run the probe with `python3 diagnostics/steps-reader/probe.py template/tools`.

## What was tested, and what it found

Before the fix, the probe showed these disagreements on a two-row plan:

| Variant | Plan page | Report | Research map |
| --- | --- | --- | --- |
| Escaped pipe | read correctly | split the cell; row 2's status read as "none" | the same as the report |
| Indented row | read correctly | dropped row 2 | dropped row 2 |
| No trailing pipe | read correctly | read correctly | dropped row 2 |
| Reordered columns | read correctly | read correctly | read the status as the title |
| `###` heading in Steps | read past it | dropped row 2 | read past it |
| Second `## Steps` | read the first only | read the first only | read the first only |

After the fix, all three read every variant alike. For the second `## Steps` section, all
three name it as a problem.

These tests were added to `template/tests/test_tools.py`. Each was run against the old tools
before the fix, and the cases listed failed:

| Test | Cases | Failed before the fix |
| --- | --- | --- |
| `test_the_three_tools_read_the_same_rows_from_one_steps_table` | 6 variants | 5 (the plain variant is the control) |
| `test_the_three_tools_name_a_steps_table_they_cannot_read` | second `## Steps`, short row | 2 |
| `test_the_plan_page_and_the_research_map_colour_a_row_alike` | 6 record states | 5 (the accepted record already agreed) |
| `test_the_research_map_names_each_record_it_cannot_place_and_draws_no_node_for_it` | 1 | 1 |
| `test_the_research_map_keeps_an_html_comment_in_the_plan_inert` | 1 | 1 |

Two existing tests changed:

- `test_notebook_map_shows_records_and_attempts_and_flags_a_missing_citation` asserted
  `s-confirmed` for a record that nobody had accepted and whose registration hash was wrong.
  That assertion described the defect. The test now writes an accepted record with the
  correct hash, and the assertion is unchanged.
- `test_plan_map_deletes_the_earlier_page_when_the_tool_itself_fails` copies the tool's
  modules into a temporary folder. It now also copies `plan_steps.py`, which `plan_map.py`
  imports. Its assertion is unchanged.

## Not tested

- `sample-map.html` was opened once in a browser, in the light theme only. The box at the top
  named both problems, the waiting row had a dashed outline, and its panel read
  "row 2 · open · confirmed, to accept". The dark theme was not opened. `not-verified`
- `report.py` does not check whether each step record belongs to a row of the plan; only
  the two pages do. This is unchanged from before.

## Found in passing, and fixed

`notebook.py` filled its placeholders one after another, so an end goal containing
`@@SVG@@` would have received the SVG. It now fills them in one pass, as `plan_map.py` does,
because this branch added a placeholder to the same chain.
