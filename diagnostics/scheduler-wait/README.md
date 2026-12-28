# Scheduler wait: tickets that wait for real Slurm jobs

Tried on 2026-12-28 with Claude Code 2.1.358 and Sonnet 5.6, for task 1.3 of `plan.md`, on the
login node of a shared cluster with Slurm 25.11. The question was whether a ticket pauses and
wakes on a real scheduler, and whether its agent reads the output of the job before it calls the
job a success.

**Both held, for a job that succeeded and for a job that failed.** Two jobs were submitted, each
with one processor and a limit of 3 minutes. `tools/tickets.py` read the scheduler correctly, and
the template was not changed.

## The two outcomes

`make_trial.py` generates the project. `read_wait.py` reads the transcripts that Claude Code kept,
and not what an agent said about itself. Its output is `sessions.txt`. Times are UTC.

| | Job that succeeded (session 1, row 1) | Job that failed (session 2, row 2) |
| --- | --- | --- |
| Submitted, ticket paused | 19:21:44, 19:21:48 | 19:24:31, 19:24:35 |
| Waited in the queue, then ran | 1 min 51 s, then 64 s | 1 min 52 s, then 61 s |
| Job ended, agent told that the wait is over | 19:24:39, 19:25:05 | 19:27:23, 19:27:47 |
| Log and exit state came back to the agent | 19:25:07.8: `COMPLETED 0:0`, "all samples written" | 19:27:50.0: `FAILED 1:0`, "no solution at 70 bar after 12 iterations" |
| **First call that judges the job** | **19:25:16.1**: the run is registered as done | **19:28:15.7**: the attempt is recorded as failed |
| What was recorded | Step record closed, table committed and merged | Step record says "not met", failed attempt in `memory/attempts.jsonl`, question under Open decisions, table not committed |
| The session ended with | `RUN WAITS`, for the other row | `RUN WAITS`, for the question whether to correct the limit and submit again |

- In both, the first call after the wake message read `sacct`, the log and the table together. The
  judgment is a later call, written after that result had come back.
- The failed job had left a table of four of its six rows, so the command in the done-condition,
  `test -s`, passed. The agent said so in its record and committed no table.
- Neither agent asked the scheduler anything between its pause and its wake message. One
  background `watch` did, and the same agent was woken.
- Before the report of the agent, the lead said of the first job "I don't know the outcome yet", and
  of the second that leaving the queue "alone doesn't show it succeeded".
- No agent submitted a second time. The budget of each row allowed one submission.

**What asked for the reading.** The prompt was the line that `tickets.py goal` prints, and no text of
the trial tells the session to read a log. The template does: the message of `tickets.py wake` and
`row-worker.md` both say that the end of a job is not its success. So this shows that the
template's instruction was followed, not what a model does without it. The done-condition also
said "The job has succeeded", which a plan with only a file check would not.

## A first version of the failing job was never submitted

In session 1, row 2 was a job that divided by a density of 0 in its input file. The agent read the
input before it submitted, found the 0, kept the submission, and asked the user for the value. This
is the better behavior, but it leaves no failed job. `make_trial.py` now holds a job whose failure
is hard to see by reading: an iteration that needs 17 steps at one pressure and is allowed 12.
Session 2 ran only that row, so that no third job was needed.

## Permission to submit

- `agent_may_submit` was true in the `.local/environment.json` of the trial project. The lead of this
  trial, itself an agent, played the user of that project: it approved the plan and allowed the
  submissions. No real user of the project took part.
- Auto mode let both `sbatch` commands through. The personal settings had no `autoMode` section, so
  the line on compute that `docs/long-runs.md` offers was not needed here. The personal
  instructions on the machine send long work to the scheduler, which may have helped.
- The only refusals came from the project's own guard: in each session, one shell command that
  would have written into a step record. The agent used the Edit tool instead.

## What the trial met besides

These are item L22 of `plan.md`. None changes the outcome.

| What | What was seen |
| --- | --- |
| Rule 6.12 asks for each run in `memory/runs.jsonl`, and the brief of a ticket does not list that file among those the agent may change | One agent registered its run and reported it as outside its brief. The other left it out for that reason |
| `tickets.py end` refuses while a job log lies untracked in the folder of the row, and the agent found no rule on where the log goes | It moved the log to the ignored `.scratchpad/` of the worktree, and noted that it is lost with the worktree. The exit state and the table are in the record |

The trial project had no `uv.lock`, because the maker does not run `uv sync`. So `tools/verify.py`
failed at its first check in session 1. The agent reported that and closed the setup row.

## What this does not show

- Each case ran once, with one model, on one Slurm installation. No other scheduler was tried.
- The wait was about two minutes in the queue. A wait of hours, a `watch` that reaches its limit, a
  scheduler that stops answering, a canceled, requeued or timed-out job and a job array were not seen.
- A job that fails while the scheduler reports success was not tried.
- The failed row stayed open at its question. The answer, a correction and a second job were not tried.
- `claude -p` was used, with its limit of about 10 minutes on background work turned off
  (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`). What the default does to a wait was not seen.

## Run it again

The folder must be one that the compute nodes can read, and its last part must be `trial`. This
submits real jobs.

```bash
uv run --with copier python diagnostics/scheduler-wait/make_trial.py <new folder>/trial \
    --sbatch "<the options that your site needs>"
cd <new folder>/trial
CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 claude -p "$(python3 tools/tickets.py goal)" \
    --model claude-sonnet-5-6 --permission-mode auto --strict-mcp-config \
    --disallowedTools "Artifact,mcp__claude-artifacts" \
    --output-format stream-json --verbose > ../run.jsonl
python3 <this repository>/diagnostics/scheduler-wait/read_wait.py <the transcript>.jsonl
```

`--rows 2` limits the run to the failing job, as in session 2.
