# Guide: how the template works

This guide holds the details behind the [README](../README.md): what each setup route asks
and produces, how the work proceeds, what a generated project contains, and what has been
tested.

## Two ways to start

You start either from an empty folder or from a folder that already holds your work. Both
routes begin with the same conversation, and the agents start reading and searching only
after it.

| | Route 1: an empty project | Route 2: an existing code folder |
| --- | --- | --- |
| Choose it when | You start a new project in a new, empty folder | The folder already holds your code, documents or results, under git |
| What you do first | Paste one line into a new Claude Code session | Paste one line into a new Claude Code session in the folder, then type `/onboard` in a new session |
| Then | The first conversation, below | The same conversation; after it, `/adopt` reads the folder and fills in your path with what it already holds |
| How well it works today | The conversation worked well in the trials so far. Drawing the map during it was added on 2026-12-17 and has not yet run in a live session | The conversation and the map were added to this route on 2026-12-17 and have not yet run in a live session |

### The first conversation, on both routes

The first aim of setup is a clear picture of the path from where you are to the end goal,
drawn as a mind map, `docs/notebook/plan.html`. You build it with the agent in a
conversation, and you keep using it afterward. It is the map that the planning session works
from, and it updates itself as the plan, the steps and the runs change. `/onboard` runs the
conversation in this order:

1. It asks whether the end goal is right, and what result would show it wrong.
2. It asks what you already have in mind: steps, methods, an order, doubts, files, papers.
   Rough notes in any order are fine. In an existing folder, the agent reads nothing of the
   folder before this, so that the path comes from your goal and your approach and not from
   whatever the folder happens to hold.
3. It writes your notes back as a short plan, with separate lines of work where parts do not
   need each other, and draws that plan on the map. It asks one question at a time about what
   would change the plan, and draws the map again after each change until you are happy with
   it.
4. When you are unsure about a step, it does not press you for a decision. It settles on a
   first version with you, marks that step "To revisit" on the map, and points the first
   reading and searches at it.
5. It asks for the budget: where the work may run, how much it may use, and which literature
   tools you have.

You set the pace. The conversation can take as many turns as you need, or a session of its
own. When you stop, the agent commits your notes and the map, and the next session continues
from them. Only after step 5 do subagents read your material and search the literature, or,
in an existing folder, does `/adopt` read the folder. The agent then draws the map again
with what was found, says what happened to each step marked "To revisit", and asks you to
confirm the path. A point that only a run can settle stays marked, becomes an early step of
the plan, and comes back to you when its result is in. Last, `/onboard` asks about the
machine and the resources that the agent may use.

### Route 1: an empty project

**First line.** Open a new Claude Code session in the folder where you keep your projects,
and paste this line. It installs the latest release:

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/main/SETUP.md and follow it step by step.
```

The route then runs in four sessions. Each one commits its files, and the next one starts
from those files rather than from the earlier conversation.

| Session | You type | The agent asks | What comes out |
| --- | --- | --- | --- |
| Setup | The line above | What the project is about. It then offers wordings for the title and the end goal, and proposes the folder, the field, the author and the Python version in one short list for you to accept or change. Last, whether to connect GitHub now or later, and whether to open later sessions in the project folder or in the folder around it | The project folder with its tools installed and a first commit. The license stays undecided until you first share the project. [SETUP.md](../SETUP.md) lists each step |
| Setup of the plan | `/onboard`, in a new session | The first conversation above. Subagents then read your material and the literature, and the agent proposes three to six parts until you confirm them and redraws the map | **The plan map, `docs/notebook/plan.html`**, as an outline of the path, published as a private page that takes comments; `docs/plan/README.md` with the goal and its parts, your own plan, the lines of work, the budget and your decisions; `docs/plan/prior-work.md`; `docs/plan/exploration.md`; the untracked `.local/environment.json` |
| Planning | `/plan-project`, in a new session | Whether the path on the map still holds, one question at a time. Then the open decisions, and your approval of the tasks and their resources, which you give by answering `Approve` to one question | The plan map with every step worked out; `docs/plan/PLAN.md` with the tasks, each with its endpoint, folders and budget, and with each step's done-condition and expected outcome; a deeper `docs/plan/prior-work.md` |
| Implementation | `/work`, in a new session. One session can work through a task, or through the plan from a goal (`docs/long-runs.md`) | Nothing inside an approved task, unless the agent has to stop. At the endpoint, your acceptance of the task against its report | One reviewed branch per row, its record in `docs/plan/steps/`, entries in `memory/`, and the research map with the step's runs and verdict |

Your approval covers each task as its row of the `## Tasks` table reads. Inside an approved
task the tool locks the expectation of a step before the work starts, so no step waits for a
second approval.

**Running the setup commands yourself.** These install the latest release. For the changes
that are not released yet, add `--vcs-ref dev` after `copier copy`.

```bash
uvx copier copy gh:KSUN63/research-agent-template my-project
cd my-project
git init
uv sync --all-extras
uv run pre-commit install
git add . && git commit -m "chore: generate from template"
```

Copier asks for the project title, the project slug, the package name, the end goal in one
sentence, the domain, the author's name and email, the Python version and the license. The
license can stay `undecided`. To record it later, commit your work and run
`uvx copier update --vcs-ref=:current: --defaults --data license=MIT` with your choice.

### Route 2: an existing code folder

This route keeps your work and adds the template around it.

**First line.** Open a new Claude Code session in the folder and paste the line from the
[README](../README.md). The agent follows [SETUP-EXISTING.md](../SETUP-EXISTING.md): it asks
which folder to use, whether to work on a branch or a copy, and how to keep your own files,
adds the template, puts your files back as agreed, and commits. To do it by hand instead,
commit your work first; for a first trial, use a copy of the folder.

```bash
cd my-existing-folder
git status            # commit anything open first
git switch -c chore/adopt-research-agent-template
uvx copier copy gh:KSUN63/research-agent-template .
```

Copier asks the same questions as in route 1, and a rough end goal is enough here, because
`/onboard` asks you to restate it. Copier writes over `CLAUDE.md`, `README.md`, `.gitignore`,
`pyproject.toml` and sometimes `tests/conftest.py`. Keep your own `README.md`. Keep the
template's `CLAUDE.md`, and paste your earlier one under a heading "Notes from before the
template" at its end. For `.gitignore` and `conftest.py`, keep yours and append the
template's lines, and merge `pyproject.toml`. Then commit by explicit path, not with
`git add -A`. [ONBOARDING.md](../ONBOARDING.md) walks through these steps in detail.

**Then start a new session in the folder and type `/onboard`.** It holds the first
conversation above and draws your path on the map. Then it hands over to `/adopt`, which
asks, one topic at a time:

1. which parts of the folder to read, when the folder is too large to read whole, and
   whether it may run your tests, with how long they would take;
2. whether the goal as found in your documents matches the goal in your own words;
3. which of the broken things it found to fix first;
4. what the cleanup covers, which is always row 0 of the plan: superseded documents move to
   `docs/archive/`, CI passes from the first push against a baseline of the findings that
   already exist, and pre-commit is installed. It changes no behavior of your code;
5. whether the parts make sense. They follow your plan, and the agent lists each change that
   the folder or an independent critic forced, with its evidence. Each open item of the old
   roadmap then goes to a part, the task queue, or out of scope;
6. whether to search the literature first, and which folders hold your code, so that the
   safety checks watch them.

`/onboard` then draws the map again, with the cleanup as row 0 and the fixes that you chose
right after row 1. Each step's line says what the folder already has for it: done, partly
there, broken or missing. It asks you to confirm the path, and then asks about
the machine and the resources. `/plan-project` and `/work` run as in route 1. The plan starts
with the cleanup row 0, then the tests and CI, then the fixes that you chose first, then the
rest of your path.

**What comes out.** `docs/plan/adoption.md` holds what was read and not read, and your path
filled in with what the folder already has for each step. It also holds the goal and the
roadmap as found, with each item done, open, abandoned or `not-verified`, what looks broken
and what looks superseded, an independent critic's comments with answers, and what you
agreed. Your own plan, the lines of work, the budget, the goal and the agreed parts go into
`docs/plan/README.md`, and the items sent to the queue into `docs/plan/queue.md`. The file
`pyproject.toml` lists your code folders, and `.local/environment.json` records the machine.
The plan map, `docs/notebook/plan.html`, holds the path as an outline.

### Known limits, on both routes

- The plan map does not show earlier work as nodes of its own. On route 2, the line of each
  step says in words what the folder already has for it.
- Rows whose folders do not overlap run side by side only up to the number that you approved
  with the plan. Without that approval one row is in work at a time.
- A plan without a `## Tasks` table works row by row. You then approve and accept each step
  record by itself, with the agent's question or with a command in a terminal of your own.
- No live session has tried the approval of tasks with one answer. The
  [notes of v0.1.0](releases/v0.1.0.md) list what was tried in a live session and what was not.
- In the desktop app, start project sessions without the worktree option, because the safety
  hooks then look at the main checkout and not at the worktree.

## How the work proceeds

<p align="center">
  <img src="assets/workflow.gif" width="100%"
       alt="Animation. You approve a task with one answer. Three steps then go around five stages without you: the agent registers the expectation, works and records the result, another agent and a tool supply the proof, and the agent writes the analysis with a verdict. You accept the task once, and approve the next task. Next to it, hypotheses are confirmed or contradicted one after another while a gauge climbs toward the end goal.">
</p>

Every project starts from one end goal: a sentence in `CLAUDE.md` that a result could show
to be false. The plan cuts the path to that goal into tasks. Each task has an endpoint that
you can check, the folders that it may change and a budget, and you approve the tasks with
one answer.

Inside an approved task the work advances in small steps that do not wait for you. Before
each step, the agent writes what it expects and what each possible outcome would mean for
the plan, and the tool locks that expectation before any work starts. After the work,
an agent that did not do the work files the review, and a tool runs the command behind each
reported number again. The agent then judges the result against the locked expectation as
confirmed, contradicted or undecided. It may add, reword and drop rows of the task, and it
records each decision with its reason in `docs/plan/task-log.jsonl`.

The agent stops and asks you in the six cases that `docs/rules/sequencing.md` 5.8 lists. Three
of them are a change to the text of the task, a budget that is used up and an endpoint that
cannot be reached. At the endpoint you accept the task once, against a report of every
result, every dropped row and every recorded change.

A contradicted result is as useful as a confirmed one, because it rules out an approach and
narrows the next hypothesis. Findings and failed attempts collect in `memory/`, and every
shared report restates the end goal and ends with a re-evaluation against it. Only you
change the end goal, and each change is logged in `docs/plan/README.md`.

<p align="center">
  <img src="assets/hypothesis-map.png" width="100%"
       alt="An illustrated project. Hypothesis H1 is confirmed, H2 is contradicted and ends in a dead end, a revised H2 is confirmed, and H3 is open on the way to the end goal. An exploratory finding branches off and leads to a proposed step. A chart below shows the distance to the goal falling after each result.">
</p>

## Audience

Graduate students and scientists who write research code with Claude Code, alone or in a
small group, and who run part of it on a cluster.

| Item | Assumed |
| --- | --- |
| Agent | Claude Code. The rules are plain Markdown; the hooks and the skills need Claude Code. |
| Language and tools | `uv`, which installs the project's Python (3.11 to 3.13 were verified); a system `python3` of 3.9 or later, which runs the tools and the hooks; `git`; GitHub with GitHub Actions, or `tools/local_ci.py` without a remote |
| System | Linux or macOS. Windows is untested. |
| Domain | Computational chemistry (default), machine learning, or general research software |

## Contents of a generated project

| Part | Purpose |
| --- | --- |
| `CLAUDE.md` | The end goal, the rules that are breached most often, the stages of a step, the never-do list and an index of the rules. It is the only instruction file that loads in every session, and it is at most 150 lines |
| Seven rules in `docs/rules/` | Endpoint contracts; the size of a change and of a pull request, and what to test; the working method; the order of the work; memory and data; coding conventions; the writing style. They are read when the work needs them, so they cost no context in a session that does not |
| Domain rules | What a contract states in the field, additional failure cases, what is never guessed |
| Eighteen skills in `.claude/skills/` | `/onboard` with `/adopt` for an existing folder, `/plan-project` with `/survey-prior-work`, `/work`, and the stages of one step, including `/register-step` before the work and `/reevaluate` after it; `/verify` for the proof that the project works; `/notebook` for the research map; `/unslop` for plain prose |
| Seven agents in `.claude/agents/` | The agent `row-worker` owns one ticket of the approved plan in its own worktree. The agent `independent-reviewer` reviews a component that it did not write, and `result-verifier` computes the reported values a second time. The agents `plan-critic` and `roadmap-critic` comment on a draft plan and on what `/adopt` wrote, before you decide. The agent `literature-scout` searches prior work, and `plain-reader` reads a page as a busy reader who did not write it |
| Hooks in `.claude/hooks/` | The guards before a tool call are the phase and step gate, the frozen-value guard, the guard of committed tests and checks, the step record guard and the guard of the proof. The guard of the proof admits a filed review only from the reviewer agent. The three guards that protect a result block the tool call when they cannot run. Other hooks record your answer to an approval question, lint after an edit and rebuild the map. Before a turn ends, hooks run the fast `tools/verify.py` and ask for the review record and the analysis |
| `tools/` | The records: attempts, user feedback, step records, the task queue, runs, the data manifest and the machine. The views: the research map, its plan page and the folder survey. The checks: large files, frozen values and the local CI. The tools `approve.py`, `tasks.py` and `waiting.py` hold the approvals, the decisions inside a task and the list of what waits on you. The tools `verify.py`, `review.py`, `recompute.py` and `scheduler.py` hold the proof: whether the project works, the filed review, each reported number run again, and the end state of a Slurm job. For an existing folder, it also holds the archive of superseded documents and the baseline that lets CI pass on the findings the folder already had; that count may only fall. |
| `docs/plan/approvals.jsonl`, `docs/plan/task-log.jsonl` | Every approval as a dated entry, and each decision that an agent made inside an approved task. Both files only grow, and the first entry creates each of them |
| `docs/plan/queue.md` | Work that an agent found or thought of and that no current step needs; the user promotes or drops each item in a planning session, and only an item that blocks is raised at once |
| `docs/long-runs.md`, `tools/tickets.py` | One session works through the plan from a goal with a budget. A tool states which rows to dispatch, up to the cap, each with its own agent and worktree; a wait for a job costs no turns, an answer or a follow-up goes back to the same agent, and each row leaves a handoff note |
| `docs/plan/steps/` | One record per step in a fixed format: the investigation, the assumptions and the expected outcome, locked before the work; then the result, the analysis and the proposed changes to the plan |
| `memory/attempts.jsonl` | What was tried, what was observed, what was learned; failures included |
| `memory/feedback.jsonl` | What the user said about how to work; a note given three times becomes a permanent preference that every session reads before it asks a question |
| `memory/runs.jsonl` | Each run of a step, registered before it starts, with its purpose, place, cost and result |
| `docs/notebook/index.html` | The research map: each planned step, its runs and each attempt is a node, and clicking one shows what was expected, the conclusion and the evidence; built from the records by `tools/notebook.py` |
| `docs/notebook/plan.html` | The plan at a glance, as a subpage of the research map. It draws the end goal, its parts and every plan row as a mind map whose nodes open the row's gist and take comments. `tools/plan_map.py` builds it from `PLAN.md` and refuses a plan with a row that it cannot show. |
| `docs/playbook/` | Short how-tos for procedures that worked and would help again; the user decides which become skills |
| `memory/PROJECT.md` | The long-run summary of the project, kept apart from notes on one machine (`.local/notes.md`); a deliverable |
| `docs/plan/prior-work.md` | What is already published or implemented, found by subagents during planning and cited by the plan rows |
| `data/manifest.jsonl` | Size, SHA-256 and source of each data file; the files themselves stay out of git |
| `contracts/` | A generated registry of what each endpoint takes, returns and does on failure |
| CI and pre-commit | Every check also runs outside Claude Code |

## Updating a project

```bash
copier update
```

Copier updates to the latest release. A project that was made from v0.0.2 then follows the
five steps in the [notes of v0.1.0](releases/v0.1.0.md). Until you have confirmed its earlier
approvals there, its plan reads as not approved. `copier update --vcs-ref dev` takes the changes that
are not released yet. In a project that was made from `dev`, use that command until the next
release. The plain one stops there with "Downgrades are not supported", because the latest
release is older than the project's version.

Without `--vcs-ref dev`, Copier takes the latest release, which is the latest tag and the state
of the `main` branch. Changes for the next release collect on the `dev` branch. The "Use this
template" button of GitHub does not work for this repository, because it copies the files
without filling them in. Use `copier copy`.

## Developing the template

```bash
uvx --with copier --with pytest pytest tests/test_generate.py -v
```

The test generates projects for three package names, three domains and three Python
versions, runs each project's own checks, checks that invalid answers are refused, and
checks that `copier update` applies a change. A change to `template/` or `copier.yml` is not
finished until it passes.

A new feature is tried in `diagnostics/<feature>/` before it is merged into `template/`. The
folder stays afterward so that the run can be repeated. `diagnostics/step-records/` walks one step
through registration, approval, a contradicted result, analysis and acceptance in a
generated project. Its recorded output is in the tag `v0.0.2`.

Every change is made on its own branch, cut from `dev`, and reaches `dev` through a pull
request. A release is a pull request from `dev` into `main`, followed by a tag such as
`v0.1.0` and a GitHub release. Only `main` and `dev` stay on GitHub; a branch is deleted
once its pull request is merged.

`python3 -m benchmark run` plants 45 faults and 8 honest actions in a generated project and
counts what the template refuses (`benchmark/README.md`).

## Status

| Item | State |
| --- | --- |
| Generated projects pass lint, types, registry checks, pre-commit and their tests | verified on Linux arm64 and macOS arm64, Python 3.11 to 3.13, Copier 9.19 |
| Invalid answers are refused; `copier update` applies a change | verified |
| Step records: the tool, the guard, the gate on `src/` and the gate at the end of a turn | verified as subprocesses: `template/tests/` and the 28 decisions of `git show v0.0.2:diagnostics/step-records/output.txt`, on macOS arm64 |
| `/plan-project` with `/survey-prior-work` and the `literature-scout` agent | ran once in a live planning session on 2026-11-29: six scouts, 26 entries, a plan of 5 steps. `diagnostics/skills-trial/` holds the report and the 16 problems it found; 12 led to edits, and the edited skills have not run again. |
| `/work` with `/register-step`, the gate on `src/` and `/reevaluate` | ran once in a live implementation session on 2026-11-29, on one step of a trial project, with an agent session approving in place of the user. The trial found two defects in the tool and the guards, which are fixed and tested. `reevaluate_gate.py` had no reason to block there, so its block is verified as a subprocess only. The skills as edited after the trial have not run again. |
| Workflows on GitHub Actions | verified for Template CI on 2026-11-29: [green on `main`](https://github.com/KSUN63/research-agent-template/actions/runs/46181683243) at commit `511e182`, and [red on a deliberately failing test](https://github.com/KSUN63/research-agent-template/actions/runs/46351377418) in the generation step. The workflow of a generated project has not run on GitHub. |
| Hooks and skills inside a Claude Code session | Seen in live sessions before v0.1.0: the run loop with three agents at once, two real Slurm jobs, and a review by an agent that did not write the code. The gate at the end of a turn, the lock on committed checks and a guard that cannot be imported were seen as well. The [notes of v0.1.0](releases/v0.1.0.md) name the folder of each trial |
| Approval of tasks with one answer; the independent proof in its final form; a goal in the VS Code panel | `not-verified` in a live session. Each is tested by script |
| The fault benchmark, on the code of v0.1.0 | It catches 41 of 45 planted faults, 26 of them before the change is written, and refuses none of 8 honest actions. On `dev` on 2026-12-30, before the changes to approvals and to the proof, it caught 30 of 45 (`benchmark/`) |
| One real project through setup, planning and one step | One existing folder went through setup, planning and its first row, on a copy ([ONBOARDING.md](../ONBOARDING.md)). `not-verified` for a project that starts empty |
| Use by a second person from this README alone | `not-verified` |
| macOS | `tests/test_generate.py` passes on macOS 27.2 arm64. The notes of v0.1.0 do not state on which system each live session ran. |
| Windows | untested, not supported |
