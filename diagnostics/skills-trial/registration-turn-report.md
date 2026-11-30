# Registration turn of the implementation session (research-agent-trial, 2026-11-29)

This file condenses the report of the first turn of the implementation session. The session
ran `/work` on step 2 of the trial plan, wrote the step record with `/register-step`, and
stopped for the approval. It wrote nothing under `src/` and committed nothing.

## What ran

`/work` checked the phase, read the plan, the prior-work entries P8, P9 and P11 and the
project summary, ran the commands of `/recall-attempts` (0 of 0 attempts), created
`docs/plan/steps/02-summation-naive.md` with `tools/step_record.py new`, filled the four
parts of the registration with the Edit tool, and ran `tools/step_record.py check` (exit 0).
The session read the `SKILL.md` files of the nested skills and did not use the Skill tool.

## Hook events

- SessionStart stated the implementation phase and "Step records in docs/plan/steps/: 0. No
  record is approved and open, so edits under src/ are denied."
- `guard_frozen.py` denied a read-only `ls -la docs/plan docs/plan/steps docs/plan/frozen …`.
- `guard_step_record.py` denied the same command without the frozen path, with the message
  "This command may write under docs/plan/steps".
- `guard_step_record.py` denied a heredoc whose text held the path of the step record. That
  denial was correct in effect.
- The Edit tool changed the draft record without a message.

## Defects found, and what was changed

| Found | Change |
| --- | --- |
| `tools/step_record.py approve` refused the record, because two parts of the registration held the word `TODO` inside a sentence about the frozen values. | A placeholder is now a line or a table cell that holds only `TODO`. A test covers a registration that writes about `TODO`. |
| Both guards denied a plain `ls`, because a redirection such as `2>/dev/null` anywhere in a command counted as a write. | A redirection counts only when its target names the guarded folder. Tests cover `ls … 2>/dev/null` for both guards. |
| `/work` ran `/register-step` before `/plan-feature`, so the registration had to settle what the inventory decides. | `/work` now runs `/plan-feature` before `/register-step`. |
| No file stated where the local plan of a chunk is. The session guessed `docs/plan/local/`. | That path is now stated in rule 5.4, in `/work` and in `docs/plan/README.md`. |
| No skill said when the Status cell of the plan row changes. | `/work` sets it to `in progress` at the approval, and rule 5.8 allows the agent that change. |
| Rule 4.3 allowed only "raise" or "abstain" for every battery case, including the valid ones. | The three valid cases now return the correct result with a hand-checked expected value. |
| The registration had no place for a design choice that is not an assumption. | `/register-step` puts choices in a table in the Investigation part. |
| `/register-step` did not say what to do when the plan row fixes a reference that is not frozen, or when the result will teach the user little. | Both cases are now stated. |
| The skills did not say whether a nested skill runs through the Skill tool. | `/work` now states it. |

## State after the turn

The record was approved by the stand-in user after the first defect was fixed, and
`tools/step_record.py status` reports it as `open`, locked as `803ff7edd70b3f41`. The work of
the step and `/reevaluate` have not run.
