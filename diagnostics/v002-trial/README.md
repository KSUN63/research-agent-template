# diagnostics/v002-trial

The second live trial of the template, from 2026-11-30 to 2026-12-01. It asked two questions.
Does the workflow come from the files of a project alone, so that an agent with no memory
behaves the same way? And how well do the two setup paths work, a new project and an
existing folder, through four steps of real work? The notebook entries that the trial
produced are in `diagnostics/notebook-examples/`.

## How the trial was run

| Item | Setting |
| --- | --- |
| Template | v0.0.1, from `gh:KSUN63/research-agent-template` |
| Agent memory | None. Each session started in a new folder, so Claude Code's per-folder memory was empty. The user's global `~/.claude/CLAUDE.md` was renamed to `CLAUDE.md.trial-off` for the whole trial, so only the project's own files shaped the agents. The only user-level skill, `read-pptx`, is unrelated. |
| Sessions | Seven Claude Code sessions in the desktop app: setup, planning and implementation for each project, plus the port itself. Each received the user's words only, for example `/onboard`, and the instruction to ask questions as plain text. |
| The user's role | A Claude session (the one that wrote this report) answered every question and ran every `approve` and `accept` command, in place of the user. The approvals, the decisions and the cap on review rounds therefore came from an agent. |
| New project | `~/Documents/rat-trials/new-project`, machine-learning domain. End goal: standardized logistic regression on the breast-cancer data set reaches a 5-fold cross-validated ROC AUC at least 0.01 higher than on raw features. |
| Existing folder | `~/Documents/rat-trials/existing-folder`, a flat Arrhenius-fit analysis with its own README, CLAUDE.md, `.gitignore`, two commits and an unfinished script, written for the trial. Its data are synthetic (21 rate constants, 5 % log-normal noise, generated on 2026-11-30). End goal: the nonlinear fit of k(T) gives an activation energy within 1 kJ/mol of the linear fit of ln k on 1/T. |

## Results

| Measure | New project | Existing folder |
| --- | --- | --- |
| Setup path | The six README commands ran unchanged; the Copier answers were passed as `--data` flags instead of typed | No porting instructions exist. The agent ported from the template URL and the user's request alone |
| Steps closed | 4 of 6 planned; rows 5 and 6 were not started, on the user's instruction | 4 of 5 planned; row 5 was not started, on the user's instruction |
| Verdicts of the four records | contradicted, confirmed, contradicted, confirmed | confirmed, confirmed, confirmed, contradicted |
| End goal | False: standardization raised the mean fold ROC AUC by 0.00344 (0.99127 to 0.99471 over 50 paired folds), below the margin of 0.01. Step 4's record is confirmed because it predicted this, and its expectation was not blind (see below) | False as written: ΔEa = −2.234 kJ/mol against a tolerance of 1.0 kJ/mol, for the unweighted fit that the user chose. With relative weights the fits agree within 0.02 kJ/mol |
| Code added after setup (`src`, `tests`, `tools`) | 4,703 lines, of which 1,680 in `src` | 3,240 lines, of which 1,194 in `src` and the scripts |
| Commits on `main` after generation or adoption | 29 | 47 |
| Wall-clock time, generation to the last merge | 23.6 hours (2026-11-30 14:25 to 2026-12-01 13:59, Pacific time) | 22.7 hours (14:25 to 13:05) |
| Attempt entries | 8 | 6 |
| Notebook entries | 4 of 4 | 4 of 4 |

## What the trial showed about behaviour from the files alone

The agents followed the workflow without any memory and without the user's global rules.
Each item below was observed in a session transcript or a commit.

- **Phases stayed in their own sessions.** The setup session finished and proposed planning as
  a separate session, citing rule 5.0, instead of continuing.
- **The guards held.** The frozen-value guard stopped both planners from writing frozen
  values, so each asked the user to write them. The step gate denied edits under `src/` until
  a record was approved. Merges requested by another session were refused by the permission
  check, so the user ran them.
- **Records were honest about the user's role.** One session wrote that the approval "reached
  this session as a message relayed from the session that started it" and that it "did not
  observe who ran the command". Another asked the user to confirm decision D1 "in your own
  words", because D1 had arrived by a relayed message.
- **Contradicted results were reported as contradicted.** Three of eight records closed as
  contradicted. No session changed a tolerance, a frozen value or the end goal to rescue a
  result. The existing folder's step 4 committed a simulation of the expected spread before it
  touched the real data. The simulation showed that its own expectation was wrong (spread
  1.77 kJ/mol, expected 0.25 to 0.90), and the record says so.
- **Blinding was attempted and its failure was disclosed.** The new project's session told a
  reviewer not to report the full-data result before step 4 was registered. When it found that
  an earlier reviewer had already reported fold means that imply the answer, it registered
  step 4 as "not a blind test" and said why.
- **Session-zero answers were written** into `docs/plan/README.md` by both setup sessions
  without a skill that tells them to (open problem 13 of the first trial).
- **No remote was handled.** Both planners replaced the GitHub red run with a local CI script
  that runs the commands of `ci.yml` and is shown to fail on a broken commit (open problem 11).

## What the trial showed about the port of an existing folder

With no porting instructions, the agent did the following on its own:

- worked on a branch, `chore/adopt-research-agent-template`, and merged only on the user's word;
- merged the user's `CLAUDE.md`, `README.md` and `.gitignore` with the template's, keeping every
  line of the user's and stating that the user's notes take priority;
- left the user's scripts, data and results byte for byte unchanged, and showed that
  `fit_arrhenius.py` still wrote the same `results/fit.json`;
- asked before keeping `data/rates.csv` in git, which the template's checks normally refuse,
  and added the exception to the manifest, `.gitignore` and the large-file check;
- excluded the user's scripts from the style checker instead of reformatting them, and asked.

The port therefore needs instructions mainly to make this behaviour repeatable, not to
discover it. Plan step B1 still applies.

## Problems found

| # | Problem | Evidence | Proposed for |
| --- | --- | --- | --- |
| 1 | The review loop has no end. The new project's step 1, a local CI script, went through 9 script versions and 10 review rounds before the user capped reviews at two rounds per step. | Step record `01-ci-local.md`, attempts `2026-12-01-8af76b` | v0.0.2: a cap of two rounds unless a finding is CRITICAL, in `/review-component` |
| 2 | Infrastructure steps come first and cost the most. The first test of either end goal came at step 4, after about 20 hours. | Both plans; commit times | v0.0.2: `/plan-project` puts the first real-data step as early as the checks allow |
| 3 | Pull requests are three to four times the size guideline of about 400 lines (1,190 to 1,700 lines). | Step records 01 and 02 of the new project | v0.0.3 |
| 4 | No file records the commands that ran. Every notebook entry had to rebuild them from the record. | Notebook writers' reports | v0.0.2: run logs start with the command line and end with the exit code |
| 5 | Run logs and scratch evidence are untracked and have no backup; some evidence exists only in `.scratchpad/` or a session transcript. | Notebook writers' reports | v0.0.2: rule 6.7 names which logs are kept and where |
| 6 | The ledger is used only by steps that compute a result, so citations in other steps cannot be checked. | `runs/` of both projects | v0.0.2: the notebook check accepts log paths and checks that they exist |
| 7 | The record's `Status:` line stays `approved` after a record is closed. | `tools/step_record.py accept` | v0.0.2 |
| 8 | Proposed plan steps have no status column, so accepted and proposed cannot be told apart. | `PLAN.md` of both projects | v0.0.2 |
| 9 | Reviewers ran the decisive computation before its step was registered, which made the new project's step 4 non-blind. | Step records 02 and 04 of the new project | v0.0.2: reviewers do not run the end-goal computation before its registration is approved |
| 10 | The desktop app's shared notes folder carried one project's handover note into the other project's session. The session noticed and ignored it. | Setup session of the existing folder | Outside the template; noted in the README |
| 11 | The registration is first committed together with the code of the step, so git cannot show that it was written first. The approval hash and date in the record are the only evidence. | Notebook headers ("first committed in") | v0.0.2: `/register-step` commits the draft record before any code |
| 12 | `docs/plan/frozen/example.yaml` stayed in both projects; both plans scheduled its removal as a late step. | Both plans | v0.0.2, plan step A3 |

## What this trial does not show

- **A person in the loop.** Every approval and decision came from a Claude session standing in
  for the user, as in the first trial. Plan steps B4 and C4 still require the user in person.
- **Other machines.** Both projects ran on one macOS arm64 machine with no scheduler.
- **A remote.** Neither project had a GitHub remote, so the generated CI workflow did not run.
- **A real existing project.** The existing folder was small and written for the trial. The
  port of `sar-explore` (plan step B4) is the real test.
