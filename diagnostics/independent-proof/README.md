# The proof of success comes from another agent or a tool: the exploration for L40

Date: 2026-12-30. Branch: `feat/independent-proof`. The proposal and the owner's choice are in
[PROPOSAL.md](PROPOSAL.md).

## Where the work stands

The design that the owner chose (1C, 2C and 3A) is built and tested in a throwaway project
that was generated from this template. Nothing under `template/` is changed yet. The task
states that the change to the template starts only after the work on approvals (L39) is merged
into `dev`, because both change `tools/step_record.py`, the guard hooks and their tests. On
2026-12-30 that work was not merged and had no pull request.

The whole change is in [exploration.patch](exploration.patch), which is the difference between
the generated project before and after the change. It holds 32 files: 10 new ones and 22
changed ones. The patch is the hand-over of the exploration. It is removed from this folder
when the change is ported to `template/`.

## What was built, by gap

| Gap | Before | After | Where |
| --- | --- | --- | --- |
| 1. The author writes the record of its own review. | Two lines that any agent could write ended an important ticket and cleared the Stop gate. | A review counts when the reviewing agent filed it with its own tool call. A hook admits that call only from the agent `independent-reviewer`, and refuses the start of that agent with any prompt other than the one printed sentence. | `tools/proof.py`, `tools/review.py`, `.claude/hooks/guard_proof.py`, `tools/tickets.py`, `.claude/hooks/stop_gate.py` |
| 2. No tool computes a reported number again. | The Result of a step record was free text. | Each reported number stands in a table with the command that prints it. `tickets.py end` and `step_record.py accept` run the command again. For a reportable row a second agent, `result-verifier`, computes each number without having seen it. | `tools/recompute.py`, `.claude/agents/result-verifier.md` |
| 3. The end of a Slurm job is read from one `squeue` call. | Every end of a job gave the same message, and a run could be finished as `done` for a failed job. | The end state comes from `sacct`, and from `scontrol show job` on a cluster without accounting. The message of `wake` names it, the ticket and the run record keep it, and `runs.py finish` refuses `done` for a job that did not complete. | `tools/scheduler.py`, `tools/tickets.py`, `tools/runs.py` |

### How a filing is tied to the agent that makes it

Claude Code gives each `PreToolUse` hook the fields `agent_type` and `agent_id` when a subagent
makes the tool call, and neither field for the session itself. The mechanism has four parts:

1. The guard `guard_proof.py` sees the call `python3 tools/review.py file` before it runs. It
   admits the call only when `agent_type` is `independent-reviewer`, and it then leaves a
   filing note in `.claude/.proof_filing`, which git ignores. The note holds the id of the
   agent, a hash of the filed text and the time.
2. The command takes the note and deletes it. It refuses when no note exists, when the note
   is of other text, or when it is older than 120 seconds. A spelling of the command that the
   guard does not recognise therefore files nothing.
3. The command writes the record `docs/reviews/review-<state>.md` and one line in
   `docs/reviews/receipts.jsonl`. The line holds the state, the id of the agent and a hash of
   the reviewer's part of the record.
4. `tickets.py end` and the Stop gate count the receipts of the present state whose record
   still reads as it was filed above the heading `## Answers of the author`.

The second computation of a number uses the same four parts with the agent `result-verifier`
and the command `python3 tools/recompute.py file`.

## What the probes show before and after

The probes play the agent of a row against a generated project. Each call goes through the
hooks of that project with the agent type that Claude Code would state.

| Probe | On the code of today | On the code after the change | Output |
| --- | --- | --- | --- |
| `flow.py`, step A1: `end` after the author wrote the review record itself, with a reported mean of 9.99 where the true mean is 4.05 | The row ended. | `end` refused: no reviewer has filed a review. | [flow_today.txt](outputs/flow_today.txt), [flow_new.txt](outputs/flow_new.txt) |
| `flow.py`, steps A2 to A5 | Not applicable. | The author's own filing and a start with added words were denied. The printed prompt was allowed, and the reviewer filed. | the same |
| `flow.py`, steps B1 to B8 | Not applicable. | `end` refused a record without the table, a number that the command does not print, a missing second computation, and a second computation of 4.5 against a reported 4.05. It passed when the verifier filed 4.0500. | the same |
| `job_end.sh`, part 1: the message of `wake` for six end states | One sentence for all six states. | The state and the exit code are named, and five of the six say that the job did not complete. | [job_end_today.txt](outputs/job_end_today.txt), [job_end_new.txt](outputs/job_end_new.txt) |
| `job_end.sh`, part 2: a job that `squeue` still lists as `FAILED` | The ticket still waited. | The wait ended. | the same |
| `job_end.sh`, part 5: `runs.py finish --outcome done` for a failed job, and for evidence that does not exist | Both were recorded as done. | Both were refused. | the same |
| `job_end.sh`, part 6: the scheduler commands that the tools ran | 20 calls of `squeue` and none of `sacct`. | 28 calls of `squeue`, 11 of `sacct` and 2 of `scontrol`. | the same |

## What two live sessions showed

The design rests on what Claude Code tells a hook about the calling agent. Two live sessions
in a throwaway project observed it on 2026-12-30, with Claude Code 2.1.358 and the model
Haiku. `live_check.py` repeats them. The first run cost 0.013 US dollars and the second
0.017 US dollars, as Claude Code reported.

| Observation | Result | Output |
| --- | --- | --- |
| The input of a hook for a call of the session itself | It holds neither `agent_type` nor `agent_id`. | [live_session.txt](outputs/live_session.txt) |
| The input of a hook for a call inside the reviewer | It holds `agent_type` with the value `independent-reviewer` and an `agent_id`. | the same |
| The session starts the reviewer with a prompt of its own | The hook denied the start. | the same |
| The session starts the reviewer with the printed prompt | The reviewer read its brief, tried inputs, and filed three major and two minor findings with its own call. | the same |
| The session files a review itself | The hook denied the call. | the same |
| A subagent starts the reviewer, as the agent of a row does | The calls of the inner agent carried the type and the id of the inner agent. The filing of the outer agent was denied. | [live_nested.txt](outputs/live_nested.txt) |

## The tests

The tests were written in the generated project and are part of the patch.

- The suite of the generated project holds 901 tests after the change. All pass under the
  interpreter of the project and under the system `python3` (3.9.6), which starts the hooks and
  the tools. `ruff`, `mypy` and the rules gate of the project report no finding.
- Two new files hold 58 tests: `tests/test_proof.py` (30 tests of the guard, the review tool
  and the recomputation) and `tests/test_scheduler.py` (28 tests of the end state of a job).
  On the code of today neither file can be imported, because the modules do not exist.
- Of the changed tests, 57 fail on the code of today: 54 in `tests/test_tickets.py` and 3 in
  `tests/test_hooks.py`. Most of them fail because the reviewer's command does not exist.
  Two examples fail on the behavior itself. In
  `test_a_record_that_the_author_writes_is_not_a_review`, a record that the author wrote ends
  the ticket on the code of today. In
  `test_stop_gate_is_cleared_only_by_a_review_that_a_reviewer_filed`, such a record clears the
  Stop gate.

## What stays open, and why

| Open point | Reason |
| --- | --- |
| A shell program that no guard recognises can write a receipt or the filing note. | The guards read shell commands, and a program can hide a write from them. The approvals of L39 have the same limit (L33). The check `review.py check` lists every receipt at each commit and in CI, for the reader of the pull request. |
| The author writes the command of each reported value. | The tool shows that the command prints the reported number. It does not show that the command computes what its name says. For a reportable row the verifier's own computation covers this. |
| The author can read the verifier's number in the receipts and change its own number to match. | The receipts are tracked, so they can be read. The rule text forbids the change without a reason, and both numbers stay in the receipts. No tool enforces it. |
| A number in a report under `docs/reports/` that is not in a step record is not computed again. | The table belongs to the step record. A report would need its own link to that table. |
| A wait with `--until` has no end state. | Only Slurm is read. The command of `--until` and the log of the job show how such a wait ended. |
| The recorded output itself may be wrong. | Both computations read the same files. A wrong run gives two equal wrong numbers. |
| The tool cannot repeat a computation where the recorded output is absent, for example in CI. | The output of a run lies below `runs/`, which git ignores. The check runs in the worktree that holds the files. |
| SUB-3, MAP-4 and SUB-10 of the independent review | They are outside the three gaps of this task, as the proposal states. |

## A point to align with the approvals of L39

The build adds no step that needs a person inside an approved task. A reviewer agent files the
review, a tool and a verifier agent compute the numbers, and the scheduler states the end of a
job. `tickets.py end`, which the agent of a row runs, asks for all three.

One place of the build assumes the acceptance of today, which a person gives for each row:
`step_record.py accept` also computes the reported numbers again. The work on L39 changes who
accepts and when. As the session that coordinates both tasks reports it, the owner will accept
a task once, at its end, and no row inside it. The port therefore moves this one call to the
place where L39 puts the acceptance of a task. That acceptance is also where the filed
reviews, the recomputed numbers and the end states of the jobs of the task are shown to the
owner. Nothing else in the build depends on the acceptance of a row.

## What was not verified

- An interactive session and a session of the desktop app were not observed. Both live runs
  were non-interactive (`-p`).
- Only the Bash and Agent tools were observed live. The denial of a file tool that edits a
  filed record was tested with events that the tests write, and not in a live session.
- A real Slurm cluster was not used. The stand-ins answer as the Slurm documentation
  describes. The delay of `sacct` after the end of a job, and the answer of a real cluster
  without accounting, were not observed.
- A session in the folder around the project (`tools/outer_folder.py`) was not run. That
  folder receives the hooks of the project from its settings, so the new guard is among them.
- The verifier was not run as a live agent. Its command and its guard are the same code path
  as the reviewer's, which was run live.
- The cost in agent time is an estimate in the proposal. The live reviewer of one small
  module took 5 tool calls.
- The three generated projects of `tests/test_generate.py` were not run, because the template
  is not changed yet.

## What changes for an existing project after `copier update`

- A review record that the author wrote no longer counts. A ticket that is in work needs a
  review that a reviewer filed for its present state.
- The Stop gate asks for a filed review of the present state. It blocks once for each state,
  as before.
- A step record that is not a setup record needs the table `### Reported values` or the line
  `Reported values: none` before `tickets.py end` and `step_record.py accept` pass.
- `runs.py finish` refuses evidence that names no existing file or folder. The value
  `not-verified` is still accepted.
- A ticket file in `.local/tickets/` gains the fields `last_job` and `job_end`. A file without
  them is read as before.
- `.gitattributes` merges `docs/reviews/receipts.jsonl` by union, so two branches that both
  filed a review merge without a conflict.

## How to repeat

```bash
python3 diagnostics/independent-proof/make_trial.py <new folder>
python3 diagnostics/independent-proof/flow.py <project> <empty work folder>
sh diagnostics/independent-proof/job_end.sh <clone of a project> <empty work folder>
python3 diagnostics/independent-proof/live_check.py prepare <throwaway project>
python3 diagnostics/independent-proof/live_check.py run <claude program> <throwaway project> <output file>
```

The files of this folder:

- `make_trial.py` generates a project that has a reportable row.
- `flow.py` and `job_end.sh` each run once on a project of the code before the change and once
  on a project of the code after it.
- `as_agent.py` sends one call through the hooks of a project as an agent of a given type.
- `fakebin/` holds the stand-ins for the three Slurm commands.
- `live_check.py` needs a Claude Code program that is signed in, and a project that can be
  thrown away.
