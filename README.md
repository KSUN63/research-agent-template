# research-agent-template

You and Claude Code draw the path to one research goal as a map and cut it into tasks. You
approve each task with one answer, and the agent then works through it in small steps whose
expected result is recorded before the work starts.

<p align="center">
  <img src="docs/assets/workflow.gif" width="100%"
       alt="Animation. One step goes around seven stages: the agent registers the expectation, you approve it, the agent works, records the result, writes the analysis with a verdict and proposes plan changes, and you accept. Next to it, hypotheses are confirmed or contradicted one after another while a gauge climbs toward the end goal.">
</p>

The animation shows one step that you approve by itself. In a plan with tasks you approve the
task once, and the steps inside it do not wait for you.

## Start a new project

Open a new Claude Code session in the folder where you keep your projects, and paste this
line. The agent asks what the project is about, creates it and tells you what to do next.

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/main/SETUP.md and follow it step by step.
```

## Adapting to an existing project

Open a new Claude Code session in the folder that holds your work, and paste this line. The
agent first asks which folder to use and how you want your own files kept, adds the
template, and then tells you to start the conversation that draws your map.

```text
Add the research template to my existing project: read https://raw.githubusercontent.com/KSUN63/research-agent-template/main/SETUP-EXISTING.md and follow it step by step.
```

## What you get

<p align="center">
  <img src="docs/assets/hypothesis-map.png" width="100%"
       alt="An illustrated project. Hypothesis H1 is confirmed, H2 is contradicted and ends in a dead end, a revised H2 is confirmed, and H3 is open on the way to the end goal. An exploratory finding branches off and leads to a proposed step. A chart below shows the distance to the goal falling after each accepted record.">
</p>

| Feature | Where | What it does |
| --- | --- | --- |
| Plan map | `docs/notebook/plan.html` | Draws the path to the end goal as a tree whose parts fold open, with a count and color for each state |
| Research map | `docs/notebook/index.html` | Shows each step with its runs, verdict and evidence, and updates itself |
| Tasks and approvals | `docs/plan/PLAN.md`, `docs/plan/approvals.jsonl` | Give each task an endpoint, its folders and a budget. You approve a task with one answer, and the agent records each decision that it makes inside the task |
| Step records | `docs/plan/steps/` | Hold each step's expected result, locked before the work, then the result and the verdict |
| Long runs | `tools/tickets.py`, `docs/long-runs.md` | Let one session work from a goal, with up to three agents at once, each in its own worktree. A ticket that waits for a Slurm job pauses |
| Proof | `tools/verify.py`, `docs/reviews/` | Shows with one command whether the project works. An agent that did not do the work files the review, and a tool runs the command behind each reported number again |
| Memory | `memory/` | Keeps what was tried, what each run cost, and what you said about how to work |
| Checks | Hooks, pre-commit and CI | Run the tests and guards on every commit. The guards that protect a result block a tool call when they cannot run |

## Set it up by hand

A new project:

```bash
uvx copier copy gh:KSUN63/research-agent-template my-project
cd my-project && git init && uv sync --all-extras && uv run pre-commit install
git add . && git commit -m "chore: generate from template"
```

An existing project, after committing your work. Copier then overwrites `README.md`,
`CLAUDE.md`, `.gitignore` and `pyproject.toml`; [ONBOARDING.md](ONBOARDING.md) shows how to
keep yours. Then start a new session in the folder and type `/onboard`.

```bash
git switch -c chore/adopt-research-agent-template
uvx copier copy gh:KSUN63/research-agent-template .
```

## More

[docs/GUIDE.md](docs/GUIDE.md) explains each route, what a project contains and how to update
it. [ONBOARDING.md](ONBOARDING.md) walks through an existing project. The
[notes of v0.1.0](docs/releases/v0.1.0.md) list what changed, what was checked, and the steps
for a project made from v0.0.2.

You need Linux or macOS, with `git`, [uv](https://docs.astral.sh/uv/) and Claude Code 2.1.358
or later.

## License

This template is released under the MIT License; see [LICENSE](LICENSE).
