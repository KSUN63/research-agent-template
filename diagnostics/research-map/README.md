# diagnostics/research-map

The research map of `template/tools/notebook.py`, built on the three trial projects of
`<trials folder>` before it was merged into the template, on 2026-12-11.

| File | Content |
| --- | --- |
| `run_maps.py` | Builds the map of each trial project into `out/`, runs `check`, and parses the page script with `node --check` |
| `git show v0.0.2:diagnostics/research-map/output.txt` | The recorded output of the script, in the tag |
| `out/` | The pages of the last run, not tracked by git |

```bash
python3 diagnostics/research-map/run_maps.py
```

## What was tested, and what it found

| Test | Result |
| --- | --- |
| Build on the three trial projects | 15, 12 and 11 nodes; exit 0 each |
| Cited paths that do not exist | First run: 32 and 26, almost all bare file names such as `run.py` that the text mentions. Bare names are now linked only when exactly one tracked file has that name. After the fix: 1, 0 and 0. The 1 is real: step 1 of the new-project trial cites `tests/test_ci_red.py`, which existed only on a throwaway branch |
| The end goal | First run took the paragraph under the goal as well. It now reads only the quoted lines, as the SessionStart hook does |
| The page script | First version failed to load: the page was an ordinary Python string, so the `\n` in the script became a line break. The page is now a raw string, and `node --check` parses the script of all three pages |
| Clicking a node | Checked by hand in the browser on the new-project map: the panel shows the expectation as a list, the conclusion, the facts, the evidence links and the source |
| Plan rows from other tables | The `sar-explore` plan has assumption tables whose first column is a number. The parser now reads rows only from the `## Steps` section; the template test adds such a table and fails on the earlier parser |
| The template test | `test_notebook_map_shows_records_and_attempts_and_flags_a_missing_citation` builds from a two-row plan, one record and one attempt, and shows that `check` fails on a missing cited log and passes once the log exists |

## Not tested

- The page in dark mode, on a phone, and with more than about 15 nodes.
- Publishing the page as an Artifact from inside a project session (`/notebook` step 2).
- The links in the panel point at `../../<path>`, which works when the page is opened from
  the repository folder and not from a published Artifact.

## The template tests

The 13 tests of `tests/test_generate.py` passed on 2026-12-11
(`git show v0.0.2:diagnostics/research-map/test_generate.log`). They ran in a fresh clone of the
template with the working changes copied in, because a trial session's git worktree under
`.claude/worktrees/` made `copier copy --vcs-ref HEAD` fail in the repository itself.
Copier's temporary copy does not carry `.git/info/exclude`, so it sees the worktree as a
submodule without a URL. The failure is in the development setup and not in the template.