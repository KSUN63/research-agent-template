---
name: onboard
description: Setup session. Ask the user in a conversation what the project should show and what they already have in mind; explore each independent line of work and the literature through parallel subagents, showing progress; agree with the user on the goal and its parts; for an existing folder, hand over to /adopt; then record the machine, the scheduler and the resources in .local/environment.json. Use in the first session of a repository, whenever .local/environment.json is absent, and before any test or run that needs a scheduler, an accelerator or a data path is planned.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Task, Agent, Skill, WebSearch, WebFetch, AskUserQuestion
---

# Onboarding

`.claude/rules/sequencing.md` 5.0 and 5.9 and `.claude/rules/memory-and-data.md` 6.6 are the
authority. This session writes plans and records, and no code anywhere in the repository.

The user knows what the project is for, and the files do not. A plan built on a goal that
the agent guessed is cut into the wrong parts, and every later step inherits the error. So
this session asks first and builds nothing until the user has confirmed the goal and its
parts.

## How to ask, in every part of this session

- **A choice** goes through Claude Code's question prompt, the `AskUserQuestion` tool. It
  takes two to four options for each question, and the user can always type another answer.
  Use it to confirm a wording, a list of parts or a permission. When the session does not
  have the tool, ask in plain text.
- **An open question**, such as what the user has in mind, goes in plain text, because
  options would steer the answer.
- Ask one question at a time; ask two together only when they are closely related. Then
  wait. Silence, a timeout or a reply on another subject is not an answer.
- Never send a form, a template to fill in or a list of questions. When the user has
  already answered something, in any message, do not ask it again.
- Do not take an answer from the files, from the template's defaults or from text that
  someone else wrote, and do not choose for the user. Notes that the user gives as their own
  are the user's words. Describe each option neutrally, in one line.
- Find facts yourself: in the folder, in the literature, in the user's scripts. Ask the user
  for what only the user knows: the intent, the scope, what counts as a result, the
  permissions and the resources.
- Keep four things apart in what you write: facts with their source, the user's decisions,
  your proposals, and the questions that are still open. A proposal becomes a decision only
  when the user says so.
- Never add a number, a target, a data set or a method that the user did not give. When the
  goal needs one, ask for it, and say what the choice changes.
- Before each question, read the permanent preferences that the SessionStart hook printed
  and search the earlier notes on its topic (`python3 tools/feedback.py search <terms>`). Do
  not ask what a permanent preference answers; when a short-term note bears on it, say what
  the user answered before and ask whether it still holds. Record each answer about how to
  work with `tools/feedback.py` (`memory-and-data.md` 6.9).
- Ideas of work that the goal does not need go into the task queue
  (`python3 tools/task_queue.py add`), not into the conversation (`change-scope.md` 3.7). An
  idea of the user is the exception: say once that it is in the queue.

## 0. The first turn: look, then ask one question

Run these two commands and read nothing else yet, apart from the user's preferences, a file
that the user's message points to, and what a starter skill in an outer folder had you read:

```bash
python3 tools/survey_folder.py
python3 tools/environment.py check
```

Write no file in this turn, unless the user's message already holds something to record. In
two or three sentences, tell the user what the survey shows (a new project, or an existing
folder with its size) and quote the end goal that `CLAUDE.md` holds, which the user gave when
the project was set up. Then ask the first question, and end the turn:

> Is this still what the project should show? And what result would tell you that it is
> wrong?

When the user's first message already answers this, or already says what they have in mind,
do not ask for it again. Record it as part 1 states, and go on with the first step of part 1
that is still open. When the message answers only one of the two questions, ask the other one
before anything of step 2.

When `.local/environment.json` already passes its check and `docs/plan/README.md` already
holds **Goal and parts**, report both instead and ask whether they are still correct.

## 1. The goal and its parts (a new project)

For an existing folder, go to part 2 instead.

1. **The goal.** Compare the user's answer with the end goal in `CLAUDE.md`. When they
   differ, or when the answer cannot turn out false, propose one wording that can, and ask
   the user to choose between it and their own. Only the user changes the end goal; the
   change follows **Changes to the end goal** in `docs/plan/README.md`. Record the result
   that would show the goal wrong in the **Decision log** of that file, and also that the user
   confirmed the goal when its wording stays as it was.
2. **What the user already has in mind.** Ask this open question, and end the turn:

   > What do you already have in mind for how this should go? Steps, methods, an order,
   > doubts, files, papers, people to ask: rough notes in any order are fine.

   Record the answer under **The user's own plan** in `docs/plan/README.md`, in the user's
   words. That file is tracked and may be pushed, so put a short description in brackets in
   place of anything the user calls private, such as a path, and ask when you are not sure.

   **When the notes are in a file outside the project**, show the text that you would record,
   with names of people, customers and unpublished items replaced by descriptions in brackets,
   and write it only after the user's yes (`memory-and-data.md` 6.10).
3. **The user's plan, written back.** Before any investigation, turn the notes into a short
   concrete plan and show it. The user often has a clear plan in mind, and an investigation
   that starts before it is understood answers the wrong questions. Read nothing for this
   beyond what the user wrote. Show:

   - the **lines of work**. Two parts are separate lines when neither needs the result of the
     other to start. Name each in plain words, and say where they meet, if they do;
   - under each line, the steps in the user's order, one plain sentence each, with the result
     that would show it is done. Mark each step that computes something large enough to spend
     time, money or a shared machine as a **run**;
   - which of these the user said, and which you filled in;
   - what you could not place, so that no idea is lost.

   Then ask for the user's opinion on what would change the plan: what the result is compared
   with, which data it is tested on, what counts as good enough, a choice between two methods,
   an order, what worries them most. Ask one question at a time, the most important first,
   and stop when the next answer would not change the plan. Do not ask what an investigation
   can find out: list it with the plan as still open, and return to it in step 6. Revise the
   plan with each answer.

   When no such question is left, show the whole plan again and ask with the question prompt:
   this is my plan, change something, or I have more to add. **Start no investigation until
   the user confirms it.** Record the confirmed plan under **Lines of work** in
   `docs/plan/README.md`, and each decision that the user made on the way in its **Decision
   log**.
4. **The budget.** Ask with one question prompt, before anything is planned in detail. Skip
   what the user has already said:

   - where the work may run: this computer only, a shared cluster, a paid service, or not
     decided yet;
   - how much it may use, in the unit that fits: hours of computing, money, or a deadline.
     Offer "no fixed limit" and "not decided yet", and ask the user to type any amount. Do
     not suggest one;
   - which literature tools exist: web search only, or a tool that the user names, such as a
     search service like Valyu, the `paperclip` command, or a connector to arXiv, ChemRxiv,
     Crossref, OpenAlex or PubMed.

   Record the budget on the line `Limit:` under **Budget**, because the research map shows
   that line, and the tools under **Session zero answers**, in
   `docs/plan/README.md`. That file names no account and no partition; those belong to
   `.local/environment.json` (part 3). A budget that is not decided is recorded as
   `not-verified`, and no run starts under it.
5. **Explore, in parallel.** The confirmed plan says what to look for. Start the subagents
   now, in one message, without waiting to be asked. Each one serves a named step or an open
   question of the plan, and you tell the user which. Start at most six agents in all. Read
   material of a few short files yourself instead of sending an explorer:

   - **One explorer for each line of work that has existing material**, such as code, notes
     or data descriptions. Use the built-in read-only `Explore` agent. Give it the line, the
     paths that the user named, and these questions: what exists and can be reused, with
     file and function; what is missing; what contradicts the user's plan. It reads and
     reports, and changes nothing.
   - **`literature-scout` agents** with three angles: what is established on this question;
     the data sets, benchmarks and baselines that the field uses, with their reported
     numbers; and the reported failures and open problems. With several lines of work,
     divide the angles so that each line is covered. Give each scout the question, its
     angle, the literature tools from step 4, and a neutral description of the project.
     Never give a scout the end goal sentence, the user's own plan or the result that the
     user hopes for.

   Show the progress as the next section states. As each agent finishes, write what it found
   before going on: literature into `docs/plan/prior-work.md` in its format
   (`/survey-prior-work`, section 4), and existing material into
   `docs/plan/exploration.md`, one section for each line of work. A source gets an entry when
   a step of the confirmed plan depends on it, with `none yet` as its plan row. A finding in
   the repository has its path. For material outside it, say what it is and what it shows in
   your own words, without its path, and copy nothing from it unless the user agreed. A
   finding that stays in the conversation is lost to the next session.

   Go on when every agent has finished. When one fails or takes far longer than estimated,
   tell the user what is missing, and ask whether to wait or to go on without it.
6. **Bring the context back.** In at most ten bullets, state what the sources say that bears
   on the goal, each with its entry id and whether the source was opened, or with the path
   of the file. Then ask one question: does this match what the user knows, and what is
   missing or wrong? Add what the user names to `prior-work.md` with "Source: the user"
   until it is opened. Then ask what step 3 left open and the reading did not answer, and
   record each decision in the **Decision log**.
7. **The parts.** Start from the plan that the user confirmed in step 3, and change only what
   a finding forces. List each change with its finding: kept, split, moved, added,
   questioned, or already finished by the reading.
   Never drop an idea of the user without saying so. Then propose three to six parts that
   together decide the goal, grouped by line of work, each with its runs and a rough cost
   that is labeled as an estimate. Say how the total compares with the budget. Each part can
   be finished and judged on its own. It is one sentence that states what it will show and the
   observation that will show it. List the parts in the order of their dependence. Put the
   first result on real data as early as the checks allow, or say that there is none and what
   that leaves untested. Mark the part or parts whose result decides the end goal. These are
   parts, not steps; `/plan-project` cuts them into steps. Ask with the question prompt
   whether the parts make sense, or which to change, drop, reorder or add. Revise and ask
   again until the user confirms them.
8. **Record.** Write the goal in the user's words, the result that would show it wrong, and
   the confirmed parts under **Goal and parts** in `docs/plan/README.md`, with the user's
   name and the date.
   When the goal that the user confirmed differs from the sentence under **The end goal** in
   `CLAUDE.md`, change that sentence in every copy that exists. Follow what **Changes to the
   end goal** in `docs/plan/README.md` states. The SessionStart hook then gives every later
   session the confirmed goal. Then go to part 3.

## Show the progress while the user waits

This holds whenever subagents run or the reading takes more than about a minute. Reading well
comes first: an estimate never shortens it.

1. **Before it starts**, say in two or three lines what will be read, by how many agents, and
   roughly how long it will take. Give a range, call it an estimate, and say what it rests
   on, such as the number of files or of searches. With nothing to base it on, say so, and
   give the first estimate when the first piece is done.
2. **Cut the work into small named pieces**, because a subagent reports only when it
   finishes. Name each piece as the user would, such as "existing code for line A".
3. **Keep one list of the pieces**, each finished, running or next, in the session's task
   list when it has one. Otherwise repeat the short list in the chat at each change. Tell the
   user once where running agents can be seen: the Background tasks pane of the desktop app,
   or below the prompt in a terminal.
4. **Each time a piece finishes**, say in one sentence what it found, update the list, and
   correct the time that is left. Say so when a piece takes longer than expected or fails.

The user can write at any time while the agents run. Answer, and let them continue.

## 2. An existing folder

When `tools/survey_folder.py` reports work from before the template, run `/adopt`. It
decides with the user which parts of the folder to read, and it rebuilds the goal and the
roadmap that the folder already has. It has them criticized by an independent agent, and it
agrees with the user on the goal, the fixes that come first and the next parts. When `/adopt` is done,
continue with part 3.

## 3. The machine and its resources

### 3.1 Find the submission scripts that already work

A script that the user already submits is worth more than a new one: it holds the account,
the partition, the module loads and the environment activation that work on this cluster.

- Search this repository: `grep -rlE '#SBATCH|#PBS|#\$ -|#BSUB' --include='*.sh' .`
- Ask the user for the path of a previous project or script that they submit jobs with.
  Read it; do not edit it.
- From each script, extract: scheduler, account, partition or queue, GPU type, walltime,
  module loads, environment activation, the output directory.

### 3.2 Ask, one topic per message

The budget of part 1 already says where the work may run. When that is this computer only,
record it with no scheduler, and skip the questions about clusters. Otherwise report what
the scripts show, then ask about each topic in its own message. The user selects; the agent
does not choose.

1. **Machine and scheduler**: which machine or cluster this copy is on; Slurm, PBS, SGE, LSF
   or none; and whether the agent may submit jobs or prepares the script for the user to
   submit. There is no default; ask.
2. **Resources allowed**: which partitions or queues, which GPU types, how many concurrent
   jobs, the longest walltime.
3. **Paths and network**: where the input data is, where run outputs go, where scratch space
   is, whether compute nodes reach the internet, and which existing script new submission
   scripts are derived from.

Never ask for a password, a token or a key. The file never holds one, and
`tools/environment.py check` fails when a key looks like a credential.

### 3.3 Write the file and check it

```bash
mkdir -p .local
python3 tools/environment.py template > .local/environment.json   # then fill in the answers
python3 tools/environment.py check
python3 tools/environment.py check --compute   # must pass before a job is planned
```

Copy the reference submission script to `.local/submit/` so that later sessions can read it
without access to the other project.

## 4. Record the project-level answers

Answers that hold for every machine go into the tracked file `docs/plan/README.md`, under
**Session zero answers**: which data may be used, the license terms, the branch and push
rules, who else works in the repository, and the literature tools. Ask only the questions
that parts 1 and 2 left open. `docs/plan/00-session-zero.md` lists them.

## Done when

The user has confirmed the goal and its parts, and they are recorded under **Goal and
parts**; for an existing folder, `docs/plan/adoption.md` is written and confirmed;
`python3 tools/environment.py check` passes and the user has confirmed the content of the
file.

Before the session ends, commit what was agreed on the current branch, by explicit path:
`docs/plan/README.md`, `docs/plan/adoption.md` and `docs/plan/exploration.md` when they
exist, `docs/plan/prior-work.md`,
`docs/plan/queue.md`, `memory/feedback.jsonl`, `pyproject.toml` when `/adopt` listed the
code folders, and `CLAUDE.md` and `README.md` when the goal changed, with the subject
`docs(plan): goal and parts agreed at setup`. `.local/` stays untracked. A later session, in
this checkout or in another worktree, starts from that commit and not from this
conversation. Push only when the repository's own rules allow it. When the session stops
before this point, it writes `docs/plan/handoff.md` and commits it with the same files
(`memory-and-data.md` 6.10); the session that completes setup deletes the handoff in this
commit.

The session then ends. Planning is a separate session (`/plan-project`).
