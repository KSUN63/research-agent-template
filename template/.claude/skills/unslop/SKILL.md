---
name: unslop
description: A writing guideline for a page that a person will read - run tools/unslop.py and fix the findings whose fix makes the text clearer, optionally have the plain-reader agent read a long or important page with fresh eyes, check that a rewrite kept every fact, and show the before and after when asked. Recommended before an Artifact, HTML page, report, slide text, plan summary or At a glance section is shown or published, and whenever the user says a text is hard to follow. It never blocks work.
allowed-tools: Read, Write, Edit, Bash, Agent
---

# Unslop

`.claude/rules/writing-style.md` states how text for a reader is written. This skill helps
an agent check that text before it reaches the reader, because an agent does not easily see
its own habits in a text that it has just written. It is a guideline: clear text matters
more than a clean check, and no tool or step waits for this skill to pass.

## When

It is recommended before any of these is shown to a person or published:

- an Artifact, an HTML page or a page of the research map;
- a report, a result write-up, slide text or a status summary;
- the `## At a glance` section of `docs/plan/PLAN.md`, which the plan map draws from.

A reply in the conversation follows the same writing rule without this skill.

## 1. Run the check

```bash
python3 tools/unslop.py check <file>...
```

It reads Markdown, plain text and the visible text of HTML. It reports candidates and
changes nothing.

- **An error** is a gesture in place of a claim, padding that delays the point, a denial set
  up to be answered, or a sentence over 40 words. Fix it when the fix makes the text
  clearer. Keep it when the text is already clear, for example when the word is a term of
  the field.
- **A warning** is a word that weakens or inflates, two dashes in one sentence, or several
  padding words close together. Read each one and decide.

The script exits 1 while an error is left, so that a person can see a finding at a glance.
That exit code is advice and stops nothing. Its lists are short on purpose: a passing check
is not proof of a clear text, and a clear text may keep a finding.

## 2. Fresh eyes, for a long or important page

This step is optional. Use it for a long or important page, such as a report, a plan that
the user will approve or a page that others will read, and skip it for a short or routine
one.

Dispatch the `plain-reader` agent. Give it the path of the text, who will read it, what that
reader must decide or learn, and a path for the rewrite. Do not give it your reasoning or
the conversation.

It returns the places where it got lost, a rewrite, and the result of
`tools/unslop.py compare`. Read the rewrite against the original yourself:

- **Every fact is kept.** `compare` checks numbers, code spans and links. It cannot check a
  condition, a degree of certainty or a claim in words, so read for those.
- **Nothing is added.** A rewrite that adds a conclusion, a recommendation or a source is
  wrong, however clear it reads.
- **Each place where the reader got lost is answered**, by the rewrite or by a change that
  you make.

Use the rewrite, your own correction of it, or the original when it was already clear. When
you use a rewrite, `tools/unslop.py compare <original> <rewrite>` must report no lost fact.

## 3. Show the before and after when asked

Show the two versions side by side when the user asks for an example, and when a text
changes for the first time in a way that the user should judge. Use a two-column table or
two labeled blocks, and list under them the places where the reader got lost.

## What the reader should find

Each rule below appears in at least two independent sources. The sources are:

- plain-language guides: GOV.UK, the US Federal Plain Language Guidelines and ISO 24495-1;
- structured abstracts, and the convention of putting the bottom line first;
- lists of AI-writing signs: Wikipedia's "Signs of AI writing", and the MIT-licensed
  checkers avoid-ai-writing, vale-ai-tells and unslop.

| Check | What passes |
| --- | --- |
| The point comes first | The first lines state the goal, or the answer and its main number, and what the reader is asked to do |
| Each statement says what it is | The goal, the proposal, the finding or result, and the open question are labeled and kept apart |
| Terms are defined | Each term that a reader may not know is defined at first use; terms of the field stay as they are |
| Findings carry evidence | Each result has its number, unit, comparison and source, and an estimate says it is one |
| It can be skimmed | Parallel items are bullets of complete sentences; headings state the point |
| Nothing repeats | No paragraph restates one before it, and no closing line repeats the summary |
| Plain words | No gesture, no padding, no metaphor where a literal word exists |
