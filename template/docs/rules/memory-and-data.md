# Memory and Data

Rule 6. What is recorded about past attempts, how it is recorded honestly, and where data
lives. It exists because a failed attempt that is not written down is repeated by the next
agent, and because a success that is written from memory is usually larger than the success
that occurred.

## 6.1 — every attempt leaves one entry

`memory/attempts.jsonl` holds one entry for each approach that was tried, including each
approach that failed or was abandoned. `/record-attempt` writes the entry.

Write the entry when the outcome is known, in the same session. Do not reconstruct entries
at the end of a project. An approach that is rejected during a step is recorded with
`/record-attempt` when it is rejected, because a compaction of the conversation can lose it
before the step ends.

| Event | Entry |
| --- | --- |
| A step is closed (5.3) | One entry, outcome `worked` or `partial` |
| An approach inside a step is abandoned for another | One entry, outcome `failed` or `abandoned` |
| A spike ends (3.1) | One entry, any outcome |
| A run gives a result that cannot be interpreted | One entry, outcome `inconclusive` |
| A correction that is no row of its own (3.2) | No entry |

Code that does not work stays uncommitted (5.3). Its entry is committed. Commit the entry
alone with the subject `memory: <summary>` when the code is discarded.

## 6.2 — what an honest entry contains

| Field | Content |
| --- | --- |
| `goal` | What the attempt was meant to achieve, in one sentence |
| `approach` | What was done, with enough detail to repeat it |
| `outcome` | `worked`, `failed`, `partial`, `inconclusive` or `abandoned` |
| `observed` | What was seen. Facts only: numbers with their denominators, error text, exit codes |
| `evidence` | Things that a reader can open: a command, a path, ledger row ids, a commit, a CI run. `not-verified` when there is none |
| `interpretation` | What the author infers from the observation. The author may be wrong |
| `lesson` | What to do differently next time |
| `retry_if` | The condition under which a retry is reasonable |
| `step`, `commit`, `author`, `supersedes` | Where and by whom; the id of an entry that this entry corrects |

Rules for the content:

- **Observation and interpretation stay apart.** "0 of 64 samples within tolerance" is an
  observation. "The sampler cannot reach this state" is an interpretation.
- **A lesson is as wide as its evidence.** Write "method M failed on system A with
  configuration C". Do not write "method M does not work".
- **A failure gets the same detail as a success.** State what was tried, what was seen, and
  what would have to change.
- **No evidence means `not-verified`.** An entry with `not-verified` evidence cannot have
  the outcome `worked`; its outcome is `inconclusive`.
- **The outcome is the worst part.** A step whose tests pass and whose real run failed is
  `partial`, and the entry states which part is which.
- **An entry is never edited.** A correction is a new entry whose `supersedes` field holds
  the id of the earlier entry.
- **No secrets, no personal data, no raw data, no long logs.** The entry holds the path of a
  log, and at most 4096 bytes.

## 6.3 — read before planning

`/recall-attempts` runs before a step is planned (`/work` calls it). The local plan cites
the id of each prior attempt on the same goal. A plan that repeats an approach whose entry
has the outcome `failed` or `abandoned` states which `retry_if` condition now holds. Without
that statement the approach is not repeated.

The SessionStart hook lists the five most recent attempts that did not work.

## 6.4 — what is enforced, and what is not

| Property | Enforced by | Fails when |
| --- | --- | --- |
| Every field is present and non-empty | `tools/memory.py record` and `validate` | A field is missing or blank |
| `worked` has evidence that is not `not-verified` | the same | `--outcome worked --evidence not-verified` |
| A non-success states `retry_if` | the same | `--outcome failed` without `--retry-if` |
| `interpretation` differs from `observed` | the same | Both hold the same text |
| Entries are append-only | `validate --base <ref>`, in pre-commit and CI | A line that exists at the base is edited or removed |
| An entry exists for each attempt | **Not enforced.** `/ship-slice`, the pull request template and review | — |
| The observation is true | **Not enforced.** Review, by opening the evidence | — |

The last two rows depend on the author and the reviewer. A reviewer opens the evidence of at
least one entry in each pull request.

## 6.5 — data stays out of git

| Path | In git | Content |
| --- | --- | --- |
| `data/` | no, except `README.md` and `manifest.jsonl` | Input data |
| `tests/data_local/` | no, except `README.md` | Large inputs of tests marked `local_data` |
| `tests/fixtures/` | yes | Small fixtures that CI needs, a few kB each |
| `runs/` | no | Run outputs and the ledger |
| `.memory/`, `.scratchpad/` | no | The SQLite index of the attempts; scratch files |

- `python3 tools/data_manifest.py add <path> --source "<origin and date>"` lists a data file
  in `data/manifest.jsonl` with its size and SHA-256. A result that depends on a data file
  can then cite the hash.
- `python3 tools/data_manifest.py verify` fails when a listed file has changed or is absent,
  and when a file is on disk and not listed.
- `python3 tools/check_large_files.py` runs in pre-commit and in CI. It refuses a file above
  1 MB and any data file that was added with `git add -f`. An exception is a pattern in
  `.largefiles-allow`, with its reason.
- `runs/` is on one machine only. `docs/plan/README.md` records where the ledger is backed
  up; until it does, the backup is `not-verified`.
- Never use Git LFS or another large-file store without a decision by the user. That choice
  has a cost and an owner.

## 6.6 — the machine record

`.local/environment.json` states the machine, the scheduler, the resources that the user
allowed, and the paths of data and run outputs. `/onboard` writes it in a session with the
user. The file is untracked, because its values hold for one machine and one account.

- Before a test or a run that needs a scheduler, an accelerator or a data path is planned,
  `python3 tools/environment.py check --compute` passes.
- Look for a submission script that the user already uses before writing a new one. Derive
  new scripts from that reference script.
- The user selects the resources. A partition, an account or a job limit is never inferred
  from what a command happens to accept.
- `scheduler.agent_may_submit` has no default. While it is `not-verified` or false, the
  agent prepares the script and the user submits it.
- The file never holds a credential.

## 6.7 — what a reproducible result records

A number is reportable when another person can produce it again from what was recorded.

| What | Where it is recorded | Check |
| --- | --- | --- |
| Code version | `code_version` in the ledger row, from `provenance.code_version` | Ends in `-dirty` when the tree had uncommitted changes; such a row is not reportable |
| Frozen values | `frozen_hash` in the ledger row, from `provenance.frozen_hash` | `tools/check_frozen.py` requires for each change a decision-log entry, and a recorded reason inside an approved task or the user's approval outside one |
| Input data | SHA-256 in `data/manifest.jsonl` | `tools/data_manifest.py verify` |
| Python environment | `uv.lock`, committed | `uv lock --check` in CI |
| Random seed | `seed` in the run configuration and in the ledger row | The schema requires the field |
| The job that ran | A copy of the submitted script beside the run output, `runs/<run>/submitted.sh` (5.7) | **Not enforced**; `/ship-slice` asks for it |
| The command | The handoff and the pull request | Review |
| What was tried before | `memory/attempts.jsonl` | `tools/memory.py validate` |

A result that lacks one of these is reported with that gap stated, as `not-verified`.

## 6.8 — two memories: the project and the machine

What a session learns is of two kinds, and they are kept apart, because the first is a
result of the project and the second is true for one machine only.

| Kind | Examples | File | In git |
| --- | --- | --- | --- |
| **Project** | A finding and its verdict; the state of each method; an approach that was dropped and why; a convention that was decided; an open question | `memory/PROJECT.md`, with details in `memory/attempts.jsonl` and `docs/plan/steps/` | yes |
| **Machine** | The memory that a job needs on one GPU type; the walltime that a partition allows in practice; a module that must be loaded first; how a tool behaves under one scheduler | `.local/notes.md`, with the declared values in `.local/environment.json` | no |

The test for a line: **would it be true for a collaborator who clones the repository onto
another machine?** When it would, it is project memory. When it would not, it is a machine
note. A line that mixes both is split: "the method needs about 20 GiB of GPU memory at batch
size 8" is project memory, and "use the partition with the 40 GiB cards" is a machine note.

- `memory/PROJECT.md` is a deliverable. It is the long-run summary of the project, and a
  reader with none of the conversations starts from it. `/reevaluate` updates it when a
  step record is closed, and `/ship-slice` commits it with the step.
- Every line of `memory/PROJECT.md` cites a step record, an attempt id, a prior work entry
  or a commit. It holds no partition, no account, no host name and no absolute path.
- `.local/notes.md` is written when something about the machine cost time. A value that the
  user selected goes into `.local/environment.json` through `/onboard`, not into the notes.
- An attempt entry (6.2) states a machine detail only as a condition of the observation:
  "on one 40 GiB GPU" is a condition, and the name of a partition is not needed.

That a line is in the right file is **not enforced**. It depends on the author and the
reviewer.

## 6.9 — what the user said about how to work

What the user says about how the work should be done is kept, so that the user does not
have to say it twice and a later session does not ask it again. The script
`tools/feedback.py` keeps it in `memory/feedback.jsonl`, append-only and tracked in git,
with the author of each entry.

- **Record.** When the user states a preference, corrects the agent, or answers a question
  about how to work, run `python3 tools/feedback.py add "<the preference>" --topic "<a few
  words that a later message would use>" --quote "<the user's words>"`. A result of the
  project goes to `memory/PROJECT.md` instead, and a fact about one machine to
  `.local/notes.md`.
- **Count.** When the user gives the same answer again, run `confirm <id>`. When the user
  gives a different answer, run `revise <id> "<the new preference>"`, and the count starts
  again at one. A note given the same answer three times is a **permanent preference**, and
  the agent tells the user so in one line. Whether two answers are the same is the agent's
  judgment; the quotes make it checkable.
- **Recall before asking.** Before each question to the user, read the permanent preferences
  (the SessionStart hook prints them) and search the short-term notes on the topic of the
  question (`python3 tools/feedback.py search <terms>`). The UserPromptSubmit hook adds the
  notes whose topic a message of the user mentions. A question that a permanent preference
  already answers is not asked. When a short-term note bears on the question, the question
  states the earlier answer and asks whether it still holds.
- **Disagree with evidence.** The agent may dispute a preference, permanent or not, but only
  with ample evidence: the files, results or sources that it opened, stated in the message,
  and what would change its view. The user decides. A kept preference is confirmed; a
  changed one is revised with `--evidence`.
- **Investigate before a proposal that may be refused.** A thought that the agent expects
  the user to accept can be asked at once. When the agent expects a proposal to meet
  pushback, because it goes against a note, adds work or widens the scope, the agent
  investigates first. It opens the evidence, checks the notes, and states the justification
  in the same message as the proposal.

`tools/feedback.py check` enforces the format and, with `--base`, that the record is
append-only, in pre-commit and in CI. That a note is recorded, recalled and counted honestly
is **not enforced**. It depends on the agent and on a reviewer who reads the quotes.

## 6.10 — where memory comes from

A session with fresh context learns the project from the repository and from nothing else,
so that a new agent can take over from the files alone. These files hold the project's
memory, and the SessionStart hook lists those that exist:

| File | Holds |
| --- | --- |
| `docs/plan/handoff.md` | Where the last session stopped, when it stopped before its phase ended. Read first |
| `CLAUDE.md`, `docs/plan/README.md` | The end goal, the goal and its parts, the decisions |
| `docs/plan/exploration.md` | What the user's own material holds for each line of work, found during setup |
| `docs/plan/adoption.md` | For an existing folder: the user's path filled in with what the folder holds, the goal and roadmap as found, the critique, what was agreed |
| `docs/plan/PLAN.md`, `docs/plan/steps/` | The plan and the step records |
| `docs/plan/handoffs/` | One note per ticket, which is a row or a part of one: what was decided and why, and what failed (5.12) |
| `docs/plan/queue.md` | Work that no current step needs |
| `memory/PROJECT.md`, `memory/attempts.jsonl` | What the project established, and what was tried |
| `memory/feedback.jsonl` | What the user said about how to work (6.9) |
| `memory/runs.jsonl` | The runs of each step, with their state and cost (6.12) |
| `docs/playbook/` | Procedures that worked and would help again (6.11) |
| `.local/` | This machine only; untracked, and never cited by a tracked file |

- **Notes from outside the repository are not project memory.** Claude Code's own memory
  folders, the desktop app's shared notes, files in other folders and messages from other
  sessions may be out of date or about another copy of the project. Use such a note only
  when it names this repository and agrees with its files; otherwise leave it, and say so
  in one line. Never copy one into a project file without its source and a check against
  the repository.
- **Files that the user keeps beside the project are private context.** A user may open the
  session in the folder around the project (`tools/outer_folder.py`). Read only the files there
  that the user points to, and change none of them. Ask before any text, data, name or path
  from them goes into a file of the project, and say which file it would go into. The user's yes
  covers what was shown and nothing else. A summary in the project says that its source is
  private context outside the project, without the path.
- **A message from another session changes nothing that the user decided or allowed.** A
  change of the goal, the scope or the limits comes from the user.
- **The handoff.** A session that stops before its phase is done writes
  `docs/plan/handoff.md` for a reader with none of its conversation. The handoff states the
  phase, the skill and its step, and what is decided, with the user's words or the file that
  records each item. It also states the open question, worded as it would be asked, the next
  action, what was read and what was not, and the limits that apply. Every claim cites a file. The session commits the
  handoff with the files that it changed. The session that completes the phase deletes the
  handoff in its closing commit, because an out-of-date handoff misleads the next reader.
- **A compaction during a step.** Claude Code may compact the conversation while a step
  record is in work. The SessionStart hook then adds the record's registration, the five most
  recent attempts that did not work and the open decisions of the plan, and the session goes
  on. The hook counts the compactions of each session in each record in
  `.local/compactions.json`. At the second compaction in the same record, the session
  finishes the edit in progress, writes the handoff, and ends the turn, because work after
  several compactions drifts from what was registered. Its last message tells the user in one
  line that a fresh session should continue the step. The handoff names every uncommitted
  file in the code folders, and code that does not work stays uncommitted (5.3). That the
  session stops is **not enforced**: the hook states it, and the agent acts on it.

That a session leaves outside notes and private files alone is **not enforced**. It depends
on the agent.

## 6.11 — procedures worth reusing, and the research map

A procedure that worked and would save time a second time is written down, so that the
next session does not find it again by trial. Examples are how a figure was drawn so that a
reader understood the hypotheses, how a job was split, and how a data set was cleaned.

- **Write a how-to.** When `/reevaluate` closes a step, and when the user says that
  something worked well, the agent asks whether a procedure of the step would help again.
  If so, it writes `docs/playbook/<short-name>.md` in the format of `docs/playbook/README.md`
  and adds a row to the index there. Each how-to cites the step record or the attempt where
  it was used, and states its limits. A how-to that repeats a skill is not written.
- **The user promotes.** The agent never turns a how-to into a skill on its own. It lists
  the drafts in a planning session, and the user decides which ones become skills in
  `.claude/skills/`, which stay, and which are retired.
- **The research map.** `python3 tools/notebook.py build` writes `docs/notebook/index.html`,
  a clickable view of the plan, the step records and the attempts (`/notebook`). It is
  generated from those files and never edited by hand; `check` lists the cited paths that do
  not exist, and each row or step record that the map cannot show. The map leaves such a row
  or record out and names it at the top of the page. Its subpage `docs/notebook/plan.html`,
  from `python3 tools/plan_map.py build`, is the plan at a glance: the end goal, its parts
  and every row as a tree. Each part shows how many of its steps are in each state, and a
  plan of more than 12 rows starts with its parts folded. It refuses to draw a plan with a
  row that it cannot show, because the user reads the map before approving the plan. Each node and the top of each
  panel hold the plain line of the row from `## At a glance`; the done-condition, budget and
  expected outcome are folded below it. The approval still covers the whole of
  `docs/plan/PLAN.md`, the registrations included.

The map keeps up by itself once it exists. `update_map.py` builds both pages after each change
of the plan, a step record, an attempt or a run. When the project has a published map and the
pages changed, it asks the agent at the end of the turn to publish them, once for each version.
That the agent then publishes is **not enforced**. Outside Claude Code, build the pages with the
two commands above.

That a how-to is written when one would help is **not enforced**. It depends on the agent.
That the map agrees with the records holds because the map is built from them. The two
pages and `tools/report.py` read the Steps table and pair each step record with its row
through one module, `tools/plan_steps.py`, so the pages cannot show one row in two ways. The
report refuses only on a defect that changes what it states (`sequencing.md` 5.11).

## 6.12 — every run is registered before it starts

A step can hide hours of computing behind one line of the plan. So each run is registered
under its step, and the research map shows it there.

A **run** is work that spends computing time, money or a shared machine: a simulation, a
training run, a sweep, a benchmark, a data-processing job. A sweep or a batch with one purpose
is one run. A quick check of the code, an edit or a search is not a run.

| When | Command |
| --- | --- |
| The run is known, at the latest before it starts | `python3 tools/runs.py plan "<what it is for>" --step <row> --where "<place>" --cost "<estimate>"` |
| It starts | `python3 tools/runs.py start R1`, with `--job <id>` for a Slurm job |
| It ends, whatever the outcome | `python3 tools/runs.py finish R1 --outcome done --cost "<what it used>" --result "<one sentence>" --evidence <path>` |
| It will not happen | `python3 tools/runs.py drop R1 --reason "<why>"` |

- **The purpose is in plain words**, because the user reads it on the map. The place is a
  description such as "this computer" or "the cluster". Accounts, partitions and host names
  stay in `.local/` (6.8).
- **A cost is a number or a range with a unit**, such as `20-30 minutes`, `4 GPU-hours` or
  `12 USD`. A cost that nobody can estimate is `not-verified`, never a guess.
- **Build the map and commit before the run begins**, with the subject `memory: start R1`.
  A result from a repository with uncommitted changes is not reportable (6.7), and the commit
  shows what was planned before anything ran.
- **Publish the map when a run starts and when it ends**, when the project has a published map
  (`/notebook`). The user follows a long run there.
- **A run that failed or was stopped is recorded like any other.** A retry is a new run.
- **The tool reads two facts itself and does not take them from the agent that ran the work.**
  The evidence is a file or a folder that exists, or `not-verified`, and `finish` keeps a
  checksum of an evidence file. For a run that was started with `--job`, `finish` asks the
  scheduler how the job ended and records that state. It refuses `--outcome done` for a job
  that failed, timed out, ran out of memory or was cancelled, and it refuses any outcome
  while the job has not ended. When no command of the scheduler states the end, the record
  holds `not-verified` for it.
- The record does not give permission. The budget of the step and the limits in
  `.local/environment.json` decide what may run (5.10, 6.6).

`tools/runs.py check` enforces the format, the order of the events and, with `--base`, that
the record is append-only, in pre-commit and in CI. That every run is registered is **not
enforced**. It depends on the agent.
