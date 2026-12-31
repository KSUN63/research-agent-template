# Session zero

Answer these before any code is written. `/onboard` asks them in the setup session.

Answers that hold for one machine (Group C, and the paths of Group B) are recorded in the
untracked file `.local/environment.json`. Answers that hold for the project are recorded in
`docs/plan/README.md` under **Session zero answers**.

Questions marked **BLOCKING** stop work until answered. The rest shape the work and can be
asked alongside the inventory. `/onboard` asks them one topic per message, after the goal
and its parts are agreed, and skips any that the folder or an earlier answer settles.

## Group A — the code

- [ ] **BLOCKING** — Where is the existing code, and how do I reach it? Repo, branch,
      access method; is it reachable from the compute environment?
- [ ] **BLOCKING** — Which components already exist? State the file and function for each.
      The build list assumes things get written; some will already be here under another
      name.
- [ ] **BLOCKING** — What is the single command that runs the core operation today?
- [ ] Where does it write output, in what format, and is there a result schema already?
- [ ] Is there any existing run ledger, results database or experiment tracker — even a CSV?
- [ ] Are there test fixtures with hand-checked expected values? These are worth more than
      the code they test: they are acceptance tests that cannot be invented.

## Group B — the data

- [ ] **BLOCKING** — Where is the input data, and may it be used here?
- [ ] Were prior intermediate outputs retained, or only summary numbers? Retained
      intermediates can turn a re-run into a query. Ask before costing anything.
- [ ] Is any of it unreleased, embargoed or license-restricted?

## Group C — compute

- [ ] **BLOCKING** — Which submission script does the user already use on this cluster? Its
      path, so that new scripts are derived from it.
- [ ] **BLOCKING** — Which machine or cluster, what scheduler, and may the agent submit?
- [ ] **BLOCKING** — Which partitions, which GPU types, how many concurrent jobs? The user
      selects; nothing is inferred.
- [ ] Shared filesystem between scheduler and working environment? Where do outputs go?
- [ ] Per-job walltime limit. Storage budget and retention policy.

## Group D — conventions and access

- [ ] Which literature tools can the project use: a search service such as Valyu, a
      command-line tool such as `paperclip`, a connector to arXiv, ChemRxiv, Crossref,
      OpenAlex or PubMed? The scouts use them
      before web search.

- [ ] Environment manager; is there an existing environment to extend?
- [ ] Test runner; existing CI?
- [ ] Branch and push permissions — may the agent push, or hand back a diff?
- [ ] Merge permission — may the agent merge a finished row that is not load-bearing, so that a
      long run can start the rows that wait for it (`docs/rules/sequencing.md` 5.12)? A "yes"
      counts once the user approved it.
- [ ] Approval by task — does the user know that they approve tasks and not single rows, with
      one answer in the question prompt, and that an agent decides inside an approved task and
      records what it decided (`docs/rules/sequencing.md` 5.8)? Say also what stops a task: a
      change of its text, a used-up budget and an endpoint that cannot be reached.
- [ ] License of the project. Ask only when the repository is about to become public or the
      code is about to be given to someone. While it is undecided, `pyproject.toml` states none.
- [ ] Network access from compute nodes?
- [ ] Credentials needed and how supplied. **Never** ask for a secret in chat.
- [ ] Is anyone else working in this repo concurrently? Frozen files need somewhere a
      collaborator will not edit mid-run.

## Deliverable

The deliverable is a three-column build list, plus the schedule recomputed against real
throughput. The columns are *exists and reusable* (file and function), *exists but needs
changing* (what changes), and *must be written*. Hand it back and wait for confirmation before writing code.
