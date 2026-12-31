# Proposal: the proof of success does not come from the agent that did the work

This is the proposal for item L40 of `plan.md`, written on 2026-12-30. It is a record of what
was proposed, and it is not a plan. Nothing under `template/` is changed until the owner has
chosen.

## What the owner chose

On 2026-12-30 the owner chose the three recommended options: 1C for the review record, 2C for
the reported number, and 3A for the end of a job. The text below is the proposal as the owner
read it.

## What I recommend, and what I ask you to decide

I recommend one option for each of the three gaps, and I ask you to confirm or change each
choice.

1. **The review record.** The reviewer files its own record with a command that a hook admits
   only from a reviewer, and the tool prints the reviewer's brief from files (option 1C).
2. **The reported number.** A tool recomputes each reported number from the recorded output
   for every row that reports one, and a fresh agent recomputes it for reportable rows
   (option 2C).
3. **The end of a job.** The ticket tool reads the end state of a Slurm job from `sacct`, keeps
   it with the job id, and the run record refuses the outcome `done` for a job that the
   scheduler reports as failed (option 3A).

Together these add one command to each review, one run of the analysis commands for each row
with a number, and one more subagent for each reportable row. The figures for agent time below
are my estimates, because no trial has measured them yet. The second phase measures them in
`diagnostics/independent-proof/`.

The work under `template/` starts after the pull request of item L39 is merged into `dev`,
because both items change `tools/step_record.py`, the guards and their tests.

## What the code does today

I read the code on `dev` at commit 4ae1e12 and the probes of the review. The three findings
hold as the review states them.

| Gap | What the code does | Where |
| --- | --- | --- |
| Review record | `end` accepts any committed file in `docs/reviews/` that holds the line `reviewed-state` with the present hash and a line `reviewed-by` with a name that is not the ticket's agent. The skill tells the author to write both lines, and the author also writes the reviewer's prompt. | `tools/tickets.py`, `_unreviewed` and `_other`; `.claude/skills/review-component/SKILL.md`; probe `subagents/a_review_record.py` |
| Reported number | The Result section of a step record is free text. The only check is that a setup record holds a fenced code block. No tool or agent runs a command again, and the reviewer receives the contract and the code, and not the registration or the result. | `tools/step_record.py`, `state` and `holds_output`; `.claude/agents/independent-reviewer.md` |
| End of a job | `over` runs `squeue -h -j <id> -o %T` and reads an empty answer as "over". `wake` then prints one sentence for every end state and erases the job id from the ticket. No file under `template/` names `sacct`. `runs.py finish --outcome done` takes any text as evidence. | `tools/tickets.py`, `Ticket.over`, `wake` and `_resume`; `tools/runs.py`; probes `slurm/01_job_states.sh` and `slurm/04_evidence.sh` |

## What Claude Code gives a hook about a subagent

Options 1B, 1C and 2B rest on these statements of the Claude Code documentation, which a
helper agent read on 2026-12-30 at <https://code.claude.com/docs/en/hooks> and
<https://code.claude.com/docs/en/sub-agents>.

- The hooks of the settings file also run for a tool call inside a subagent.
- The input of such a hook holds `agent_id` and `agent_type`, where `agent_type` is the name of
  the agent file, such as `independent-reviewer`.
- The event `SubagentStop` holds `agent_id`, `agent_type`, the path of the subagent's transcript
  and its last message, and a matcher can select it by agent type.

The documentation does not say from which version these fields exist, and it does not say
that `agent_id` is absent in the main session. No live session of this repository has shown
either. The first step of the second phase is therefore a live check. If the fields are not
there, option 1A still works, because it needs only the documented `SubagentStop` event.

## Gap 1: who writes the record of a review

| Option | What it does | What it closes | What it leaves open | Agent time (estimate) |
| --- | --- | --- | --- | --- |
| 1A | A hook at `SubagentStop` of the agent `independent-reviewer` computes the state of the work and appends a receipt. The receipt holds the agent id, the state and a hash of the reviewer's last message. `end` and the Stop gate count a review only when a receipt of the present state exists and its agent is not the ticket's agent. | A record without any reviewer, and a reviewer name that nobody has. | The author still writes the findings into the record and still writes the reviewer's prompt. The receipt shows that a reviewer ran, and not that it read this work. | None. The hook runs in well under a second. |
| 1B | The reviewer ends its work with `python3 tools/review.py file`, which writes the record itself: the state, the findings with their severity, and the list of what was tried. A hook admits this command only when the call comes from an agent of the type `independent-reviewer`, and the hook writes the receipt with the agent id. The author adds answers below the findings and cannot change them. | Everything of 1A, and also a finding that the author softens or leaves out. The severities become readable by a tool. | The author still writes the reviewer's prompt, so the author can point the reviewer at the wrong files or tell it the conclusion. | One more command in each review, a few seconds. |
| 1C (recommended) | Option 1B, and `tickets.py` prints the reviewer's brief from files: the contract, the changed files of the state, the tests, the end goal and the locked registration. A hook refuses the start of an `independent-reviewer` whose prompt is not that brief. | Everything of 1B, and the author's free text in the brief. | What a file cannot show: whether the reviewer worked carefully. A dispute over a finding is still settled by the author (SUB-10). | The same as 1B. The author saves the time of writing the brief. |
| Keep today's lines | Nothing changes, and the limit stays in the release notes. | Nothing. | The normal route stays the one that the probe used. | None. |

One limit holds for all three. The receipts are a tracked file, `docs/reviews/receipts.jsonl`,
so that they travel with the branch and appear in the pull request. A guard denies an agent's
write to that file and the check at commit time keeps it append-only, but a shell program that
the guards do not recognise (item L33) can still append a line. The change therefore moves a
false record from the documented route to a deliberate way around a guard. It does not make
one impossible. Item L39 has the same limit for approvals, and the two should use one guard.

## Gap 2: who recomputes a reported number

| Option | What it does | What it closes | What it leaves open | Agent time (estimate) |
| --- | --- | --- | --- | --- |
| 2A | The Result of a step record gets a table `Reported values`. Each line holds the name, the number, the command that prints it from the recorded output, and the output file. `python3 tools/recompute.py <row>` runs each command on the committed state. It compares the printed number with the reported one to the digits that the record states. It then records the commit, the command and a checksum of the output file. `end` and `accept` refuse a record whose number does not match. A record that reports no number says so in one line, which the person who accepts it reads. | A number that was typed wrongly, taken from an older run, changed after the review, or that no command reproduces. It also ties the number to a commit, a command and an output file (part of REG-9 and L30). | A command that is itself wrong or prints a constant, because the tool runs the author's command. Raw output that was made up. Numbers in `docs/reports/`. | The run time of the analysis commands once more, usually seconds to a few minutes, and no model time beyond filling in the table. |
| 2B | After the analysis, a fresh agent `result-verifier` receives only the locked registration, the command of the run and the paths of the raw output. It computes the number in its own way and files it with a command that a hook admits only from that agent, as in 1B. The tool compares its number with the reported one. | A wrong analysis: the wrong column, the wrong unit, a filter that drops rows, a command that prints a constant. | Raw output that was made up. It costs a subagent for each row, and two agents of the same model can make the same mistake (L12). | One more subagent for each row that uses it. I estimate the cost at about that of one review, several minutes and some tens of thousands of tokens. |
| 2C (recommended) | Option 2A for every row that reports a number, and option 2B only for reportable rows. | Both lists above, with the cost of 2B limited to the rows whose result is reported outside the project. | Raw output that was made up, and reports outside the step record. | 2A for each row, and one more subagent for each reportable row. |
| Keep today | Nothing changes. | Nothing. | No number in a record is checked by anything but its author. | None. |

Option 2A is also a first answer to open decision 6 of `plan.md`. The same tool could run the
done-condition command of a setup row and write its output into the record, in place of the
agent that pastes it. I would build that only if you say yes to decision 6, because it changes
how every setup row closes.

## Gap 3: who reads the end of a job

| Option | What it does | What it closes | What it leaves open | Agent time (estimate) |
| --- | --- | --- | --- | --- |
| 3A (recommended) | Once a job has left `squeue`, the ticket tool asks `sacct` for its state and exit code, and asks `scontrol show job` when `sacct` has no answer. The ticket keeps the job id and the end state after the wake. The wake message names the state. For a job that failed, timed out, was cancelled or ran out of memory, it says so first. The command `runs.py start` takes `--job <id>`. The command `runs.py finish --outcome done` is refused for a job whose recorded state is not `COMPLETED`. `finish` also refuses evidence that names a file that does not exist. | One sentence for every end state, a failed job that is recorded as done, a job id that is lost at the wake (part of RUN-5), and evidence that does not exist. | A wait with `--until`, which every scheduler other than Slurm uses, still has no end state. A cluster without accounting answers "not known", which the record then states. A job that completed and produced a wrong result. | None. One or two more scheduler calls for each job. |
| 3B | Every job runs through a wrapper, `python3 tools/runs.py exec R1 -- <command>`, which writes the command, the commit, the start, the end and the exit code into `runs/R1/`. `pause --run R1` waits for that file, and `finish` reads the exit code from it. | The end state for every scheduler and for a local process, and the command and commit of a run (L4, part of RUN-5 and REG-9). | A job that the scheduler kills writes no exit code, so the wait needs a deadline (L44) or option 3A beside it. Existing job scripts need the wrapper. | A few seconds for each submission, and a change to each job script. |
| 3C | Both. | Both lists. | A wrong result of a completed job. | As 3B. |
| Keep today | Nothing changes. | Nothing. | The agent that ran the job alone decides whether it succeeded. | None. |

I recommend 3A alone for this pull request, because the wrapper of 3B is the first part of the
scheduler adapter that item L45 proposes, and it is better designed there with the limits of
the machine record.

## What stays open whichever options you choose

These findings of section 3 of the review are not in this task, and I would name them as open
in `plan.md` with the reason.

- SUB-3: the files `.local/verified.json` and `.local/tickets/` are untracked and every agent
  can write them. This needs the same guard as the receipts, and it is better decided together
  with L39.
- MAP-4: a row whose Status cell says `closed` counts as finished without a step record.
- SUB-10: the author settles a finding that it disputes. Options 1B and 1C make the severities
  readable, so a later change could let `end` refuse an open critical finding.

## What changes for a project that already exists

| Choice | What a project sees after `copier update` |
| --- | --- |
| 1A, 1B or 1C | A review record that was committed before the update keeps counting for a ticket that had already ended. A ticket that ends after the update needs a receipt, so a review that is under way is run once more. `.claude/settings.json` gets one or two new hook entries, and a session in an outer folder runs `python3 tools/outer_folder.py install` again. |
| 2A or 2C | A closed record is not asked for anything. An open record of a row that is not a setup row is asked, at `end` and at `accept`, for the table or for the line that it reports no number. The registration and its hash do not change. |
| 2B or 2C | One new agent file, `.claude/agents/result-verifier.md`. |
| 3A | The ticket files under `.local/` get two new fields, and an older file without them keeps working. `memory/runs.jsonl` gets optional fields, and its older lines stay valid. |
| 3B or 3C | Job scripts are changed to call the wrapper. |

## Order of the work

1. A live check that a hook inside a subagent receives `agent_type`, recorded in this folder.
2. The exploration of each chosen option here, with a probe that fails on the code of today.
3. The tests in `template/tests/`, the tools and hooks, the rule text and the skills.
4. `plan.md`, the release notes for `copier update`, and the pull request into `dev`.

## What I could not verify for this proposal

- No live Claude session ran. The fields `agent_id` and `agent_type` are known from the
  documentation only, and the shell of this session does not have the `claude` command on its
  path.
- This machine has no Slurm. Option 3A can be tested here only against the fake `squeue` and
  `sacct` of the review's probes. The lag of `sacct` after the end of a job, and its answer on
  a cluster without accounting, stay unseen until a trial on a real cluster.
- The figures for agent time are estimates. No earlier trial in `diagnostics/` recorded how
  long a reviewer takes.
