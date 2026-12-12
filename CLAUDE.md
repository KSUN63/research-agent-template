# Working on the template itself

This repository is a Copier template. Everything under `template/` is copied into every
project that is generated from it, so it must hold for any project.

## The master rule: what is pushed here is general

A change to `template/`, `copier.yml` or the root `README.md` must apply to every project
that the template can generate. Work on one project often shows what the template lacks,
and the lesson may come here. The project's own details stay in that project.

The template supplies the mechanisms with which each project adapts to its user and builds
its own memory over many sessions: the feedback notes, the project memory, the attempts and
the step records. What those mechanisms collect belongs to the project and is committed
there, never here.

| May come here | Stays in the project |
| --- | --- |
| A rule, a skill step, a check or a tool that any project would need | The project's names, packages, paths, plans, rows and step records |
| A general example, written for no project in particular | The project's numbers: budgets, counts, frozen values, results |
| The defect that a trial found, stated without the project's details | Code, data, documents and notes copied from the project |

Before each commit, check every changed line under `template/` with one question: would this
line be true and useful in a project that has nothing to do with the one that suggested it?
When it would not, write the general form or leave the line out. A value that differs
between projects is a Copier question or a placeholder, never a default taken from one
project.

A trial project may be named only where the repository describes its own development:
`ONBOARDING.md` (the worked example), `docs/releases/` and `diagnostics/`. Nothing there is
copied into a generated project. Even there, a private project's plan, code and data are not
copied in, because this repository is public.
