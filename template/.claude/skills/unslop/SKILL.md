---
name: unslop
description: Make a page plain before a person reads it - run tools/unslop.py, have the plain-reader agent read it with fresh eyes and rewrite it, check that the rewrite kept every fact, and show the before and after when asked. Use before any Artifact, HTML page, report, slide text, plan summary or At a glance section is shown or published, and whenever the user says a text is hard to follow.
allowed-tools: Read, Write, Edit, Bash, Agent
---

# Unslop

`.claude/rules/writing-style.md` states how text for a reader is written. This skill is the
check that runs before that text reaches the reader, because an agent cannot see its own
habits in a text that it has just written.

## When

Before any of these is shown to a person or published:

- an Artifact, an HTML page or a page of the research map;
- a report, a result write-up, slide text or a status summary;
- the `## At a glance` section of `docs/plan/PLAN.md`, which the plan map draws from.

A reply in the conversation does not need the fresh-eyes pass, but it follows the same rule.

## 1. Run the check

```bash
python3 tools/unslop.py check <file>...
```

It reads Markdown, plain text and the visible text of HTML. It reports candidates and
changes nothing.

- **An error** is a gesture in place of a claim, padding that delays the point, a denial set
  up to be answered, or a sentence over 40 words. Fix each one, or keep it when it is a term
  of the field, and state that in one line.
- **A warning** is a word that weakens or inflates, two dashes in one sentence, or several
  padding words close together. Read each one and decide.

The check exits 1 while an error is left. Its lists are short on purpose, and a passing
check is not proof of a clear text.

## 2. Fresh eyes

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

Use the rewrite, or your own correction of it. Run step 1 again on the result.

## 3. Show the before and after when asked

Show the two versions side by side when the user asks for an example, and when a text
changes for the first time in a way that the user should judge. Use a two-column table or
two labelled blocks, and list under them the places where the reader got lost.

## What the reader should find

Each rule below appears in at least two independent sources. The sources are:

- plain-language guides: GOV.UK, the US Federal Plain Language Guidelines and ISO 24495-1;
- structured abstracts, and the convention of putting the bottom line first;
- lists of AI-writing signs: Wikipedia's "Signs of AI writing", and the MIT-licensed
  checkers avoid-ai-writing, vale-ai-tells and unslop.

| Check | What passes |
| --- | --- |
| The point comes first | The first lines state the goal, or the answer and its main number, and what the reader is asked to do |
| Each statement says what it is | The goal, the proposal, the finding or result, and the open question are labelled and kept apart |
| Terms are defined | Each term that a reader may not know is defined at first use; terms of the field stay as they are |
| Findings carry evidence | Each result has its number, unit, comparison and source, and an estimate says it is one |
| It can be skimmed | Parallel items are bullets of complete sentences; headings state the point |
| Nothing repeats | No paragraph restates one before it, and no closing line repeats the summary |
| Plain words | No gesture, no padding, no metaphor where a literal word exists |
