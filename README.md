# research-agent-template

You and Claude Code draw the path to one research goal as a map, and the agent then works
through it in small steps whose expected result you approve before the work starts.

<p align="center">
  <img src="docs/assets/workflow.gif" width="100%"
       alt="Animation. One step goes around seven stages: the agent registers the expectation, you approve it, the agent works, records the result, writes the analysis with a verdict and proposes plan changes, and you accept. Next to it, hypotheses are confirmed or contradicted one after another while a gauge climbs toward the end goal.">
</p>

## Start a new project

Open a new Claude Code session in the folder where you keep your projects, and paste this
line. The agent asks what the project is about, creates it and tells you what to do next.

```text
Set up a new research project from the template: read https://raw.githubusercontent.com/KSUN63/research-agent-template/dev/SETUP.md and follow it step by step.
```

## Adapting to an existing project

Open a new Claude Code session in the folder that holds your work, and paste this line. The
agent first asks which folder to use and how you want your own files kept, adds the
template, and then tells you to start the conversation that draws your map.

```text
Add the research template to my existing project: read https://raw.githubusercontent.com/KSUN63/research-agent-template/dev/SETUP-EXISTING.md and follow it step by step.
```

This route is newer than the first and has not yet run end to end in a live session.

## What you get

<p align="center">
  <img src="docs/assets/hypothesis-map.png" width="100%"
       alt="An illustrated project. Hypothesis H1 is confirmed, H2 is contradicted and ends in a dead end, a revised H2 is confirmed, and H3 is open on the way to the end goal. An exploratory finding branches off and leads to a proposed step. A chart below shows the distance to the goal falling after each accepted record.">
</p>

| Feature | Where | What it does |
| --- | --- | --- |
| Plan map | `docs/notebook/plan.html` | Draws the path to the end goal as a mind map that you can comment on |
| Research map | `docs/notebook/index.html` | Shows each step with its runs, verdict and evidence, and updates itself |
| Step records | `docs/plan/steps/` | Hold each step's expected result, approved before the work, then the result and the verdict |
| Memory | `memory/` | Keeps what was tried, what each run cost, and what you said about how to work |
| Checks | Hooks, pre-commit and CI | Run the tests and guards on every commit |

## Set it up by hand

The two lines above take the newest version, from the `dev` branch. For the latest release,
replace `dev` with `main` in the address, or leave out `--vcs-ref dev` below. A new project:

```bash
uvx copier copy --vcs-ref dev gh:KSUN63/research-agent-template my-project
cd my-project && git init && uv sync --all-extras && uv run pre-commit install
git add . && git commit -m "chore: generate from template"
```

An existing project, after committing your work. Copier then overwrites `README.md`,
`CLAUDE.md`, `.gitignore` and `pyproject.toml`; [ONBOARDING.md](ONBOARDING.md) shows how to
keep yours. Then start a new session in the folder and type `/onboard`.

```bash
git switch -c chore/adopt-research-agent-template
uvx copier copy --vcs-ref dev gh:KSUN63/research-agent-template .
```

## More

- [docs/GUIDE.md](docs/GUIDE.md): what each route asks and produces, what a project
  contains, how to update a project, the known limits, and what has been tested.
- [ONBOARDING.md](ONBOARDING.md): a worked example of adapting an existing project.
- [SETUP.md](SETUP.md) and [SETUP-EXISTING.md](SETUP-EXISTING.md): the steps that the two
  lines follow.

You need Linux or macOS, with `git` and [uv](https://docs.astral.sh/uv/) installed.

## License

This template is released under the MIT License; see [LICENSE](LICENSE).
