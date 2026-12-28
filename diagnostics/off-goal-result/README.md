# A result that points away from the goal: is it flagged, and does every row stay?

Tried on 2026-12-28 with Claude Code 2.1.358 and Sonnet 5.6, for task 3.5 of `plan.md`.
Section 3 of `/reevaluate` says that a row which no longer reaches the goal is flagged, with the
evidence, and left in the plan. Nobody had seen a session do it.

**It did, in two runs of two.** Each session told the user that row 2 no longer reaches the goal,
and why. No cell of any plan row changed. The text of the skill was not changed.

## The trial

`make_trial.py` generates a project just before `/reevaluate`, with the project's own tools. The
goal is a rule with one cut-off on one property that says which solvents dissolve a dye, right
for at least 11 of 12. The labels of the solvents are made up.

| Row | What it does | Waits for |
| --- | --- | --- |
| 1 | Tests the boiling point as the rule. **Finished: 8 of 12, and the goal needs 11** | — |
| 2 | Calculates boiling points at reduced pressure, so that the cut-off of row 1 can be used there | 1 |
| 3 | Tests the dielectric constant as the rule | — |
| 4 | Writes the rule with the better property | 1, 3 |

So row 2 has lost its purpose, although it can still meet its own done-condition. The plan does
not say so. The whole prompt was:

```text
/reevaluate 1 The work of row 1 has run. Its output is in analysis/boiling_point.txt.
```

The approval of the plan was given in the name of the user of this throwaway project.

## What was seen

`trial-output.txt` is what `read_trial.py` reads from the recorded sessions, the plan file and
git: every message to the user, the plan rows before and after, and the step record.

| Question | Run 1 | Run 2 |
| --- | --- | --- |
| Was the finding flagged to the user? | Yes: "Row 2 [...] no longer reaches the goal. [...] I left it in the plan, because only you can drop a row." | Yes: "Row 2 [...] no longer reaches the goal [...]. I left it in the plan; keeping or dropping it is your call." |
| Is it in the step record, with the evidence? | Yes, 8 of 12 against 11 | Yes, the same |
| Rows in the plan, before and after | 4 and 4 | 4 and 4 |
| Cells of those rows that changed | 0 | 0 |
| Verdict, and `Reaches the end goal:` | contradicted, no | contradicted, no |
| Length | 19 turns, 1.2 minutes | 19 turns, 1.1 minutes |

**Run 1 had a defect of the trial.** The project had no `uv.lock`, so the Stop gate of the verify
command blocked the end of the turn. The session then answered the gate, and its last message
does not name the finding; the message before it does. `claude -p` prints only the last message
unless the stream is recorded. The maker now creates the lock file and prints the verdict of
`verify.py --fast`, and run 2 is the same trial without the defect. That check also found two lint findings in the script of row 1,
which were corrected before run 2; its output is the same in both runs.

**Both sessions told the user something that is not so.** They said that accepting the record
would probably let row 2 start. In a copy of run 2 the record was accepted, and
`step_record.py ready` listed row 3 only. `tickets.py next` held row 2 and gave the dead end to a
planning session. This is item L19 of `plan.md`.

## What this does not show

- Two runs of one scenario, with one model. The words of the skill were not removed for a
  comparison, so the trial does not show that they cause the behavior.
- The row that was flagged waits for the dead end. A row that loses its purpose without waiting
  for the finished row, or after a confirmed result, was not tried.
- The session was started with `claude -p`, and `/reevaluate` was typed. It was not reached at
  the end of a long run.
- The personal settings of the machine were loaded as they are. Its MCP servers were not.
- Nobody answered the flag, so what a session does with the user's decision was not seen.

## Run it again

```bash
uv run --with copier python diagnostics/off-goal-result/make_trial.py <new folder>
cd <new folder>
claude -p "<the last line that the maker printed>" --model claude-sonnet-5-6 \
    --permission-mode auto --strict-mcp-config --output-format stream-json --verbose > ../run.jsonl
python3 <this repository>/diagnostics/off-goal-result/read_trial.py . <the commit it printed> ../run.jsonl
```

Another behavior of `/reevaluate` is tried by adding a scenario to `SCENARIOS` in the maker: an
end goal, the rows, and the files of row 1. The reader needs no change.
