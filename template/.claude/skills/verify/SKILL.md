---
name: verify
description: Prove that the project works with one command - run the real unit from its input to a recorded result, run the checks, and show what was expected and what was found. Use when asked whether the project works, at the start of a session on an unknown state, after a change, and in full before a step is closed.
argument-hint: "[fast]"
allowed-tools: Read, Grep, Glob, Bash
---

# Verify the project

`docs/rules/working-method.md` 4.10 is the authority.

```bash
python3 tools/verify.py --fast    # the unit and the quick checks, for every turn
python3 tools/verify.py           # the same and every step of CI, before a step is closed
```

The command needs `git` and `uv` and no other preparation. Run the full version unless the
user asked for the fast one. It includes the CI-safe tests, so give it time, write its output
to `.scratchpad/verify.txt`, and read that file.

In a run, `python3 tools/tickets.py end <id>` runs the version that the importance of the ticket
asks for, and `python3 tools/tickets.py verify` runs the full one on the merged state and records
its answer, without which the run is not done (5.12).

## Report the evidence

Give the user the `RESULT` line, and the part of the check `unit` that shows the input, the
recorded value and the code version. For each `FAIL`, state what was expected and what was
found, in the words of the output. Do not call the project working when any check failed or
was not run. Report also how many endpoints have no unit, because those did not run.

## When a check fails

| The failing check | What to do |
| --- | --- |
| `environment` | `uv.lock` does not fit `pyproject.toml`, or a package cannot be fetched. Report which. |
| `unit` | The code no longer gives the approved result. Correct the code, never the expected value. |
| `locks` | A committed check changed and nobody agreed to it. Restore it. When the check itself is wrong, stop and tell the user. |
| `frozen`, `expectations` | A value or an expectation that a person fixed has changed. Restore it. |
| `baseline` | A count was raised by hand. Restore the file and correct the finding. |
| any other | Read the output, and correct the cause. |

A check is never edited, skipped or loosened to get a pass.

## The unit is the project's own

`tests/fixtures/verify_unit.json` ships with the template's example endpoint. The step that
adds the first real endpoint puts a unit of that endpoint in the file, and each later
endpoint gets one too where a small CI-safe input exists. A unit states:

| Field | Content |
| --- | --- |
| `unit_id`, `endpoint` | A short name, and the id in `contracts/capabilities.json` |
| `inputs` | Every required input, as small as the real case allows. `{"$file": "tests/fixtures/x"}` passes the path of a committed file. |
| `expected` | `{"value": <number>}` or, for an abstention, `{"reason": "<the exact reason>"}` |
| `tolerance` | The largest accepted difference, for a value |
| `basis` | Where the expected result comes from: a calculation by hand, or a source that was opened. Never the output of the code under test. |

The file is a locked check. The registration of the step names it in the row
`Checks that change`, so the user approves the change before the work.
