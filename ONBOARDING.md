# Onboarding: how to work with the research agent template

This guide is for the person who runs a project with the template. It covers two cases: you
have a folder that already holds work and you want to see quickly where it stands, or you
are starting a new project. Both cases go through the same three sessions, and in each one
you decide and the agent does the reading, the searching and the writing.

## What you need once

| Item | Check |
| --- | --- |
| Claude Code of 2.1.358 or later, in the terminal or the desktop app. An older version cannot tell a hook which agent makes a call, so no review can be filed, and a version before 2.1.295 lets a tool call go ahead when a guard cannot run | `claude --version` |
| `uv`, which also provides `uvx` and Copier | `uv --version` |
| `git`, and a GitHub account if the project will run CI | `git --version` |
| A system Python of 3.9 or later, which runs the tools and the hooks; `uv` installs the project's own Python | `python3 --version` |

## The three sessions

Each phase runs in its own Claude Code session, and the files carry the result from one
session to the next. Start a new session for each phase; a session never depends on the
conversation of an earlier one.

| Session | You type | It ends when | What you do in it |
| --- | --- | --- | --- |
| Setup | `/onboard` | The goal, its parts and the path on the plan map are agreed and committed, and the machine record passes its check | Talk it through, one question at a time: the goal, what would show it wrong, what you already have in mind, and the budget. Adjust the map of your path until you are happy with it; only then do agents read and search. Then confirm the map with what they found, and answer the machine questions |
| Planning | `/plan-project` | You approve the tasks of the plan by answering `Approve` when the agent asks its one question | Check that the path on the plan map still holds, then read the literature summary, the tasks with their steps and the critic's comments, settle the open decisions, and approve the tasks |
| Implementation | `/work` | A task reaches its endpoint: each of its rows is tested, reviewed, recorded and committed, or dropped with a reason | Nothing inside a task that you approved, unless the agent stops and asks you. At the endpoint, read the report of the task and accept it |

## Case 1: an existing folder

The aim of the first session is a clear map of your path to the end goal, and then of where
the project stands on that path. The agent first asks for the goal and for how you would
approach it, and draws your path before it reads the folder. It then reads the folder, fills
in each step of your path with what the folder already holds, rebuilds the old roadmap, and
has an independent critic check both. It writes plans only and changes no code.

1. **Commit your work and make a branch.** For a first trial, work on a copy of the folder.

   ```bash
   cd my-existing-folder
   git status            # commit or stash anything open first
   git switch -c chore/adopt-research-agent-template
   ```

2. **Add the template.** Copier asks for the title, the project slug, the package name, the
   end goal, the domain, the author's name and email, the Python version and the license.
   Copier takes the latest release of the template. For the newest version, add
   `--vcs-ref dev` after `copier copy`. A rough end goal is fine at this
   stage, because setup asks you to restate it.

   ```bash
   uvx copier copy gh:KSUN63/research-agent-template .
   ```

3. **Resolve the files that already existed.** Copier overwrites `CLAUDE.md`, `README.md`,
   `.gitignore` and sometimes `tests/conftest.py`. Keep your own `README.md`. Keep the
   template's `CLAUDE.md`, and paste your earlier one under a heading "Notes from before the
   template" at its end. For `.gitignore` and `conftest.py`, keep yours and append the
   template's lines. Then commit by explicit path, not with `git add -A`.

4. **Start a session in the folder and type `/onboard`.** The first reply is short: the
   folder's size, the end goal as Copier recorded it, and one question about what the
   project should show. Nothing is written yet.

   **Talk through your path first.** The agent asks what you already have in mind; rough
   notes in any order are fine, and you may start from where the project stands today. It
   writes them back as a short plan, draws it on the plan map, and redraws it until you are
   happy with it. A step you are unsure of is marked "To revisit" and comes back with what
   the reading finds. Then it asks for the budget. Nothing in the folder is read before
   this, so the path follows your goal and not the old work. Take as long as you need; the
   conversation may be a session of its own.

5. **Choose what to read.** When the folder is large, `tools/survey_folder.py` says so, and
   the agent asks which parts to read. "Documents first" is a good default: it reads the
   plans and handover notes, then only the code they point to.

6. **Read the result, which is where the project stands.** `docs/plan/adoption.md` holds:

   | Section | Tells you |
   | --- | --- |
   | Read and not read | What the picture rests on, and what it does not cover |
   | The confirmed path, filled in | For each step of your path: what the folder already has, with evidence: done, partly there, broken or missing |
   | The goal as found | What the documents say the project is for |
   | The roadmap as found | Each item marked done (with evidence), open, abandoned or `not-verified` |
   | What looks broken | Failing or unreachable parts, each with a file and line |
   | What looks superseded | Documents that a later one replaces, and files that nothing reads |
   | Critique | The independent critic's comments, ranked, each with an answer |
   | Agreed with the user | Your goal, the fixes in the order you chose, and the parts |

7. **Answer the five discussions.** The agent asks about the goal, then which fixes come
   before new work, then what the cleanup covers, then the parts, then whether to search the
   literature. The parts follow your path, and the agent lists each change that the folder
   or the critic forced, with its evidence. With the parts, you give each open item of the
   old roadmap a destination: a part, the task queue, or out of scope. Planned features are
   yours to keep or drop; findings and finished work go to the queue. The cleanup is always
   row 0 of the plan, before any research row. It archives superseded plans, handoffs and
   drafts into `docs/archive/` with an index, and it installs pre-commit. It also makes CI
   pass from the first push against a committed baseline of the findings that already
   exist, and that count may only fall. It changes no behavior of your code.
   Record your goal in your own words; it replaces the provisional sentence in `CLAUDE.md`
   after the agent asks you.

8. **Confirm the map again.** The agent draws your path again. Each step's line says what the
   folder already has for it. The cleanup comes first as row 0, and the fixes you chose come
   right after the tests and CI of row 1. Adjust it until it shows
   your path.

9. **Answer the machine questions.** The agent looks for submission scripts you already use,
   then asks about the machine, the scheduler, the resources and the paths. Nothing there
   is guessed. The answers go to `.local/environment.json`, which is not committed.

10. **Check the closing commit.** Setup ends with one commit of the planning files and the map.
    Start a new session for `/plan-project`, which works out the steps of that map.

**To see where a project stands at any later time**, run these and open the map:

```bash
python3 tools/survey_folder.py                 # size, and the plan documents found
python3 tools/waiting.py                       # what waits on you, with the command that settles it
python3 tools/verify.py                        # does the project work? evidence and an exit code
python3 tools/step_record.py status            # the step records and their states
python3 tools/task_queue.py summary            # queued work, and what blocks
python3 tools/feedback.py summary              # what you told the agents about how to work
python3 tools/notebook.py build                # the research map, docs/notebook/index.html
```

## Case 2: a new project

1. **Generate the project.** The end goal is one sentence that a result could show false,
   for example "Method M reaches state S on system A at less than cost C".

   These commands install the latest release. For the newest version, add `--vcs-ref dev` after
   `copier copy`.

   ```bash
   uvx copier copy gh:KSUN63/research-agent-template my-project
   cd my-project
   git init
   uv sync --all-extras
   uv run pre-commit install
   git add . && git commit -m "chore: generate from template"
   ```

2. **Run `/onboard` in a new session.** Open it in the project folder. To open your sessions in
   the folder around it, where you may keep private files, run
   `python3 tools/outer_folder.py install` in the project first. `/onboard` asks what the project should show and what
   result would show it wrong. It then asks what you already have in mind; rough notes in
   any order are fine. It writes them back as a short plan, with separate lines of work
   where parts do not need each other, draws it on the plan map, and asks for your opinion on
   what would change it. It redraws the map until you are happy with it. A step you are unsure
   of is marked "To revisit" and comes back with what the first checks find. Nothing is
   investigated until you confirm that plan and give a budget. Subagents then
   explore your material and search the literature: what is established, the data sets and
   baselines, and the known failures. A short list shows what is finished and roughly how
   long is left. The agent brings back at most ten points for you to correct, changes your
   plan only where a finding forces it, and proposes three to six parts until you confirm
   them. It then draws the map again with what was found, for you to confirm.

3. **Run `/plan-project` in a new session.** It starts from the map of your path and checks
   with you that it still holds. It then searches the published work in more
   depth, writes `docs/plan/prior-work.md` and works out the steps, each with a done-condition
   that is a command. An independent critic, the `plan-critic` agent, reviews the steps before you see
   them: their size, their order, their registrations, and for an adopted folder whether
   every old roadmap item has a home. You read its comments with the plan and the
   estimated cost beside your budget, and settle the open decisions. The plan cuts the work
   into tasks, each with an endpoint that you can check, the folders that it may change and
   a budget. You approve the tasks by answering `Approve` to the one question that the agent
   asks. A message in the chat approves nothing.

4. **Run `/work` in a new session.** Inside a task that you approved, the agent starts each
   row without asking you again, and the tool locks the registration (the expectation of the
   step) before the work. The agent adds, rewords and drops rows, and it records each
   decision with its reason. It stops and asks you when the text of the task changes, when
   the budget is used up and when the endpoint cannot be reached. At the endpoint you accept
   the task once, with the agent's question, after you have read its report:

   ```bash
   python3 tools/approve.py            # lists what waits for you
   python3 tools/tasks.py report 1     # what you read before you accept task 1
   ```

   One session can also work through the whole plan from a goal, with up to three agents at
   once (`docs/long-runs.md`). A plan without a `## Tasks` table works row by row: you then
   approve the registration of a row that the plan does not state, and accept each result,
   with the agent's question or in a terminal of your own:

   ```bash
   python3 tools/step_record.py approve <row>
   python3 tools/step_record.py accept <row>
   ```

## What the agents do on their own, and what they bring to you

| Situation | What happens |
| --- | --- |
| The agent works inside a task that you approved | It adds, starts and drops rows without asking you, and each decision is an entry of `docs/plan/task-log.jsonl` with its reason. It comes back to you when the text of the task changes, when the budget is used up and when the endpoint cannot be reached |
| A result is reported | An agent that did not do the work files the review, and a tool runs the command behind each reported number again |
| The agent thinks of work that the current step does not need | It goes into `docs/plan/queue.md`. You hear about it only if it blocks the step. You promote or drop queued items in a planning session |
| You state a preference about how to work | The agent records it in `memory/feedback.jsonl`. After you give the same answer three times it becomes a permanent preference, which every session reads before asking you anything |
| A session stops before its phase is done | It writes `docs/plan/handoff.md`. The next session reads it first, so a fresh agent can take over from the files |
| The agent finds a procedure worth reusing | It writes a short how-to in `docs/playbook/`. You decide which ones become skills |
| A step closes | Its record, the attempts and the plan feed the research map. `/notebook` rebuilds `docs/notebook/index.html` and can publish it as a private Artifact |

## The research map

`python3 tools/notebook.py build` draws the plan as a clickable map. Each planned step is a
node, colored by its state and verdict, and each attempt hangs below the step it belongs
to. Clicking a node shows its question, its conclusion and the facts behind it, each with a
link to the file or commit that holds the evidence. The page is generated from the
repository's files, so it never holds anything the records do not, and the same files can
later be turned into slides or a report.

## Where everything is

| File | Holds |
| --- | --- |
| `CLAUDE.md` | The end goal and the working agreement for agents |
| `docs/plan/README.md` | The goal and its parts, and your decisions |
| `docs/plan/adoption.md` | For an existing folder: where it stood, and what you agreed |
| `docs/plan/PLAN.md` | The tasks that you approve, and their steps |
| `docs/plan/approvals.jsonl`, `docs/plan/task-log.jsonl` | Every approval as a dated entry, and each decision that an agent made inside a task |
| `docs/plan/steps/` | One record per step: what was expected, what happened, what it means |
| `docs/plan/queue.md` | Work that no current step needs |
| `docs/plan/handoff.md` | Where the last session stopped, when it stopped early |
| `docs/playbook/` | Reusable procedures that the agents found |
| `docs/notebook/index.html` | The research map |
| `memory/PROJECT.md`, `memory/attempts.jsonl` | What the project established, and every attempt, failures included |
| `memory/feedback.jsonl` | What you told the agents about how to work |
| `.local/environment.json` | This machine and its resources; not committed |

## Updating a project to a newer template

```bash
copier update
```

Run it on a clean working tree. Copier moves to the latest release, which is the latest tag,
and `--vcs-ref dev` takes changes that are not released yet. Copier merges the template's changes into your files and
marks any conflict. A project that was made from v0.0.2 then follows the five steps in the
[notes of v0.1.0](docs/releases/v0.1.0.md). Until you have confirmed the earlier approvals
with `python3 tools/approve.py adopt`, the plan reads as not approved and no row starts.

## A worked example: `sar-explore`, an existing folder

`sar-explore` is the example task for case 1. It is a computational chemistry project with
its own package outside `src/`, plans written before the template, and data that is not on
this machine. It went through setup and planning on a copy, and the steps below are what
happened there. Its plan and code stay in the copy and are not part of this repository.

| Where | What |
| --- | --- |
| The original | The project's own folder, on its own `main`, never touched |
| The copy | A separate clone of that folder, branch `trial/adopt-research-agent-template`, pushed to the project's private repository and not merged into its `main` |
| Its research map | `docs/notebook/index.html` in the copy, also published as a private Artifact for the user |

### What each session did

1. **The template was added on a branch.** `CLAUDE.md` was merged by hand (the template's
   version, then the project's earlier notes under "Notes from before the template"). The
   project kept its own `README.md`, `.gitignore` and `tests/conftest.py`, with the
   template's lines appended.
2. **`/onboard` and `/adopt` read the folder.** The folder was too large to read whole, so
   the user chose "Documents first": the plans and handover notes, then the code they point
   to. The session stopped before the end of setup and wrote `docs/plan/handoff.md`.
3. **A fresh session took over from the handoff alone.** It closed setup with the user:
   the goal in the user's words in `CLAUDE.md`, the fixes that come before new work, and the
   trial's limits as feedback notes (plans and small tests only, no heavy calculation).
4. **Planning produced a plan of 10 rows.** Each row has a done-condition that is a command,
   and the plan cites a literature survey for the rows that compare methods. The user pinned
   seven frozen values and approved the plan. The user then asked for a row 0 that retires
   superseded documents and removes files that nothing reads, before any other row. Adding
   it set the plan back to draft for a fresh approval. No step has run.
5. **The research map was built** from the first approved plan, before row 0 was added.
   Each node shows its done-condition until its step record and attempts exist. Rebuild it
   with `python3 tools/notebook.py build` to show the current plan.

### What the example taught the template

The example found several defects of the template, among them: the gates on `src/` do not watch a package elsewhere, such as the project's own package; no report
was ever produced; and evidence that points to nothing was accepted. The feedback notes of
the copy also recorded two preferences: stop at the done-condition instead of building
more, and approve at plan time rather than at each step. The template changes for both,
together with `tools/report.py` for the missing report, were merged into `main` on
2026-12-11. The first run of a locked plan then found four more defects, which are fixed too
(`diagnostics/run-findings/`).

### To continue the example

The plan was approved again with row 0, and row 0 closed on 2026-12-11 with a generated
report. Each later row runs in its own `/work` session. Rows that need the corpus or the paired data run only on the machine
that holds them. Start the session in the copy, never in the original.
