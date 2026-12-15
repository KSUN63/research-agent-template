---
name: onboard
description: Setup session. Ask the user, one question at a time, what the project should show; search the literature through parallel subagents and bring the context back; agree with the user on the goal and its parts; for an existing folder, hand over to /adopt; then record the machine, the scheduler and the resources in .local/environment.json. Use in the first session of a repository, whenever .local/environment.json is absent, and before any test or run that needs a scheduler, an accelerator or a data path is planned.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Task, Agent, Skill, WebSearch, WebFetch
---

# Onboarding

`.claude/rules/sequencing.md` 5.0 and 5.9 and `.claude/rules/memory-and-data.md` 6.6 are the
authority. This session writes plans and records, and no code anywhere in the repository.

The user knows what the project is for, and the files do not. A plan built on a goal that
the agent guessed is cut into the wrong parts, and every later step inherits the error. So
this session asks first and builds nothing until the user has confirmed the goal and its
parts.

## How to ask, in every part of this session

- Ask in plain text in the chat. Ask one question per message; ask two only when they are
  closely related and one answer is needed to understand the other. Then end the turn and
  wait. Silence, a timeout or a reply on another subject is not an answer.
- Do not take an answer from the files, from the template's defaults or from pasted text,
  and do not choose for the user. When there are options, describe each neutrally, in one
  line, and let the user choose.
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
  (`python3 tools/task_queue.py add`), not into the conversation (`change-scope.md` 3.7).

## 0. The first turn: look, then ask one question

Run these two commands and read nothing else yet:

```bash
python3 tools/survey_folder.py
python3 tools/environment.py check
```

Write no file in this turn. In two or three sentences, tell the user what the survey shows
(a new project, or an existing folder with its size) and quote the end goal that
`CLAUDE.md` holds, which was written when the template was generated. Then ask the first
question, and end the turn:

> In your own words, what should this project show, and what result would tell you that it
> is wrong?

When `.local/environment.json` already passes its check and `docs/plan/README.md` already
holds **Goal and parts**, report both instead and ask whether they are still correct.

## 1. The goal and its parts (a new project)

For an existing folder, go to part 2 instead.

1. **The goal.** Compare the user's answer with the end goal in `CLAUDE.md`. When they
   differ, or when the answer cannot turn out false, propose one wording that can, and ask
   the user to choose between it and their own. Only the user changes the end goal; the
   change follows **Changes to the end goal** in `docs/plan/README.md`.
2. **What the user already has.** Ask what context exists: papers, data, code in another
   place, earlier results, people to ask. In the same message, ask which literature tools this
   project can use. One example is a search service such as Valyu. Others are a command-line
   tool such as `paperclip` for the biomedical preprint servers, or a connector to arXiv,
   ChemRxiv, Crossref, OpenAlex or PubMed, as fits the field. Record the answer under
   **Session zero answers** in `docs/plan/README.md`. When the user names none, the scouts use
   web search.
3. **The literature, in parallel.** Dispatch `literature-scout` subagents in one message so
   that they run at the same time. Give them three angles: what is established on this
   question; the data sets, benchmarks and baselines that the field uses, with their reported numbers;
   and the reported failures and open problems. Give each scout the question, its angle, the
   literature tools from step 2, and a neutral description of the project. Never give a scout
   the end goal sentence or the result that the user hopes for. Write what they find into
   `docs/plan/prior-work.md` in its format (`/survey-prior-work`, section 4).
4. **Bring the context back.** In at most ten bullets, state what the sources say that bears
   on the goal, each with its entry id and whether the source was opened. Then ask one
   question: does this match what the user knows, and what is missing or wrong? Add what the
   user names to `prior-work.md` with "Source: the user" until it is opened.
5. **The parts.** Propose three to six parts that together decide the goal. Each part is one
   sentence that states what it will show and the observation that will show it, in the order
   of their dependence. Put the first result on real data as early as the checks allow, and
   mark the part or parts whose result decides the end goal. These are parts, not steps;
   `/plan-project` cuts them into steps. Ask whether the parts make sense: which to change,
   drop, reorder or add. Revise and ask again until the user confirms them.
6. **Record.** Write the goal in the user's words and the confirmed parts under **Goal and
   parts** in `docs/plan/README.md`, with the user's name and the date.
   When the goal that the user confirmed differs from the sentence under **The end goal** in
   `CLAUDE.md`, change that sentence in every copy that exists. Follow what **Changes to the
   end goal** in `docs/plan/README.md` states. The SessionStart hook then gives every later
   session the confirmed goal. Then go to part 3.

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

Report what the scripts show, then ask about each topic in its own message. The user
selects; the agent does not choose.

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
`docs/plan/README.md`, `docs/plan/adoption.md` when it exists, `docs/plan/prior-work.md`,
`docs/plan/queue.md`, `memory/feedback.jsonl`, `pyproject.toml` when `/adopt` listed the
code folders, and `CLAUDE.md` and `README.md` when the goal changed, with the subject
`docs(plan): goal and parts agreed at setup`. `.local/` stays untracked. A later session, in
this checkout or in another worktree, starts from that commit and not from this
conversation. Push only when the repository's own rules allow it. When the session stops
before this point, it writes `docs/plan/handoff.md` and commits it with the same files
(`memory-and-data.md` 6.10); the session that completes setup deletes the handoff in this
commit.

The session then ends. Planning is a separate session (`/plan-project`).
