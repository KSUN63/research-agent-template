# research-agent-template

A [Copier](https://copier.readthedocs.io) template for research code that is written with an
AI coding agent and that must remain reproducible.

## How the work proceeds

<p align="center">
  <img src="docs/assets/workflow.gif" width="100%"
       alt="Animation. One step goes around seven stages: the agent registers the expectation, you approve it, the agent works, records the result, writes the analysis with a verdict and proposes plan changes, and you accept. Next to it, hypotheses are confirmed or contradicted one after another while a gauge climbs toward the end goal.">
</p>

Every project starts from one end goal: a sentence in `CLAUDE.md` that a result could show
to be false. The work then advances in small steps. Before each step, the agent writes what
it expects and what each possible outcome would mean for the plan, and you approve that
expectation before any work starts. After the work, the agent judges the result against the
locked expectation as confirmed, contradicted or undecided, and proposes changes to the
plan. Those changes take effect only when you accept them. A contradicted result is as
useful as a confirmed one, because it rules out an approach and narrows the next
hypothesis. Findings and failed attempts collect in `memory/`, and every shared report
restates the end goal and ends with a re-evaluation against it. Only you change the end
goal, and each change is logged in `docs/plan/README.md`.

<p align="center">
  <img src="docs/assets/hypothesis-map.png" width="100%"
       alt="An illustrated project. Hypothesis H1 is confirmed, H2 is contradicted and ends in a dead end, a revised H2 is confirmed, and H3 is open on the way to the end goal. An exploratory finding branches off and leads to a proposed step. A chart below shows the distance to the goal falling after each accepted record.">
</p>

## Audience

Graduate students and scientists who write research code with Claude Code, alone or in a
small group, and who run part of it on a cluster.

| Item | Assumed |
| --- | --- |
| Agent | Claude Code. The rules are plain Markdown; the hooks and the skills need Claude Code. |
| Language and tools | `uv`, which installs the project's Python (3.11 to 3.13 were verified); a system `python3` of 3.9 or later, which runs the tools and the hooks; `git`; GitHub with GitHub Actions |
| System | Linux or macOS. Windows is untested. |
| Domain | Computational chemistry (default), machine learning, or general research software |

## Creating a project

The quickest way is to let Claude Code do the setup. Open a new Claude Code session in the
folder where you keep your projects, and paste the line for the version that you want.

**The newest version, from the `dev` branch.** It holds the changes that are not released yet:

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/dev/SETUP.md and follow it step by step.
```

**The latest release, from the `main` branch:**

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/main/SETUP.md and follow it step by step.
```

The agent asks what the project is about, and offers wordings for the title and the end goal
that you choose from or replace. It then proposes the folder, the field, the author and the
Python version in one short list for you to accept or change. After your yes it generates
the project, installs its tools, makes the first commit, and tells you how to start
`/onboard` in a new session, in that folder or in the folder around it. Connecting GitHub
comes last and can wait, and the license stays undecided until you first share the project.
[SETUP.md](SETUP.md) lists each step that it takes.

To run the steps yourself instead, use the commands below. They install the newest version.
For the latest release, leave out `--vcs-ref dev`.

[ONBOARDING.md](ONBOARDING.md) walks through both cases step by step: adding the template to
a folder that already holds work, and starting a new project.

```bash
uvx copier copy --vcs-ref dev gh:KSUN63/research-agent-template my-project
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

Without `--vcs-ref dev`, Copier takes the latest release, which is the latest tag and the state
of the `main` branch. Changes for the next release collect on the `dev` branch.

The "Use this template" button of GitHub does not work for this repository. It copies the
files without filling them in. Use `copier copy`.

For a folder that already holds work, commit that work first, then add the template on a
branch, resolve the conflicts with your own `README.md`, `CLAUDE.md` and `.gitignore`, and
commit. `/onboard` then detects the earlier work and runs `/adopt`.

```bash
cd my-existing-folder
git switch -c chore/adopt-research-agent-template
uvx copier copy --vcs-ref dev gh:KSUN63/research-agent-template .
```

## Contents of a generated project

| Part | Purpose |
| --- | --- |
| Six rules in `.claude/rules/` | Endpoint contracts; the size of a change and of a pull request, and what to test; the working method; the order of the work; memory and data |
| Domain rules | What a contract states in the field, additional failure cases, what is never guessed |
| Sixteen skills in `.claude/skills/` | `/onboard` with `/adopt` for an existing folder, `/plan-project` with `/survey-prior-work`, `/work`, and the stages of one step, including `/register-step` before the work and `/reevaluate` after it; `/notebook` for the research map |
| Hooks in `.claude/hooks/` | Phase and step gate, frozen-value guard, step record guard, lint after edit, review record and analysis before a turn ends |
| `tools/` | Attempts record, user feedback, step records, task queue, research map and its plan page, folder survey, data manifest, large-file guard, frozen-value check and machine record. For an existing folder, it also holds the archive of superseded documents and the baseline that lets CI pass on the findings the folder already had; that count may only fall. |
| `docs/plan/queue.md` | Work that an agent found or thought of and that no current step needs; the user promotes or drops each item in a planning session, and only an item that blocks is raised at once |
| `docs/plan/steps/` | One record per step in a fixed format: the investigation, the assumptions and the expected outcome, approved by the user before the work; then the result, the analysis and the proposed changes to the plan |
| `memory/attempts.jsonl` | What was tried, what was observed, what was learned; failures included |
| `memory/feedback.jsonl` | What the user said about how to work; a note given three times becomes a permanent preference that every session reads before it asks a question |
| `docs/notebook/index.html` | The research map: each planned step and each attempt is a node, and clicking one shows what was expected, the conclusion and the evidence; built from the records by `tools/notebook.py` |
| `docs/notebook/plan.html` | The plan at a glance, as a subpage of the research map. It draws the end goal, its parts and every plan row as a mind map whose nodes open the row's gist and take comments. `tools/plan_map.py` builds it from `PLAN.md` and refuses a plan with a row that it cannot show. |
| `docs/playbook/` | Short how-tos for procedures that worked and would help again; the user decides which become skills |
| `memory/PROJECT.md` | The long-run summary of the project, kept apart from notes on one machine (`.local/notes.md`); a deliverable |
| `docs/plan/prior-work.md` | What is already published or implemented, found by subagents during planning and cited by the plan rows |
| `data/manifest.jsonl` | Size, SHA-256 and source of each data file; the files themselves stay out of git |
| `contracts/` | A generated registry of what each endpoint takes, returns and does on failure |
| CI and pre-commit | Every check also runs outside Claude Code |

## The three sessions

| Session | Skill | Result |
| --- | --- | --- |
| Setup | `/onboard`, with `/adopt` for an existing folder | `docs/plan/README.md` holds the goal and three to six parts, which the user confirmed in a conversation. It starts from the user's own plan, which the agent writes back and the user confirms before subagents explore the material and the literature. For an existing folder, `docs/plan/adoption.md` holds the goal and roadmap as found, an independent critique and the fixes that come first. The untracked `.local/environment.json` records the machine, the scheduler and the resources that the user allowed. |
| Planning | `/plan-project` | The path to the end goal on the map, which the user revises and confirms before any step is worked out. Then `docs/plan/prior-work.md` from a literature search by subagents, and `docs/plan/PLAN.md`, which the user approves |
| Implementation | `/work` | One step, one reviewed pull request. The expectation of the step is locked before the work, by the approval of the plan or, for a row that the plan does not register, by the user's approval of its record; the user accepts the analysis after it. |

## Updating a project

```bash
copier update
```

Copier updates to the latest release. `copier update --vcs-ref dev` takes the changes that
are not released yet. In a project that was made from `dev`, use that command until the next
release. The plain one stops there with "Downgrades are not supported", because the latest
release is older than the project's version.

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
generated project, and holds the recorded output.

Every change is made on its own branch, cut from `dev`, and reaches `dev` through a pull
request. A release is a pull request from `dev` into `main`, followed by a tag such as
`v0.0.2` and a GitHub release. Only `main` and `dev` stay on GitHub; a branch is deleted
once its pull request is merged.

## Status

| Item | State |
| --- | --- |
| Generated projects pass lint, types, registry checks, pre-commit and their tests | verified on Linux arm64 and macOS arm64, Python 3.11 to 3.13, Copier 9.19 |
| Invalid answers are refused; `copier update` applies a change | verified |
| Step records: the tool, the guard, the gate on `src/` and the gate at the end of a turn | verified as subprocesses: `template/tests/` and the 28 decisions of `diagnostics/step-records/output.txt`, on macOS arm64 |
| `/plan-project` with `/survey-prior-work` and the `literature-scout` agent | ran once in a live planning session on 2026-11-29: six scouts, 26 entries, a plan of 5 steps. `diagnostics/skills-trial/` holds the report and the 16 problems it found; 12 led to edits, and the edited skills have not run again. |
| `/work` with `/register-step`, the gate on `src/` and `/reevaluate` | ran once in a live implementation session on 2026-11-29, on one step of a trial project, with an agent session approving in place of the user. The trial found two defects in the tool and the guards, which are fixed and tested. `reevaluate_gate.py` had no reason to block there, so its block is verified as a subprocess only. The skills as edited after the trial have not run again. |
| Workflows on GitHub Actions | verified for Template CI on 2026-11-29: [green on `main`](https://github.com/KSUN63/research-agent-template/actions/runs/46181683243) at commit `511e182`, and [red on a deliberately failing test](https://github.com/KSUN63/research-agent-template/actions/runs/46351377418) in the generation step. The workflow of a generated project has not run on GitHub. |
| Hooks and skills inside a Claude Code session | `not-verified`: the hooks are tested as subprocesses only |
| One real project through setup, planning and one step | `not-verified` |
| Use by a second person from this README alone | `not-verified` |
| macOS | `tests/test_generate.py` passes on macOS 27.2 arm64. The hooks and skills inside a Claude Code session are `not-verified` there, as on Linux. |
| Windows | untested, not supported |

## License

This template is released under the MIT License; see `LICENSE`.
