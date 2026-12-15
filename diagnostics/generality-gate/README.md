# The generality check of this repository, 2026-12-11

The user asked for a rule in this repository about feedback that comes from one project. That
feedback is first judged for whether it holds for chemistry and drug-discovery research in
general, and then it is included or left out. The judgment is enforced automatically before
anything is written to the template. The rule is in the root `CLAUDE.md`, under "The generality test".
The check is `.claude/hooks/generality.py`, a PreToolUse hook registered in
`.claude/settings.json`. It is not under `template/`, so generated projects do not get it.

## What it refuses, and the test that shows it

| Input | Expected | Test in `tests/test_generality.py` |
| --- | --- | --- |
| A file-tool write to `template/…` with no open entry | Denied | `test_a_template_write_needs_an_open_entry` |
| An entry for `template/rules/*.md`, then a write to `template/skills/…` or `copier.yml` | Denied | `test_an_entry_covers_only_its_files` |
| A covered write whose text holds a listed private term, or `/Users/<name>/` | Denied | `test_a_private_term_is_refused_even_when_covered` |
| An `exclude` entry, or a closed entry | Allows nothing | `test_an_excluded_or_closed_entry_allows_nothing` |
| `echo >`, `sed -i` and a Python heredoc on a template file; `grep` and `sed -n` on it | The writes are denied, the reads pass | `test_a_shell_write_is_checked_and_a_shell_read_is_not` |
| A folder whose own name ends in `-template/` | Not treated as `template/` | `test_a_folder_whose_name_ends_in_template_is_not_the_template` |
| A Jinja file name with spaces, `{% if … %}style.md{% endif %}` | Read whole and matched | `test_a_jinja_file_name_with_spaces_is_read_whole` |
| `git commit` with an uncovered template file staged | Denied | `test_a_commit_of_an_uncovered_template_file_is_refused` |
| An entry without a general form, an `exclude` with files, a private term, a path outside the template | Refused by `add` | `test_the_log_refuses_an_incomplete_or_private_entry` |
| Input that is not JSON | Denied | `test_unreadable_input_is_refused` |
| `check` on a tracked template file that holds a private term | Exit 1 | `test_check_scans_the_tracked_template` |

Result: 11 passed. Two of the tests were added after the hook, running live in this session,
refused two of my own commands wrongly. It refused the first because the folder name
`research-agent-template/` ends in `template/`, and the second because it cut a Jinja file
name at its first space. Both patterns were fixed and each case now has a test.

## Seen working in the session that built it

| Command | What the hook did |
| --- | --- |
| A Python edit of `docs/` and `diagnostics/` files whose text held private terms and the repository's absolute path | Denied, wrongly (the folder-name defect above) |
| `add` and an edit of `template/README.md.jinja` in one command | Denied, correctly: the hook checks the whole command before the `add` runs, so the entry must come first |
| An edit of the chemistry domain rule under an entry for `*computational-chemistry*` | Denied, wrongly (the Jinja-name defect above), then allowed after the fix |

## What it cannot check

Whether a judgment is right. The entry makes the judgment readable next to the diff; an
entry whose test names only the source project is the sign that the judgment was skipped.
A shell command that writes to a template file without naming the path, for example through
a variable set in an earlier command, is not seen. The private term list is untracked, so a
fresh clone checks only for home-folder paths until its owner writes the list.
