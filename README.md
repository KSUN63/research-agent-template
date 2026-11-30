# research-agent-template

A [Copier](https://copier.readthedocs.io) template for research code that is written with an
AI coding agent and that must remain reproducible.

## Audience

Graduate students and scientists who write research code with Claude Code, alone or in a
small group, and who run part of it on a cluster.

| Item | Assumed |
| --- | --- |
| Agent | Claude Code. The rules are plain Markdown; the hooks and the skills need Claude Code. |
| Language and tools | Python 3.11 or later, `uv`, `git`, GitHub with GitHub Actions |
| System | Linux or macOS. Windows is untested. |
| Domain | Computational chemistry (default), machine learning, or general research software |

## Creating a project

```bash
uvx copier copy gh:KSUN63/research-agent-template my-project
cd my-project
git init
uv sync --all-extras
uv run pre-commit install
git add . && git commit -m "chore: generate from template"
```

Copier asks for the project title, the package name, the end goal in one sentence, the
domain, the author, the Python version and the licence.

The "Use this template" button of GitHub does not work for this repository. It copies the
files without filling them in. Use `copier copy`.

## Contents of a generated project

| Part | Purpose |
| --- | --- |
| Six rules in `.claude/rules/` | Endpoint contracts; the size of a change and of a pull request, and what to test; the working method; the order of the work; memory and data |
| Domain rules | What a contract states in the field, additional failure cases, what is never guessed |
| Eleven skills in `.claude/skills/` | `/onboard`, `/plan-project`, `/work`, and the stages of one step |
| Hooks in `.claude/hooks/` | Phase gate, frozen-value guard, lint after edit, review record before a turn ends |
| `tools/` | Attempts record, data manifest, large-file guard, frozen-value check, machine record |
| `memory/attempts.jsonl` | What was tried, what was observed, what was learned; failures included |
| `data/manifest.jsonl` | Size, SHA-256 and source of each data file; the files themselves stay out of git |
| `contracts/` | A generated registry of what each endpoint takes, returns and does on failure |
| CI and pre-commit | Every check also runs outside Claude Code |

## The three sessions

| Session | Skill | Result |
| --- | --- | --- |
| Setup | `/onboard` | `.local/environment.json`: the machine, the scheduler, and the resources that the user allowed. Untracked. |
| Planning | `/plan-project` | `docs/plan/PLAN.md`, which the user approves |
| Implementation | `/work` | One step, one reviewed pull request |

## Updating a project

```bash
copier update
```

Updates need a tagged release of this repository. Tag each release (`v0.7.0`, …).

## Developing the template

```bash
uvx --with copier --with pytest pytest tests/test_generate.py -v
```

The test generates projects for three package names, three domains and three Python
versions, runs each project's own checks, checks that invalid answers are refused, and
checks that `copier update` applies a change. A change to `template/` or `copier.yml` is not
finished until it passes.

## Status

| Item | State |
| --- | --- |
| Generated projects pass lint, types, registry checks, pre-commit and their tests | verified on Linux arm64 and macOS arm64, Python 3.11 to 3.13, Copier 9.19 |
| Invalid answers are refused; `copier update` applies a change | verified |
| Workflows on GitHub Actions | verified for Template CI on 2026-11-29: [green on `main`](https://github.com/KSUN63/research-agent-template/actions/runs/46181683243) at v0.7.0, and [red on a deliberately failing test](https://github.com/KSUN63/research-agent-template/actions/runs/46351377418) in the generation step. The workflow of a generated project has not run on GitHub. |
| Hooks and skills inside a Claude Code session | `not-verified`: the hooks are tested as subprocesses only |
| One real project through setup, planning and one step | `not-verified` |
| Use by a second person from this README alone | `not-verified` |
| macOS | `tests/test_generate.py` passes on macOS 27.2 arm64. The hooks and skills inside a Claude Code session are `not-verified` there, as on Linux. |
| Windows | untested, not supported |

## Licence

This template is released under the MIT Licence; see `LICENSE`.
