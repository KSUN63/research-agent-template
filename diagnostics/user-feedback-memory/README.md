# diagnostics/user-feedback-memory

Two changes that the user asked for on 2026-12-03, during the trial of `sar-explore`. Rows
E4 and E5 of the v0.0.2 plan, which is now only in git history, record them.

## What was built

| Part | Files in `template/` |
| --- | --- |
| The feedback memory (E4) | `tools/feedback.py`, `memory/feedback.jsonl`, `.claude/hooks/feedback_recall.py` (UserPromptSubmit), `feedback_text` in `.claude/hooks/_common.py`, the SessionStart lines, rule 6.9 in `.claude/rules/memory-and-data.md`, the "How to ask" section of `/onboard`, `CLAUDE.md.jinja`, `memory/README.md`, `.gitattributes`, pre-commit and CI |
| Locate the change first (E5) | A bullet in rule 3.1 of `.claude/rules/change-scope.md`, section 6 of `/work`, and `CLAUDE.md.jinja` |

The user chose the design through four questions:
- The record is tracked in git, under `memory/`.
- A note becomes permanent on the third matching answer.
- Recall works through both a rule and a hook on each message.
- The trial copy of `sar-explore` gets the change once the tests pass.

## How the feedback memory works

- `add` records a note: the preference, a few topic words, and the user's own words as a
  quote.
- `confirm` records the same answer again. The third answer makes the note permanent, and
  the tool tells the agent to say so in one line.
- `revise` records a different answer. The count starts again at one, and `--evidence`
  records what the agent showed when the change followed its dispute.
- Matching compares lower-case words of four letters or more, with common words left out
  and one ending (`ing`, `ed`, `es`, `s`, `e`) removed. That way "stage", "staged" and
  "staging" match one another. The hook adds at most five notes, and only those whose topic
  shares a word with the message.

## Tests

| Test | Covers | Result |
| --- | --- | --- |
| `test_feedback.py` (16 tests, `git show v0.0.2:diagnostics/user-feedback-memory/test_feedback.log`) | The tests cover promotion on the third answer, with only one announcement. A revision restarts the count and keeps the evidence and the git author. A missing quote and an unknown id are refused and write nothing. The tests also cover search and match, including word endings and a message that matches nothing. `check` fails on six broken records and on a line that is not JSON, and `check --base` fails when a committed line is edited. The prompt hook adds matching notes, adds nothing otherwise, and reports an unreadable record. SessionStart prints the permanent preferences and lists the short-term notes | 16 passed |
| `tests/test_generate.py` (the 13 template tests, `git show v0.0.2:diagnostics/user-feedback-memory/test_generate.log`) | Three generated projects run their own checks, now including two feedback tests in `tests/test_tools.py` and one hook test in `tests/test_hooks.py` | 13 passed. The first two runs failed. In the first, ruff format was run on the new files without the project's line length, which rewrapped existing code; the existing lines were restored from git. In the second, the hook test showed that "stage" did not match the topic word "staging"; the matching code was fixed to remove word endings. No test was changed |

## What these tests do not show

- Whether an agent records, confirms and recalls notes when it should. That needs real
  sessions. The `sar-explore` trial is the first.
- Whether two answers count as the same. That is the agent's judgment, and the quotes are
  there so that a reader can check it.
- How useful matching on topic words is in practice. It will miss a message that uses
  other words, and a common topic word will add notes that do not matter.
- E5 has no test. Whether an agent lists the files before it edits is seen only in sessions.
