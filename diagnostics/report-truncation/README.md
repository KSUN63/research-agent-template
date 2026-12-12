# The run report dropped plan rows after a blank line, 2026-12-12

A trial project's plan revision put a blank line inside the steps table of `PLAN.md`. Its
independent reviewer found that `tools/report.py` then reported 11 of the plan's 15 rows, with
no warning, while `tools/notebook.py` read all 15. `Plan.rows()` stopped at the first line
that did not start with `|`.

## Fix

`Plan.rows()` reads the table to the next heading, so blank lines inside it are skipped. A
row number that appears twice in the table is a new refusal of `report.py check`, because the
report could not tell which row a record belongs to.

## Checks

| Check | Result |
| --- | --- |
| `test_report_reads_every_row_of_a_steps_table_split_by_a_blank_line` against the old parser | Failed: "0 of 2 rows" for a three-row plan |
| The same test with the fix, which also asserts the duplicate refusal | Passed |
| All of `tests/test_tools.py` in a generated project | 66 passed |
| `tests/test_generate.py` on a clean clone | See the commit message |

The trial project's own report, committed earlier, said "3 of 11 rows", and its plan had
exactly 11 rows then, so that figure was right only because the plan was short.

## The generality hook, in the same change

The hook refused a template edit because the command began with `cd` into a folder under
`/Users/…`. A `cd` path is not written text, so it is now removed before the scan for private
terms; `test_a_cd_path_is_not_written_text` covers both sides. A copy that only reads from
`template/` is still treated as a write when a home-folder path appears elsewhere in the
command. That is cautious, and it is left as it is.
