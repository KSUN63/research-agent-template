# diagnostics/steps-reader-review

An independent review of the shared Steps reader (`template/tools/plan_steps.py`, commit
44452f3, folder `diagnostics/steps-reader/`) found eleven defects and one regression of the
plan page. The reviewer compared the new tools with those of 80f9a33. This folder holds the
probe of the fix, which was made on the local branch `fix/steps-reader-review`. The logs of
its tests are in the tag `v0.0.2`.

## What changed

The reader now keeps two views of the Steps table and sorts every problem it finds.

- **The rows that the pages show** (`StepsTable.rows`) are read as the plan page read them
  at 80f9a33: every table line of the section, and none when a column is missing.
- **The rows that the report counts** (`StepsTable.counted`) are the lines of the Steps
  table itself, without a notes table or a registration table that stands inside the
  section. They are read whenever the `#` and `Status` columns exist.
- **Every problem goes to the pages** (`problems`). **Only a problem that changes what the
  report states goes to the report** (`report_problems`): the number of rows, the status of
  a row, or which record pairs with which row. A `Blocked by` cell, a missing `Done when`
  column, or a second table inside Steps is the plan page's concern.
- **A row or record that a problem concerns** joins `faulty`, and the research map draws no
  node for it. A record with a problem is not attached to its row.
- **HTML comments and fenced code blocks are blanked** before the table is read, with each
  line kept in place so that line numbers stay right.

## The findings and their fixes

| Finding | What was wrong | Fix |
| --- | --- | --- |
| F1 | The report counted 0 of 0 rows and passed when the table stood under `## Steps (revised)` or another heading | A table whose header starts with `#` and has a status column, under any heading other than `## Steps`, is a problem for all three tools. An empty Steps table is reported as "holds no row", not as "no Steps table" |
| F2 | The research map did not name a record when the plan had no row at all | A record whose row is absent is always named. "'## Steps' holds no row" moved from `plan_map.py` into the reader |
| F3 | A `closed` row whose record was still in work was drawn green and labeled "confirmed or worked" | Such a row is drawn in work. Both legends now say "closed, or a result you accepted" |
| F4 | The map drew rows that its own problem box said it could not show | Rows and records with a problem get no node |
| F5 | The report never paired records with rows | The report calls `attach`, and refuses an unapproved verdict, an edited registration and two records for one row |
| F6 | The report refused plans whose report text would not change | The report refuses only on the problems listed above. Its messages no longer speak of "the map" |
| F7 | A row inside an HTML comment or a code fence was read as a live row | Comments and fences are blanked first |
| F8 | A row without its leading `\|` was dropped silently | Such a line is named as a problem for all three tools |
| F9 | A verdict that nobody had accepted was shown without saying so | The label adds "not yet accepted" or "to accept"; a record with no verdict shows its state |
| F10 | Three false messages or counts | A record of an unreadable row says so; the map counts "The plan has 2 rows, and the map shows 1 of them"; a missing column no longer adds "holds no row" |
| F11 | No test killed two mutants | Two tests now fail under each mutant (see below) |
| Fence | The plan page refused a `## Steps` heading inside a code fence, or an empty second one | A second `## Steps` is a problem only when it holds rows |

## Files

A name that starts with `v0.0.2:` is a file in that tag and no longer in this folder.
`git show <name>` prints it.

| File | Content |
| --- | --- |
| `compare.py` | Runs the tools of 80f9a33 and of this branch on the review's cases and on 300 fuzzed plans, and lists every difference that no intended change explains |
| `v0.0.2:diagnostics/steps-reader-review/compare-80f9a33.txt` | Its output |
| `v0.0.2:diagnostics/steps-reader-review/tests-before.txt` | The new tests of round two run against the tools of 6158bc7 |
| `v0.0.2:diagnostics/steps-reader-review/tests-before-round3.txt` | The new tests of round three run against the tools of bd0e204 |
| `v0.0.2:diagnostics/steps-reader-review/tests-after.txt` | The whole `test_tools.py` after round three |
| `v0.0.2:diagnostics/steps-reader-review/clean-clone-tests.txt` | `tests/test_generate.py` and `tests/test_generality.py` on a clean clone of the branch |

## Tests

Every new test was seen to fail before the fix, except the placeholder test, which guards
against a mutant and passes on correct code.
`v0.0.2:diagnostics/steps-reader-review/tests-before.txt` records 37 failures among 166
tests with the new test file and the tools of 6158bc7. After round two, 166 of 166 passed
(commit bc79327); `v0.0.2:diagnostics/steps-reader-review/tests-after.txt` holds the run
after round three.

| Test | Finding |
| --- | --- |
| `test_the_three_tools_read_the_same_rows_from_one_steps_table[row-in-a-comment, row-in-a-code-fence]` | F7 |
| `test_the_plan_page_and_the_research_map_colour_a_row_alike` (7 cases, with labels and legends) | F3, F9, F11 |
| `test_the_research_map_keeps_a_placeholder_in_the_goal_or_a_cell_inert` | F11 |
| `test_no_tool_passes_a_plan_whose_rows_it_does_not_read` (3 cases) | F1, F6, F8 |
| `test_the_research_map_names_a_record_that_the_plan_has_no_row_for` (3 cases) | F2 |
| `test_the_research_map_draws_no_node_for_a_row_it_names_as_a_problem` (4 cases) | F4 |
| `test_the_research_map_counts_every_row_and_names_why_a_record_has_no_place` | F10 |
| `test_the_plan_page_does_not_call_a_table_with_a_missing_column_empty` | F10 |
| `test_report_refuses_a_record_that_the_plan_pages_refuse` (3 cases) | F5 |
| `test_report_writes_a_plan_whose_rows_it_reads_whatever_the_plan_page_needs` (10 cases) | F6 |
| `test_plan_map_draws_a_plan_with_a_steps_heading_that_holds_no_rows` (2 cases) | Fence |
| `test_report_states_an_empty_steps_table_as_it_is` | F1 |

**One earlier test changed its expectations.** The color test of 44452f3 expected a
`closed` row with an open or awaiting-analysis record to be drawn `closed`. The review
showed that this locked in F3, so those cases now expect `inprogress`, and the test gained a
case with no record and an expected label for each case.

**The mutants of F11.** A copy of the tools in which `notebook.py` fills its placeholders
with a chain of `.replace` calls fails the placeholder test. A copy in which the label drops
", to accept" fails `test_the_plan_page_and_the_research_map_colour_a_row_alike[awaiting-acceptance]`.
Both copies were made in a scratch folder and are not kept.

## The comparison with 80f9a33

`python3 diagnostics/steps-reader-review/compare.py <80f9a33 tools> template/tools 300` runs
both versions of `plan_map.py check` and `build`, `report.py check` and `write`, and
`notebook.py check` on 15 cases that the review named and on 300 plans. Each of the 300
plans is made by one to three random changes to one three-row plan, drawn from 18 kinds of
change with a fixed seed. Its output is
`v0.0.2:diagnostics/steps-reader-review/compare-80f9a33.txt`.

- **The review's ten report cases.** These are the four `Blocked by` forms, the notes
  table and the registration table inside Steps, a missing `Done when` or `Blocked by`
  column, a `## Steps` heading in a code fence, and an empty second `## Steps` heading. On
  all ten, the plan page and the report decide as they did at 80f9a33. Only the research
  map differs, because the map of 80f9a33 did not check rows at all.
- **The plan page differs from 80f9a33 only where this change means it to.** A row in a
  comment or a code fence is no longer read, so the page is now written. A row without its
  leading pipe, a second Steps section with rows, and a table of steps under another
  heading are now named, so the page is refused.
- **The report differs only where this change or 44452f3 means it to.** It refuses an
  unreadable row, a bad status, a duplicate row and the three cases above. It also counts
  an indented row, which the report of 80f9a33 skipped (the 44452f3 fix).
- **Over the 300 plans, 0 differences are left that no intended change explains.** The
  first run of the probe listed 26. Fifteen were the indented-row fix of 44452f3, which the
  probe had not listed as intended. The other eleven came from a bug in the probe: it
  removed the `Blocked by` header cell and left nine cells in each row, so those rows
  were unreadable. Both were corrected in the probe, not in the tools.

## Round three: the second review

A second independent review of bd0e204 found that the fix let the report pass plans whose
rows it left out, and it found three smaller defects and two surviving mutants. Its fixes
are below. The class of defect is closed by a cross-check rather than case by case.

| Finding | What was wrong | Fix |
| --- | --- | --- |
| N1 | After a second table inside Steps, every later row was read as part of that table, so the report did not count it | A table ends where its lines stop, as in Markdown, so a row after a blank line or a heading belongs to the Steps table again |
| N2 | A code fence that was never closed, or `~~~~` closed by `~~~`, hid the whole Steps table | `Visible` follows CommonMark. A fence or a comment at the start of a line that is never closed is named as a problem and hides nothing |
| N3 | Prose such as "```python3 tools/x.py``` runs it." opened a fence | A backtick fence's info string may not hold a backtick |
| N4 | Any table with `#` first and a Status column was taken for a table of steps | A table of steps also needs `Done when` and `Blocked by` columns |
| N5 | The map could say "The plan has 1 row, and the map shows 2 of them" | The count is every row number that any view of the table found |
| N6 | A record of a readable row was said to sit on an unreadable line; a `<!--` in a code span opened a comment; rule 5.11 did not list every refusal | The record message names the missing column; a code span is skipped when comments are found; 5.11 lists every refusal |
| Mutants | Removing "'## Steps' holds no row", or sending a bad status to the pages only, passed every test | `test_research_map_names_an_empty_steps_table` and `test_report_refuses_a_status_outside_the_four` now fail under each mutant |
| The class | A row that masking hides was left out in silence | The report reads the raw lines of the Steps section, without masking, and counts each line that looks like a numbered row, also without a leading pipe or inside a quote. It refuses and names each one that it does not count. Lines of another table inside the section are not rows |

With the new tests and the tools of bd0e204, 13 of 181 tests failed
(`v0.0.2:diagnostics/steps-reader-review/tests-before-round3.txt`). After the fix, 181 of
181 pass (`v0.0.2:diagnostics/steps-reader-review/tests-after.txt`). Each of the two mutants
makes exactly one test fail.

The cross-check counts lines, so a row hidden by a comment or a fence is now a refusal of the
report, although the two pages still leave it out without refusing. The pages draw what
Markdown shows; the report counts what the file holds.

The comparison with 80f9a33 was run again over 300 plans, with six more named cases (N1 to
N4 and N6) and three more kinds of random change. The new kinds are a notes table before a
row, an unclosed fence, and a numbered risks table.
`v0.0.2:diagnostics/steps-reader-review/compare-80f9a33.txt` holds the output.

- **Unchanged from 80f9a33:** the fence with backticks in its info string, the `<!--` in a
  code span, and the numbered risks table; on all three, every tool decides as before.
- **A row after a notes table:** the report now counts 3 rows where the report of 80f9a33
  counted 2, because the old report stopped at the `### Notes` heading.
- **An unclosed fence, or `~~~~` closed by `~~~`:** the plan page, the report and the map now
  refuse it, naming the line. In this probe the tools of 80f9a33 passed this plan, so the
  refusal is new.
- **A row in a comment or a code fence:** the report now refuses it and names the line,
  where the report of 80f9a33 counted it as a row. The plan page draws the plan without it,
  as after round two.
- **Over the 300 plans, 0 differences are left that no intended change explains.**

## What was not tested

- The pages were not opened in a browser after this change. The legend is longer, and its
  layout in a narrow window is not verified.
- The fuzz changes one plan; it does not cover records, so the label and color changes are
  covered only by the tests above.
- `compare.py` compares the plan page's messages after undoing this change's rewording, so
  a new message with the same exit code shows as a difference and is explained by hand in
  the section above.

## The third independent review, and what was left

The reviewer of the first two rounds reran 92 earlier cases, 22 new ones, 300 fuzzed plans
against 80f9a33 and 16 new mutants. Every finding of rounds one and two was fixed. On the 300
plans, the plan page and the research map misstated nothing that 80f9a33 showed correctly:
every change was a refusal of a plan that 80f9a33 also mishandled, or the intended labels.
Eleven of the sixteen mutants were killed.

The user chose to merge with these items recorded, because the branch is a net improvement
over 80f9a33 and the first two items exist there as well:

| Item | Severity | Input | What happens | In 80f9a33 |
| --- | --- | --- | --- | --- |
| R3-1 | critical | A second table inside Steps with fewer columns, such as `\| # \| Step \| Status \|` under `### More`, holding an open or in-progress row 2 | `report.py check` passes and counts 1 row; the plan page and the map refuse | The same |
| R3-4 | critical | A closed, confirmed record for a row the plan does not have | The report counts the record in its results, then says that it is counted in no denominator | The same |
| R3-3 | critical, rare | A row-like line indented by four spaces after a paragraph, which Markdown shows as code | The report counts it as a row | Not counted |
| R3-2 | major | A notes table inside Steps followed by a row with no blank line between them | The report counts 1 row; the pages refuse. GitHub's Markdown shows the line as part of the notes table | — |
| R3-5 | major, rare | The bare prose `<!--` with no backticks, and a real comment further down | All three tools hide everything between them and refuse with a missing column | Read correctly |
| R3-6 | minor | A table without leading pipes inside Steps | The report refuses and names its rows | Passed |
| Mutants | minor | P1, P6, P10, P11, P16 survived | An unclosed fence's own message, a fence closed by the other character, an uncounted row after a foreign table and a blank line, and a numbered foreign table inside Steps have no test of their own | — |

Rule 5.11 still says that "a second table of steps with other columns" is refused. Since
round three, a table counts as a table of steps only when it has `#`, `Status`, `Done when`
and `Blocked by`, so the shorter table of R3-1 is not refused by the report.
