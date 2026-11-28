---
name: onboard
description: Setup session. Find the submission scripts that the user already uses, ask which machine, scheduler and resources are allowed, and record the answers in the untracked file .local/environment.json. Use in the first session of a repository, whenever .local/environment.json is absent, and before any test or run that needs a scheduler, an accelerator or a data path is planned.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit
---

# Onboarding

`.claude/rules/memory-and-data.md` 6.6 is the authority. This session writes no code under
`src/`.

The values in `.local/environment.json` are specific to one machine and one account, so the
file is untracked. Every value comes from the user or from a script that the user confirmed.
A value that is unknown is `not-verified`. No value is a default.

## 1. Read what exists

```bash
python3 tools/environment.py check
```

When the file exists and the check passes, report its content and ask whether it is still
correct. Otherwise continue.

## 2. Find the submission scripts that already work

A script that the user already submits is worth more than a new one: it holds the account,
the partition, the module loads and the environment activation that work on this cluster.

- Search this repository: `grep -rlE '#SBATCH|#PBS|#\$ -|#BSUB' --include='*.sh' .`
- Ask the user for the path of a previous project or script that they submit jobs with.
  Read it; do not edit it.
- From each script, extract: scheduler, account, partition or queue, GPU type, walltime,
  module loads, environment activation, the output directory.

## 3. Ask the user, in one message

Report what the scripts show, then ask for each item below. The user selects; the agent does
not choose.

- **Machine** — which machine or cluster this copy of the repository is on.
- **Scheduler** — Slurm, PBS, SGE, LSF, or none (a workstation).
- **Resources allowed** — which partitions or queues, which GPU types, how many concurrent
  jobs, the longest walltime.
- **Submission** — may the agent submit jobs, or does it prepare the script for the user to
  submit? There is no default; ask.
- **Paths** — where input data is, where run outputs go, where scratch space is.
- **Network** — whether compute nodes reach the internet.
- **Reference script** — which existing script new submission scripts are derived from.

Never ask for a password, a token or a key. The file never holds one, and
`tools/environment.py check` fails when a key looks like a credential.

## 4. Write the file and check it

```bash
mkdir -p .local
python3 tools/environment.py template > .local/environment.json   # then fill in the answers
python3 tools/environment.py check
python3 tools/environment.py check --compute   # must pass before a job is planned
```

Copy the reference submission script to `.local/submit/` so that later sessions can read it
without access to the other project.

## 5. Record the project-level answers

Answers that hold for every machine go into the tracked file `docs/plan/README.md`, under
**Session zero answers**: which data may be used, the licence terms, the branch and push
rules, who else works in the repository. `docs/plan/00-session-zero.md` lists the questions.

## Done when

`python3 tools/environment.py check` passes, the user has confirmed the content of the file,
and the session ends. Planning is a separate session (`/plan-project`).
