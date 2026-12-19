# Defects found while adopting an existing repository

A user adopted the template onto an existing research repository and reported ten defects
on 2026-12-18. This folder holds the trial of the fixes for release v0.0.3. The adopted
project's names, paths and data are private and are not copied here.

## What each item became

| Item | Reproduced on `dev` 8032bd5 | Fix | Test that failed before the fix |
| --- | --- | --- | --- |
| 1. The hooks are off when the session is opened in a folder around the project | Yes, when `tools/outer_folder.py install` was never run | A hook uses its own project when `CLAUDE_PROJECT_DIR` is a folder that holds it. The SessionStart hook counts the project's hooks and denied commands that the session's settings hold. `CLAUDE.md` names that line and says what its absence means | `test_a_guard_run_from_the_folder_around_its_project_still_guards_it`, `test_session_start_counts_the_hooks_of_the_project_that_the_session_loads`, `test_claude_md_names_the_line_that_session_start_prints` |
| 2a. `archive.py check` passes with no archive | Yes | `not-verified` when `docs/archive/` does not exist. The exit code is 0, because a new project has no archive and its own checks must pass, and 2 with `--require`, which `/adopt` row 0 uses. The first version exited 2 by default and failed `tests/test_generate.py` in CI | `test_the_archive_check_is_not_verified_when_there_is_no_archive` |
| 2b. The CI-safe subset can equal the whole suite unseen | Yes | `tests/subset_count.py` prints how many tests a marker expression selected of those collected | `test_the_ci_safe_subset_shows_both_counts` |
| 2c. A done-condition chained with `&&` | Yes, in `/adopt` row 0 | Row 0 runs and reports each command; rule 3.3 says why | `test_no_done_condition_of_adopt_is_a_chain_that_stops_at_the_first_failure` |
| 3. `guard_phase.py` fails open on unreadable input | Documented in its docstring already | A comment on the line, and the `CLAUDE.md` table states it | `test_each_guard_does_with_unreadable_input_what_its_documentation_says` (fails against the old `CLAUDE.md` only) |
| 4a. `feedback.py summary` drops all but ten short-term notes | Yes | Every short-term note is listed | `test_the_feedback_summary_drops_no_short_term_note` |
| 4b. `notebook.py` places an attempt by the first digit of its label | Yes | Only a row number or a branch `step/<row>-<name>` places it; another label with a digit is named on the map | `test_an_attempt_is_placed_by_its_row_and_never_by_a_digit_inside_its_label` |
| 4c. The plan map refuses a notes table inside Steps | Yes, the plan map only; the report already accepted it | A table with its own header that is not a table of steps is no row for any tool | `test_the_plan_map_draws_a_plan_with_a_notes_table_inside_steps` |
| 5a. `memory.py validate --require-base` fails when the base has no record | Yes | A readable base without the record is "nothing to compare"; an unreadable base still fails | `test_memory_validate_has_nothing_to_compare_at_a_base_without_the_record` |
| 5b. `uv lock --check` fails when `uv.lock` is untracked | Partly: the README said to commit it, `/adopt` did not | The user chose "always commit". CI says so in plain words, and row 0 commits it | `test_ci_says_in_plain_words_that_the_lock_file_is_not_committed` |
| 6. An owner who types the approval | Mostly fixed by the question-prompt route | The user chose a statement in the rule. Rule 5.0 and the guard's refusal say that a typed instruction is not recorded, and name the two routes | `test_an_owner_who_types_the_approval_is_sent_to_the_question_prompt` |
| 7. Not defects | — | No change | — |

The failing output of each test before its fix is in `item<n>-before.txt`, with local paths
removed. `after.txt` is the run of the 13 new tests after the fixes.

## How to run it again

```bash
cd template
uvx --with pytest pytest tests/test_tools.py tests/test_hooks.py -q -p no:cacheprovider \
  -k "archive_check_is_not or both_counts or chain_that_stops or drops_no_short or never_by_a_digit or notes_table_inside or nothing_to_compare or lock_file_is_not or folder_around or counts_the_hooks or names_the_line or unreadable_input_what or types_the_approval"
```

## What this does not cover

- The SessionStart line cannot report that no hook is wired, because the hook does not run
  then. The `CLAUDE.md` paragraph covers that case, and it depends on the agent reading it.
- The count compares events and hook files. It does not compare matchers, and it does not
  read the managed settings of an organization.
- `tools/hooks.py check`, which would send one test event to each hook, was not built. The
  user left it out of this release.
- The template ships no launcher script: each hook command is `python3`, so a missing
  interpreter is reported by Claude Code as a non-blocking error. No exit code was changed.
- `feedback.py check --base` and `runs.py check --base` still pass in silence when the base
  ref cannot be read. That is the opposite of item 5a and was not in the report.
