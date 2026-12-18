# research-agent-template

A [Copier](https://copier.readthedocs.io) template for research code that you write with
Claude Code. You and the agent draw the path to one end goal as a map, and the agent then
works through it in small steps whose expected result you approve before the work starts.

<p align="center">
  <img src="docs/assets/workflow.gif" width="100%"
       alt="Animation. One step goes around seven stages: the agent registers the expectation, you approve it, the agent works, records the result, writes the analysis with a verdict and proposes plan changes, and you accept. Next to it, hypotheses are confirmed or contradicted one after another while a gauge climbs toward the end goal.">
</p>

## Start a new project

Open a new Claude Code session in the folder where you keep your projects, and paste this
line. The agent asks what the project is about, creates the folder and tells you what to
type next.

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/dev/SETUP.md and follow it step by step.
```

This line takes the newest version, from the `dev` branch. For the latest release, replace
`dev` with `main` in the address.

## Add it to a folder that already holds your work

Commit your work first, then run these commands in the folder. In a new Claude Code session
in the same folder, type `/onboard`.

```bash
git switch -c chore/adopt-research-agent-template
uvx copier copy --vcs-ref dev gh:KSUN63/research-agent-template .
```

This route works less well than a new project so far: the map was added to it on
2026-12-17 and has not yet run in a live session. [ONBOARDING.md](ONBOARDING.md) shows which
files Copier overwrites and how to keep yours.

## What you get

<p align="center">
  <img src="docs/assets/hypothesis-map.png" width="100%"
       alt="An illustrated project. Hypothesis H1 is confirmed, H2 is contradicted and ends in a dead end, a revised H2 is confirmed, and H3 is open on the way to the end goal. An exploratory finding branches off and leads to a proposed step. A chart below shows the distance to the goal falling after each accepted record.">
</p>

You talk through your goal and approach with the agent, approve the plan, and the agent works
through it one step at a time. The maps show every step, its runs and its verdict, and they
update themselves.

## Update a project

```bash
uvx copier update --vcs-ref dev
```

Commit your work first. Leave out `--vcs-ref dev` only for a project made from a release.

## Key features

| Feature | Where | What it does |
| --- | --- | --- |
| Plan map | `docs/notebook/plan.html` | Draws the path to the end goal as a mind map that you can comment on |
| Research map | `docs/notebook/index.html` | Shows each step with its runs, verdict and evidence, and updates itself |
| Step records | `docs/plan/steps/` | Hold each step's expected result, approved before the work, then the result and the verdict |
| Memory | `memory/` | Keeps what was tried, what each run cost, and what you said about how to work |
| Checks | Hooks, pre-commit and CI | Run the tests and guards on every commit |

## More

- [docs/GUIDE.md](docs/GUIDE.md): what each route asks and produces, what a project
  contains, the known limits, and what has been tested.
- [ONBOARDING.md](ONBOARDING.md): a worked example of the existing-folder route.
- [SETUP.md](SETUP.md): the steps that the setup line follows.

Use Linux or macOS, with `git` and [uv](https://docs.astral.sh/uv/) installed. The template is
released under the MIT License; see `LICENSE`.
