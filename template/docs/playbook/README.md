# Playbook

Short how-tos for procedures that worked in this project and would help again: how a
roadmap figure was drawn so that a reader understood the hypotheses, how a cluster job was
split, how a data set was cleaned. `.claude/rules/memory-and-data.md` 6.11 states the rule.

An agent writes a how-to when a procedure worked and would save time a second time. The
user decides, in a planning session, which how-to becomes a skill in `.claude/skills/`.

## Format of one how-to

File name `docs/playbook/<short-name>.md`, at most about 60 lines.

```markdown
# <What the procedure produces, in one sentence>

Used in: <step record or attempt id>, <date>. Status: draft | promoted to /<skill> | retired

## When to use it

<The situation, and one situation where it does not apply.>

## Steps

1. <A command or an action, with the file that it reads or writes.>

## What made it work

<The choices that mattered, each with the evidence: the figure, the result, the user's comment.>

## Known limits

<What was not tried, and what failed.>
```

## Index

| How-to | Produces | Used in | Status |
| --- | --- | --- | --- |
| [roadmap-figure](roadmap-figure.md) | A figure of the hypotheses, their verdicts and the way to the end goal | the template's own README | draft |
