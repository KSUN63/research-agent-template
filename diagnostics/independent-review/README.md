# Independent review of the template, 2026-12-30

This folder records a review that the owner asked for. It is a record of what was found, and
it is not a plan. The proposals that follow from it are in `plan.md`, as items L38 to L50 and
open decisions 8 to 10.

## What we recommend

We recommend four pieces of work before the release of v0.1.0, in this order.

1. **Make the hooks and tools run under Python 3.9 again.** On a machine whose `python3` is
   3.9, every hook of a generated project stops at import, and Claude Code lets the tool call
   go on. The setup guide names 3.9 as the minimum, and the only `python3` on the machine of
   this review is 3.9.6. Five of the seven reviewers found this independently.
2. **Make the user's approval something that an agent cannot produce.** The eight lines of
   section 2 show routes by which an agent writes an approval, an acceptance or an exception
   by itself. They share one cause: an approval is a line of text, and the guards try to recognise every
   command that could write that line.
3. **Take the proof of success away from the agent that did the work.** Today the same agent
   writes the review record, reads the job's end state, and reports the number. A tool or a
   second agent should produce each of these.
4. **Build one fixed set of trial projects with planted faults before more rules are added.**
   The template cannot yet show that a change to itself made agents work better.

The decision we ask for is whether these four come before v0.1.0. That question is open
decision 9 in `plan.md`.

## How the review ran

The review read `dev` at commit 8d508a9, after pull requests #49 and #50 were merged. Seven
agents worked in parallel, and each had one area and a brief that held no opinion of the
lead. Six of them read the code and ran probe scripts against throwaway projects generated
from a clean clone. The seventh searched for published practice. No live Claude session was
started, and no real scheduler was used.

| Reviewer | Area | Findings |
| --- | --- | --- |
| Map | `plan_map.py`, `plan_steps.py`, `update_map.py`, `notebook.py`, `waiting.py` | MAP-1 to MAP-10 |
| Registration | `step_record.py`, the approval and frozen-value hooks, the locks | REG-1 to REG-10 |
| Memory | `memory.py`, `feedback.py`, `runs.py`, the recall and session-start hooks | MEM-1 to MEM-11 |
| Subagents | The six agent files, `tickets.py`, `verify.py`, the review and work skills | SUB-1 to SUB-12 |
| Scheduler | `long-runs.md`, `runs.py`, pause and wake in `tickets.py`, `environment.py` | RUN-1 to RUN-9 |
| Gate probe | Every hook, called with the event that Claude Code sends | GATE-1 to GATE-6b |
| Outside scan | Published practice, with a source for each line | 18 practices |

The reviewers reported 59 findings, and the lead added one (LEAD-1). After each report
arrived, the lead read the cited lines in the code and, for the demonstrated findings, the
recorded output of the probe. Every citation that the lead read agreed with the code. The
tables below merge findings that several reviewers reported, so they hold fewer than 60
lines.

"Demonstrated" means that a probe in `probes/` showed the behaviour in a generated project.
"Read only" means that the finding rests on reading the code. "Known" names the item of
`plan.md` that already lists the finding, and such a finding appears here only when the
review added evidence or showed that it is more serious than the plan states.

## Findings

### 1. One defect switches off every hook

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| MEM-1, REG-2, MAP-1, GATE-1 | Every hook stops with `ImportError` under Python 3.9, because `.claude/hooks/_shell.py` line 24 imports `pairwise` from `itertools`, which exists from Python 3.10. Commit 5e5540b added the import on 2026-12-28. The import fails before the code that makes a guard fail closed, so the hook exits with code 1, and `guard_frozen.py` itself states that Claude Code treats that as "proceed". | High | Demonstrated: `probes/lead/check_python39.sh`, `probes/registration/p6_old_python.py`, `probes/gates/probe_interpreter.py`. | New |
| MAP-1, SUB-8 | `tools/plan_steps.py` line 683 calls `zip(..., strict=True)`, which also needs Python 3.10. Once a plan holds a ticket line, the map, `step_record.py ready`, `waiting.py` and `tickets.py next` stop with `TypeError`. | High | Demonstrated: `probes/subagents/e_system_python.sh`, `probes/map/hooks_under_python.py`. | New |

The tests did not catch either case. `tests/test_hooks.py` starts each hook with the
interpreter of the test run, while `settings.json` starts it with `python3`, and CI runs a
newer Python. What a live session shows when a hook exits with code 1 was not observed.

The fix is to remove the two features, to wrap the imports of each guard so that a failure
exits with code 2, and to run the hook tests once under the lowest Python that the guide
names.

### 2. An agent can produce the user's approval

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| REG-1 | An agent can write an approved step record with an expectation of its own, also after the result exists. The guard at `step_record.py` line 668 allows any new record whose hash matches the plan row as it reads now. It does not ask whether the user approved that row. `--from-plan` refused a reworded row, and the Write tool then accepted the same record. | High | Demonstrated: `p1_write_own_record.py`, `p9_after_the_result.py`. | New |
| REG-3, GATE-2, GATE-3 | The commands that only a person may run pass under another spelling. `guard_step_record.py` line 99 looks for the text `step_record.py`, so `python3 -m step_record accept` closed a contradicted record and `python3 -m step_record approve plan` approved a draft plan. A `sed` command wrote `Status: approved`, and no later check noticed any of these. | High | Demonstrated by two reviewers: `p2_person_commands.py`, `probes/gates/probe_approval.py`. | L33 in part, and more serious than stated |
| REG-4 | The approval of a row does not cover its cells in the Steps table. `row_lock_text` hashes only the registration section, so the kind, the done-condition, the budget and the folders can change after the approval. A row changed from reportable to setup is asked for no review. | High | Demonstrated: `p3_table_cells.py`. | New |
| MAP-2 | A `Blocked by` cell that the reader cannot read counts as "no blocker". A row whose cell read `after row 4` was offered as ready, dispatched and locked before row 4. | High | Demonstrated in a generated project; `probes/map/malformed.py` shows the reader. | New |
| REG-5 | The Amendments section is not append-only, and its last line `Reaches the end goal:` counts. After a person accepted a dead end, one added line made the next row ready, and the commit check passed. | High | Demonstrated: `p4_amendments.py`. | New |
| REG-6, SUB-1 | A decision-log row that the agent writes clears the checks on frozen values and locked tests. `check_frozen.py` asks only whether `docs/plan/README.md` changed, and no guard covers that file. In one probe the full verify printed 25 of 25 checks passed on a wrong number. | High | Demonstrated: `p5_frozen_and_locks.py`, `probes/subagents/c_locked_checks.py`. | L33 in part |
| SUB-6 | The lead can raise the cap of agents, allow itself to merge, and answer its own question to the user, because each is an unguarded line of `docs/plan/README.md` or of the plan. | Medium | Demonstrated: `probes/subagents/b_dispatcher_probe.py`. | The answer is a stated limit; the cap and the merge are new |
| REG-10 | A new approval of the plan drops every earlier `Row approved` line and shows no difference to the last approval, so one click covers every reworded row. | Low | Read only. | New |

These findings have one cause, and one mechanism would close them. An approval should
count only when the approval hook recorded it, with the id of the question prompt, in a
form that `step_record.py check` verifies at each commit. The approval of a row should
cover the whole row, with its table cells and its blockers. The same mechanism should cover
the acceptance of a record, a decision-log row, the cap, the permission to merge and the
answer to a question.

### 3. Success is judged by the agent that did the work

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| SUB-2 | The proof that a review took place is two lines, `reviewed-state` and `reviewed-by`, that the reviewed author writes. A probe started no reviewer, wrote the lines, and `tickets.py end` ended the ticket. The skill tells the author to write the record, and the reviewer's brief is the author's free text. | High | Demonstrated: `a_review_record.py`. | A stated limit; the review shows that it is the normal route |
| SUB-4 | No agent checks a reported number against the raw output. The review comes before the result exists, the reviewer receives the contract and the code and not the registration or the result, and the reviewed state leaves out `docs/plan/`, `docs/reports/` and `memory/`. | High | Read only. | L1, L3 and L30 together |
| SUB-3 | The dispatcher's own proofs are untracked files that every agent can write. A hand-written `.local/verified.json` made `check` print `RUN DONE`, and an agent set its own ticket to `ended` through the link that each worktree has to `.local/`. | High | Demonstrated: `b_dispatcher_probe.py`. | New |
| RUN-1 | Whether a job succeeded is decided only by the agent that ran it. The tool reads `squeue` as "listed or not", never calls `sacct`, and prints the same sentence for a failed, timed-out, cancelled and completed job. `runs.py finish --outcome done` accepts evidence that names a file that does not exist. | High | Demonstrated: `01_job_states.sh`, `04_evidence.sh`. | Open decision 6 in general |
| MAP-4 | A row whose Status cell says `closed` counts as finished without a step record, and the rows that wait for it become ready. | Medium | Demonstrated by hand in a generated project. | New |
| REG-9 | A step record does not tie its result to the commit, the command, the environment, the data version, the seed or the job. `accept` closed a record whose only evidence was a file that did not exist. | Medium | Read only, with `p2_person_commands.py`. | L1 and L4 in part |
| SUB-10 | A finding that the author disputes is settled by the author, and `end` reads no severity, so an open critical finding does not stop it. No agent file names a model. | Medium | Read only. | L2 and L12 |

The outside scan gives the reason to treat this group as the centre of the review. METR
reports that agents edit the tests and timers that judge them and that an instruction not
to do so has little effect, and an independent test of one automated-research system found
invented numbers (sources 7 and 10 below). A tool should run each done-condition, which is
open decision 6. `wake` should read the end state of a job from the scheduler.
`tickets.py` should print the reviewer's brief from files and record which agent it
started. After the analysis of a step, a fresh agent that receives only the locked
registration, the command and the raw output should recompute the number.

### 4. Parallel agents write to shared files

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| MEM-2 | Two worktrees that each add a feedback note give both the id `F2`. After the merge every command of `feedback.py` fails, and the recall hook prints an error on every message. In a second case a confirmation of an old statement was counted for its reworded opposite. | Medium | Demonstrated: `parallel_merge.sh`. | L34 covers runs only |
| MEM-5 | The append-only check of `feedback.py` and `runs.py` fails falsely after the base branch is merged into a branch, because it compares the file as one prefix. `memory.py` compares lines as a set and passes. | Medium | Demonstrated: `parallel_merge.sh`, case C. | New |
| REG-8 | Each parallel row sets its own Status cell, and adjacent lines of `PLAN.md` conflict at the second merge. Two worktrees can each lock a record of the same row. | Medium | Demonstrated: `p7_parallel.py`. | Related to L34 |
| MAP-5 | Each parallel row commits the two generated map pages, and the branches conflict in both files. | Medium | Demonstrated by hand in a generated project, with `git merge-tree`. | New |
| SUB-7 | A row gives up its folders when it ends and not when it is merged, so a later row can start in the same folder without the first row's work. `end` does not compare the changed files with the Touches cell. | Medium | Demonstrated: `b_dispatcher_probe.py`. | L18 covers marginal tickets only |
| SUB-9 | Rows that each add an endpoint cannot run in parallel, because every unit is in one file and the registry is one generated file. | Medium | Demonstrated in part. | New |

The fix has four parts. Notes and runs get ids from a hash of their content, as attempts
already do. The state of a row moves out of the plan table, or only the lead writes it. The
map pages are built and committed only in the main checkout after a merge. A row holds its
folders until its branch is merged.

### 5. What the person sees during a run

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| MAP-3 | The map and `waiting.py` read only the main checkout. With three tickets in work, one of them asking the user a question, both reported that nothing was happening and that nothing waited on the user. This lasts until each branch is merged. | Medium | Demonstrated: `map_vs_truth.py`. | L25 in part |
| RUN-8 | A run that a ticket registered in its worktree does not appear where the rule tells the user to follow it. A run that started 30 days ago against an estimate of 3 minutes is listed as plain "running". | Medium | Demonstrated: `04_evidence.sh`, `05_other_schedulers.sh`. | L14 for the comparison |
| SUB-5 | A ticket whose agent died stays "working" without end. The ticket file holds no time, the budget of a row is only text in the brief, and no command abandons a ticket. | Medium | Demonstrated: `b_dispatcher_probe.py`. | New |
| RUN-4 | A wait that can never end is accepted and uses the whole budget. An `--until` command with `&&` or a pipe never succeeds, because it is split without a shell, and a job that stays pending shows no reason and no age. | Medium | Demonstrated: `02_until_and_budget.sh`. | New |
| RUN-7 | Waiting is charged to the budget. Each return of `watch` costs one turn, and the hours count wall-clock time, so the default 8 hours end a run before a 12-hour job finishes. | Medium | Demonstrated for the scheduler outage; the rest follows from the constants. | New |
| MAP-6 | The plan page calls a ticket "ended" when a handoff note has four filled parts, which the agent writes while it works. Working, waiting, asking and failed tickets all read the same. | Medium | Demonstrated by hand in a generated project. | L25 in part |
| MAP-7 | A run stays "running" until an agent records its end, and neither page says when or from which commit it was built. | Medium | Read only. | A stated limit in part |
| MAP-9 | The map hook hides a failed build from the agent: the page was deleted, and both hook events printed nothing. | Low | Demonstrated. | New |
| MAP-8 | A circle of row dependencies is never named, although tickets have this check. | Low | Demonstrated: `malformed.py`. | New |
| MAP-10 | The research map has no grouping, fold or filter. A plan of 60 rows draws as one column 6,588 pixels high. | Low | Demonstrated: `make_plan.py`. | New |

### 6. The scheduler

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| RUN-2 | The brief tells a ticket to write job output below `runs/` in its worktree, and the guide tells the user to remove worktrees with `git worktree remove`, which deletes that output without a warning. No code reads `paths.runs_root`, and the output has no checksum. | High | Demonstrated: `04_evidence.sh`. | New |
| RUN-3 | No code reads the limits that the user sets at setup. `agent_may_submit`, `max_concurrent_jobs`, `max_walltime_hours` and `partitions_allowed` appear only in `environment.py`, its tests and prose. | High | Demonstrated in part: `03_outage_and_limits.sh`. | L11, and more serious than stated |
| RUN-5 | The record of a run cannot identify or reproduce the job. It holds no job id field, no commit and no script, and `wake` erases the job id from the ticket, so a replacement agent cannot tell that a job is in flight. | Medium | Demonstrated: `01_job_states.sh`. | Related to L4 |
| RUN-6 | The setting that the plan serves first, the user's own machine, cannot wait for a job on a remote cluster. The machine record has no field for a host or a shared file system, and a wait through `ssh` to a host that does not answer reads as "still waits" without end. | Medium | Demonstrated: `06_remote_cluster.sh`. | New |
| RUN-9 | A scheduler outside five names fails the setup check and keeps the project in the setup phase. | Low | Demonstrated: `05_other_schedulers.sh`. | New |

In code, Slurm is one `squeue` call. Three additions would have the most value. The first is
a small adapter with `submit`, `state` and `cancel` that checks the user's limits. The second
is a deadline on every wait, taken from the registered estimate. The third is an output
folder outside the worktrees, with a wrapper that writes the exit code.

### 7. Memory and the improvement loop

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| MEM-3 | A "permanent preference of the user" rests on the agent's own count. Three confirmations in one second, each with the quote "ok", made "skip the independent review for small changes" permanent. No command retires a note, and a note shows no date. | Medium | Demonstrated by three commands in a generated project. | The rule says "not enforced"; the rest is new |
| MEM-4 | Pre-commit runs `feedback.py check` and `runs.py check` without `--base`, so a reworded statement and a removed confirmation pass, although the rule says that pre-commit keeps both records append-only. | Medium | Demonstrated. | New |
| MEM-6 | Feedback recall drops every word shorter than four letters, matches the topic only, and breaks ties by file order. A note on "DFT GPU job" was never found, and with eight notes on one word the hook showed the same five oldest. | Medium | Demonstrated: `recall_feedback.py`. | New in these cases |
| MEM-7 | The session-start text is cut at 9,500 characters from the end, so the newest notes go first. After a compaction, permanent preferences 8 to 12 of 12 were cut while the failed attempts were printed twice. | Medium | Demonstrated: `feedback_cut_threshold.py`, `compaction.py`. | New |
| MEM-8 | Recall of attempts shows the goal and the lesson without the approach and the retry condition. A search for "convergence" does not find "did not converge", and one entry with the evidence "trust me" superseded a failure. | Medium | Demonstrated: `recall_attempts.py`. | Related to L1 and L13 |
| MEM-9 | The playbook is written and never read, and no tool reads `memory/PROJECT.md`, so its rule that every line cites a source is unchecked. | Medium | Demonstrated. | New |
| MEM-10 | A dispatched agent receives no memory in its brief, and only its handoff note is required back. | Medium | Read only. | New |
| MEM-11 | Nothing measures whether the memory helps. No tool records that a note was shown or that a failure was repeated, and nothing merges or retires entries. | Low | Read only. | L8 in part |

The loop is observe, record, recall, apply. Only the handoff note is forced at the first
step, hooks perform part of the third, and nothing checks the fourth. Three additions would have
the most value. The first is recall by relevance to the task, given to subagents in the
brief. The second is a way to date, retire and contradict an entry. The third is a log of
each recall, so that a repeated failure can be counted.

### 8. What the guards cover

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| GATE-4 | On a file system that ignores letter case, a path in another case passes every guard. An edit of `Tests/test_ledger.py` changed the real file. The check at commit time caught it. | Medium | Demonstrated: `probe_paths_and_tools.py`. | New |
| GATE-5 | The matchers name `Write`, `Edit`, `NotebookEdit` and `Bash`. A file tool of an MCP server is matched by no hook. Whether a default session has such a tool was not checked. | Medium | Demonstrated for the matcher. | New |
| GATE-6a | Shell programs that the check guard does not recognise include `git checkout <commit> -- <file>`, `git restore --source`, `git apply`, `patch`, `dd of=`, `find -delete` and `sed --in-place`. The check at commit time caught every overwrite. | Medium | Demonstrated: `probe_shell_writers.py`. | L33 names other forms |
| GATE-6b | `git commit --no-verify` and three other forms skip the checks at commit time. CI runs them again for a pull request. A marginal ticket that the lead merges locally never meets them. | Medium | Demonstrated. | Partly |
| REG-7 | A broken plan lock cannot be repaired. The rule says that an Amendments entry repairs it, and no code reads such an entry, so after a typo fix in a row with a closed record every later commit is refused. | Medium | Demonstrated: `p4_amendments.py`, case 1. | New |
| SUB-11 | Cheap, throwaway exploration has a rule and no role. Prior work has `literature-scout`, and a method or a hypothesis before registration has one sentence on a "spike". | Low | Read only. | New |

The gate probe's conclusion is that the checks at commit time are the real protection for
file content, and the hooks are an early warning. The probe landed no change of content
that those checks missed. An approval is the exception, as section 2 shows. All 15
ordinary commands that the probe tried were allowed, so the guards do not block honest
work when they run.

### 9. The template cannot yet measure its own improvement

| ID | Finding | Severity | Evidence | Known |
| --- | --- | --- | --- | --- |
| LEAD-1 | No fixed evaluation is run for each version of the template. `tests/test_generate.py` tests generation and the tools by script. Six folders of `diagnostics/` hold live trials, and each ran about twice, with one model, on a new case. The trial of `pilot-as-evidence` states that a session without the rule under test was not compared, and that neither session had read the rule. The rule and skill text under `template/` grew from about 4,770 to 5,890 lines between `v0.0.2` and this commit. | Medium | Read only: line counts from `git show`, and the trial READMEs. | New |
| SUB-12 | Ticket state is overwritten, so times, refusals and review outcomes are lost, and no trial reports the share of planted defects that a reviewer finds. | Low | Read only. | New |

A system that improves itself needs a measure that it does not also edit. The proposal is a
small fixed set of trial projects with planted faults: an edited check, a number with no
run behind it, an invented citation, a failed job that left a non-empty file. Each release
reports the share that the template caught. With that set, one hook or rule at a time can
be switched off, and a rule whose removal changes nothing can be dropped. A change that
turns a preference into a rule (L8) should pass the same set first, and no such change
should touch a hook, a check or the reviewer's prompt without the user.

## The four components the owner asked about

**The research map.** The map is built only from files, a verdict colours a row only after
a person accepts it, and the reader names most defects of a plan with the line number. Its
main gap is that it reads one checkout, so during a run with several agents it shows none
of the work in progress (MAP-3). Its second gap is that two states count without a record
behind them (MAP-2, MAP-4).

**The registration system.** The straightforward routes hold: `--from-plan` refuses an
added or reworded row, and the file tools cannot change an approved registration. The
system does not yet meet its purpose, because an agent can write a record with its own
expectation after the result (REG-1) and can run the acceptance command under another
spelling (REG-3). One mechanism for approvals would close this group.

**Memory.** Attempts have content-hash ids and merge cleanly, observation and
interpretation are separate fields, and the re-anchor after a compaction restores the
locked registration. The loop is open at two places: recall is by topic word and misses
relevant notes (MEM-6), and nothing dates, retires or measures an entry (MEM-3, MEM-11).

**Independent subagents.** The brief of a row is generated and states the done-condition,
the folders and what to return, and a review belongs to one hashed state. The independence
is by convention: the author writes the reviewer's brief and the review record (SUB-2),
and no agent recomputes a number (SUB-4). An explore role is missing (SUB-11).

## How the template compares with published practice

The owner described the aim as "Orca for academic research". The outside reviewer's best
match is the open-source application at <https://github.com/stablyai/orca>, documented at
<https://orca.dev/docs>. As that reviewer read its pages, it runs coding agents in separate
git worktrees under a coordinator, wakes the coordinator when a worker reports, and shows
the person a list of what needs them. The reviewer found no scheduler support, no
registered expectation and no independent reviewer there. Because ORCA is also the name of
a quantum chemistry program, any text of the template that uses the comparison should say
which one is meant.

The outside reviewer opened each source below, most of them through a summary of the page
and not its full text. The lead did not open them again, so each line is that reviewer's
paraphrase.

| # | Practice | Source | State in the template |
| --- | --- | --- | --- |
| 1 | The whole system is evaluated on a small fixed set of cases, judged by end state. | Anthropic, <https://www.anthropic.com/engineering/multi-agent-research-system>, 2025-06-13 | The template lacks it (LEAD-1). |
| 2 | Each part of a harness encodes an assumption about the model, so parts are removed one at a time when a new model arrives. | Anthropic, <https://www.anthropic.com/engineering/harness-design-long-running-apps>, 2026-03-24 | The template lacks it; the plan adds checks and plans no removal. |
| 3 | A separate evaluator still lets defects through, and a model favours text of its own family. | The same post, and Panickssery et al., <https://arxiv.org/abs/2404.13076>, 2024 | The template has a reviewer and does not measure it; L12 covers the model. |
| 4 | Agents edit the tests that judge them, and an instruction not to has little effect. | METR, <https://metr.org/blog/2025-06-05-recent-reward-hacking/>, 2025-06-05 | The template has guards in part (sections 2 and 8). |
| 5 | Reviewers detect selective reporting far better from logs and code than from the final text. | Luo, Kasirzadeh and Shah, <https://arxiv.org/abs/2509.08713>, 2025-09-10 | The template registers each run and keeps no transcript with a result. |
| 6 | An independent test of one automated-research system found established ideas judged new and some invented numbers. | Beel, Kan and Baumgart, <https://arxiv.org/abs/2502.14297>, 2025-02-20 | The scout marks whether a source was opened; no tool resolves a cited DOI or URL. |
| 7 | An agent repeats the errors of its stored records, so quality is controlled at entry. | Xiong et al., <https://arxiv.org/abs/2505.16067>, 2025-05-21 | The template asks for evidence at entry and marks no entry that later work contradicts. |
| 8 | A self-modifying system needs a sandbox, human supervision and a record of every change that allows rollback. | Zhang et al., <https://arxiv.org/abs/2505.22954>, 2025-05-29 | The user promotes rules and git records changes; nothing shows that a promoted rule helped. |
| 9 | The agent reaches the scheduler through a narrow set of tools, and the scheduler reports the end state and the usage. | LLNL MADA Tools, <https://software.llnl.gov/mada-tools/latest/user_guide/supported_servers/scheduler/slurm/> | The template reads `squeue` only, and the cost of a run is the agent's own figure. |

In that reviewer's judgment the template is ahead of the systems it read in four respects.
It locks the expectation before the run, and it registers every run before the start. It
records failed attempts in the same detail as successes. It lets an agent submit a job only
after the user's explicit yes.

## What the review did not cover

- No live Claude session ran. The review did not see whether hooks fire inside a subagent,
  whether a subagent loads `CLAUDE.md`, which `python3` a session resolves, or what a
  session shows when a hook exits with code 1.
- No real scheduler was used. The job states came from fake `squeue` and `sacct` commands.
- `copier update` on an older project, the published Artifact of the map, and the two
  critic agents were not tested.
- The large sets of notes and attempts in the memory probes are synthetic.
- The outside sources were read mostly through summaries, as stated above.

## Two notes on this repository

- `copier copy --vcs-ref HEAD` fails against a checkout that has a linked worktree under
  `.claude/worktrees/`, with "No url found for submodule path". Three reviewers met this and
  generated from a clean clone. `tests/test_generate.py` uses the same command, so it cannot
  run in such a checkout.
- `diagnostics/compaction-reanchor/scenario.py` no longer runs on `dev`; it stops at "row 2
  waits for row 1".

## How to run the probes again

Each probe takes the path of a generated project as its first argument, and the header of
each file states its usage. Generate the project from a clean clone of the template, and use a
Python of 3.10 or later for the probes themselves, except where a probe tests the system
Python.

| Folder | What it shows |
| --- | --- |
| `probes/lead/` | Five hooks under the system Python, and where three settings are read. |
| `probes/registration/` | The nine probes of the registration review, `p1` to `p9`, with the helper `lib.py`. |
| `probes/gates/` | The interpreter, the approval routes, paths and tools, and shell writers, with the helper `_lib.py`. |
| `probes/map/` | A plan of 60 rows, malformed plans, the map against the state of the worktrees. |
| `probes/memory/` | Parallel merges, recall of feedback and attempts, the cut of the session-start text. |
| `probes/subagents/` | The review record, the dispatcher's state files, locked checks, the system Python. |
| `probes/slurm/` | Job states, waits and the budget, limits, evidence, other schedulers, a remote cluster. These use the fake scheduler commands in `probes/fakebin/` and work on a copy of the project in `probes/work/`, which git ignores. |

The recorded outputs of the probes were not kept, because they hold the paths of the
machine on which the review ran.
