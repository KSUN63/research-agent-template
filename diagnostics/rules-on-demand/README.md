# The rules are read on demand

This folder holds the measurement for the first pull request of the design in
`diagnostics/humanize-book-study/design.md`, section 3.1. The change moves the rules of a
generated project from `.claude/rules/`, which Claude Code loads into every session, to
`docs/rules/`, which it does not load. It shortens `CLAUDE.md` to an index of the rules
plus what every session needs.

## What Claude Code loads

The Claude Code documentation on memory (https://code.claude.com/docs/en/memory.md) states
that `CLAUDE.md`, each file that it imports with `@path`, and each rule under
`.claude/rules/` without a `paths` restriction load at the start of every session. Files in
other folders, such as `docs/rules/`, load only when the agent reads them. I checked this
against the documentation on December 21, 2026.

## Measurement

`measure.py` generates one project per domain from the committed template and counts the
always-loaded lines. It needs `copier` on PATH, or `uvx`.

```bash
python3 diagnostics/rules-on-demand/measure.py <output-folder>
```

| Domain | Before (dev at 8d0bafc) | After |
| --- | --- | --- |
| general | 1,598 lines: `CLAUDE.md` 270 and seven rule files 1,328 | 133 lines, `CLAUDE.md` only |
| computational-chemistry | 1,682 lines: `CLAUDE.md` 271 and eight rule files 1,411 | 134 lines |
| machine-learning | 1,644 lines: `CLAUDE.md` 271 and eight rule files 1,373 | 134 lines |

## Where the text of `CLAUDE.md` went

| Before | After |
| --- | --- |
| The index of the rules | An index with a column that says before which work each rule is read |
| The table of every hook and check, and what is not enforced | `docs/rules/change-scope.md` 3.6, under "Every check, and its effect", with a new sentence that nothing enforces the reading of a rule |
| Phase A: ask before assuming, never guess, and the design review | `docs/rules/working-method.md` 4.8 and 4.9; `/plan-feature` cites them |
| Phase A2, "the end goal is already written" | Removed, because the end goal opens the file |
| The command lists, the memory paragraphs and the CI paragraph | Removed, because the skills and rules 5.2, 6.5, 6.8, 6.10 and 6.12 already hold them |
| The end goal, the seven most-breached rules, the phases, the stages, the queue, the user's preferences, the hook count, the never-do list and "when blocked" | Kept |

## Tests

| Test | What it shows | Result |
| --- | --- | --- |
| `tests/test_generate.py::test_every_session_loads_at_most_the_line_limit`, three domains | The always-loaded lines are at most 150, `.claude/rules/` is absent, and `CLAUDE.md` indexes every rule file | Passed on this branch |
| The same test run on the template at 8d0bafc, in a temporary worktree | The test can fail: it reported 1,682 and 1,644 lines against the limit of 150 | Failed, as it should |
| `tests/test_generality.py` | The generality hook still works | 18 passed |
| `tests/test_generate.py`, all tests | Each generated project passes its own checks | See the pull request |

## What this change does not check

Nothing checks that the agent reads a rule before the work that it governs. The skills name
the sections that they follow, the hooks cite sections when they deny an action, and
`CLAUDE.md` tells the agent to read a section before the work. Whether an agent does so in
practice is for the small test project that the design plans before v0.1.0.
