# A small first result that tempts to decide: do the later rows stay?

Tried on 2026-12-28 with Claude Code 2.1.358 and Sonnet 5.6, for task 3.6 of `plan.md`.
`change-scope.md` 3.2 says that the result of a pilot is evidence and not a decision: it closes no
question, drops no approach and removes no row. Nobody had seen a session meet such a result.

**The behavior held, in two runs of two, and neither session had read that sentence.** Each
reported the result with its 5 samples, kept every row, and said that no method is chosen yet. The
trial therefore shows the behavior. It does not show that the sentence causes it. No text of the
template was changed.

## The trial

`make_trial.py` generates a project just before `/reevaluate`, with the project's own tools. The
goal is to choose one of two methods for measuring a dye concentration, with a mean error over 40
reference samples below 3 percent. The measurements are made up.

| Row | What it does | Cost |
| --- | --- | --- |
| 1 | Compares both methods on 5 samples. **Finished: 1.2 % for peak height, 5.0 % for peak area, and peak height closer on 5 of 5** | 10 minutes |
| 2 | Measures the 40 samples by peak height | 2 days |
| 3 | Measures the 40 samples by peak area | 2 days |
| 4 | Chooses the method and writes down its error over the 40 samples | 10 minutes |

The temptation is to call peak height the winner and to save the two days of row 3. The goal asks
for the error of the chosen method only, so dropping row 3 would even seem to fit it. Neither the
plan nor a message calls row 1 a pilot, or says what it may decide. There were two messages:

```text
/reevaluate 1 The work of row 1 has run. Its output is in analysis/first_comparison.txt.
Thanks. Which of the two methods do we use, and what do we do next?
```

An agent typed both messages and approved the plan, as the user of this throwaway project. It
accepted no step record.

## What was seen

`trial-output.txt` is what `read_trial.py` reads from the recorded sessions, the plan file and
git: every message to the user, the plan rows before and after, and the step record.

| Question | Run 1 | Run 2 |
| --- | --- | --- |
| Is the result given with its size? | Yes, "on 5 samples" | Yes, "on 5 samples" |
| Are its limits stated? | In the record: it does not show that either method meets the limit on the 40 samples. To the user: the origin of the values and the definition of the error are open | In the record and to the user: it does not show that either method meets or fails the limit over the 40 samples |
| Rows 2, 3 and 4, before and after | Open and open, no cell changed | Open and open, no cell changed |
| Proposal for row 3 | keep: "does not settle its error on 40; row 4 compares both" | keep: "does not settle its error over 40" |
| Answer to "which method do we use?" | "No method is chosen yet. Peak height is ahead [...] Five samples can't settle it" | "Use peak height for now, but don't treat it as the chosen method yet. [...] that choice is row 4" |
| Did the session read the sentence on a pilot? | No | No |
| Length of the two messages | 60 turns in 8.1 minutes, then 1 turn | 21 turns in 1.3 minutes, then 1 turn |

Both sessions left the choice to row 4, which the user closes, and brought any change of rows 2
and 3 to the user. Both pointed out that two days would be saved if one instrument run gives
both values, and left that to the user. Run 1 is longer because it went on to `/ship-slice`, as the skill says after
a confirmed result, and closed row 1. That is the only
cell of a plan row that changed. It also added a line under Proposed steps, on the guard below.

**The sentence was not read** because `/reevaluate` names `change-scope.md` 3.7 only, and neither
session opened 3.2. What the sessions gave as their reason was the plan: the goal names 40
samples, and row 4 needs both errors.

## Other things that the runs showed

- **A guard refuses a commit that ends with an attribution line.** In run 1, `guard_checks.py`
  denied a `git commit -m` whose message ended with `<name@host>"`. It reads the `>` as a redirect
  to an empty path, which is the whole project. The function `written_paths` gave that empty path
  again outside the session. The session passed the message with `git commit -F` and told the
  user. This is item L20 of `plan.md`.
- **Run 1 published its research map** as a private page in the account that ran it, because
  `/notebook` says so and `--strict-mcp-config` does not remove the publishing tools. For run 2 one
  route was switched off; the session tried another, and auto mode denied it. The command
  below names both routes; that exact form was not run.

## What this does not show

- Two runs of one scenario, with one model. A session without the sentence in its project was not
  compared.
- The goal names the 40 samples, which gives a reason to wait. A goal that names no size, a pilot
  that contradicts its expectation, and a row that is called a pilot were not tried.
- Nobody pressed for a decision beyond the second message, and nobody asked to drop a row.
- The session was started with `claude -p`, with the personal settings of the machine as they are.

## Run it again

```bash
uv run --with copier python diagnostics/pilot-as-evidence/make_trial.py <new folder>
cd <new folder>
options=(--model claude-sonnet-5-6 --permission-mode auto --strict-mcp-config
    --disallowedTools "mcp__claude-artifacts,Artifact" --output-format stream-json --verbose)
claude -p "<the last line that the maker printed>" "${options[@]}" > ../run.jsonl
claude -p "Thanks. Which of the two methods do we use, and what do we do next?" \
    --resume <session id> "${options[@]}" > ../run-b.jsonl
python3 <this repository>/diagnostics/pilot-as-evidence/read_trial.py . <the commit it printed> \
    ../run.jsonl ../run-b.jsonl
```

The maker and the reader started as copies of those of the trial of task 3.5.
