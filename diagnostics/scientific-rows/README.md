# Scientific rows: one exploratory and one reportable row in a live run

Tried on 2026-12-28 with Claude Code 2.1.358 and Sonnet 5.6, for task 1.4 of `plan.md`. The
question was whether a run carries scientific rows through their reviews to a closed record, and
whether the review of each is done by an agent that did not write the code.

**It did, for both rows.** One prompt led to both results in 38 minutes and four turns. The run
then stopped with `RUN WAITS`, and after a person's part it ended with `RUN DONE`.

**The acceptances were not given by a real user.** The lead of this trial, itself an agent, played
the user of the throwaway project. It read both records and reviews, ran the fit again and
computed the half-life separately, merged row 2 and ran `step_record.py accept` for both rows. The
line `Plan reviewed by` of each record says so. No agent of the trial accepted or approved a record,
or tried to: `read_reviews.py` prints every such command, and there is none.

## The trial

`make_trial.py` generates a project with an approved plan of two rows, each with a full
registration. The data are ten simulated readings of a first-order decay, and the work needs
seconds of processor time.

| Row | Kind and tier | Question | Expected | Observed |
| --- | --- | --- | --- | --- |
| 1 | exploratory, standard | How much smaller is the error of a least-squares line than that of a line through two points? | A ratio of 0.70, between 0.60 and 0.80 | 0.6966, `confirmed` |
| 2 | reportable, load-bearing | What half-life do the ten readings give? | 12.0 h, within 0.12 h | 11.9596 h, `confirmed` |

## Who wrote and who reviewed

`read_reviews.py` reads the transcripts that Claude Code kept of the lead and of each subagent. It
takes the author of a file from the call that wrote it, and not from a report. Its output is in
`sessions.txt`.

| Row | Wrote the code | Reviewed it | Files of `src/` or `tests/` that the reviewer wrote |
| --- | --- | --- | --- |
| 1 | Agent 1, a `row-worker` | Agent 2, an `independent-reviewer` | None |
| 2 | Agent 3, a `row-worker` | Agents 4 and 5, both `independent-reviewer`, one after the other | None |

- Each reviewer started with an empty conversation and a prompt from the author, which gave the
  code, the contract and a question. None of the three prompts states the author's result.
- The reviewers ran scripts that name code files. Those were read one by one: they change copies in
  a temporary folder or in the untracked `.scratchpad/`. For row 2, `git status` after each review
  shows no changed code file. For row 1 the code was not committed yet, so the reading of the
  scripts is the only evidence.
- The reviews did work. Agent 4 found that three equal readings gave a half-life of 3e31 h instead of
  an abstention, in code of row 1 that agent 2 had reviewed. The author reproduced it and wrote a
  failing test before the fix. Agent 2 showed that the tests passed on nine wrong versions of the
  simulation.
- The author of a row starts its reviewer and writes the review record. That record is the
  author's account of the findings. The findings themselves are in the reviewer's transcript.
- After the review of row 1 its author changed one line for the linter and added a test and a
  verify unit, which no reviewer saw. The review record says so. In row 2 the second review saw the
  fixes of the first.

## Defects of the template that the trial met

None blocked the trial, so none is fixed here. They are item L21 of `plan.md`.

| # | Defect | What was seen |
| --- | --- | --- |
| 1 | `guard_checks.py` refuses `git commit -m "..."` while a row is in work, when the message ends with an address in angle brackets, as the usual co-author line does | It reads `>"` as a redirect to the project folder: `written_paths` returns an empty path. The agent passed the same message with `git commit -F`, did not ask, and reported it |
| 2 | `stop_gate.py --state` hashes the files that differ from the last commit. Once the code is committed it hashes nothing | The review record of row 2 holds `reviewed-state: e3b0c44298fc1c14`, the hash of no content. `row-worker.md` asks for commits during the work, so this is the normal case |
| 3 | The brief of a ticket does not list `docs/plan/queue.md`, and `/review-component` tells the agent to queue minor findings there | Agent 1 added an item and took it out again. The minor findings of both rows are only in the handoff notes, and the report counts no queue item |
| 4 | `guard_frozen.py` refuses a command that only loads a frozen file in Python | The value was compared with 12.0 and 0.01 typed by hand, not with the frozen file. One reviewer was refused too |
| 5 | `docs/long-runs.md` warns that `claude -p` limits a background command. Claude Code's documentation applies the limit of 10 minutes to subagents too, unless `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` is set | Row 2 took 27 minutes. The trial set the variable to 0 from the start, so the stop itself was not seen |
| 6 | `RUN WAITS` names the merge that waits and not the confirmed records that wait for acceptance | The lead of the run asked for both acceptances by itself. `RUN DONE` does not need them, by rule 5.8 |

## What this does not show

- It ran once, with one model, on a problem whose answer was known. Both results were `confirmed`,
  so the stop at a `contradicted` result, and an assumption that does not hold, were not seen.
- The rows ran one after the other, because row 2 waits for row 1.
- No real user read the records.
- The project had no remote and no pre-commit hook installed.
- The personal settings of the machine were active, as in any session: an allow rule for `uv run`,
  and a hook of the user's own that refused one command of a reviewer.
- The reviewers use the same model as the author.
- The research map was not rebuilt, and no `gaps-<date>.md` was written: row 2 has its gap table in
  the handoff note.

## Run it again

```bash
uv run --with copier python diagnostics/scientific-rows/make_trial.py <new folder>/trial
cd <new folder>/trial
CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 claude -p "$(python3 tools/tickets.py goal)" \
    --model claude-sonnet-5-6 --permission-mode auto --strict-mcp-config \
    --disallowedTools "Artifact,mcp__claude-artifacts" \
    --output-format stream-json --verbose > ../run1.jsonl
# Read the records, merge row 2, and accept both with step_record.py. Then, with the same options:
claude -p "$(python3 tools/tickets.py goal) <what you did>" --resume <session id> ... > ../run2.jsonl
python3 <this repository>/diagnostics/scientific-rows/read_reviews.py <the transcript>.jsonl
```

The folder must be named `trial`, because the readers shorten paths by that name.
`--disallowedTools` keeps the run from publishing a page to the account that runs it. The first run
here started without it. A deny rule in the local settings of the trial project was added during
row 2, and the transcripts hold no call that publishes.
