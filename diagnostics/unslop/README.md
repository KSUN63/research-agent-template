# The unslop step and the plain plan map

This folder records how the unslop step (`template/tools/unslop.py`, the `/unslop` skill and
the `plain-reader` agent) and the plain plan map (`## At a glance` and `template/tools/plan_map.py`)
were tested before they were merged. It is not copied into generated projects.

## What was built

- `unslop.py check` reports gesture words, padding, contrast fragments, sentences over 40
  words and stacked dashes in Markdown, HTML or text. It exits 1 on an error.
- `unslop.py compare BEFORE AFTER` reports the numbers, code spans and links that a rewrite
  lost, and exits 1 when one is lost.
- The plan map draws each node from the row's line in `## At a glance` of `PLAN.md`. A node
  is titled "Optional: ..." when the row is optional. The done-condition, budget and
  expected outcome are folded under "Details for the agent".

## Tests that ran

| Selection | Result | Where |
| --- | --- | --- |
| `template/tests/test_unslop.py` | 15 passed | the template checkout |
| `template/tests/test_tools.py` and `test_unslop.py` | 209 passed | the template checkout |
| `tests/test_generate.py` and `tests/test_generality.py` | 25 passed on f93f3f9, after the rebase onto the cleanup branch | a clean clone of the branch |

The generated projects run ruff with their own settings, which found lines over 100
characters, `zip()` without `strict=`, and curly quotes in two regular expressions. The
first full run failed 3 of 25 on these; they were fixed and the run passed.

A later attempt to drop "row N" from the status line under each node failed
`test_the_plan_page_and_the_research_map_colour_a_row_alike`, which requires both pages to
show a row's status in the same words. The change was reverted and the test was left as it is.

`zip(..., strict=True)` fails on Python 3.9, which the macOS command-line tools still ship,
so `plan_map.py` no longer calls `zip`. `tools/memory.py` already calls
`zip(..., strict=True)` and so fails on Python 3.9 too; that is outside this change.

## The demonstration

The step sentences of a trial project's plan were given to the `plain-reader` agent, which
had not seen the plan. It returned a TL;DR, one plain line per row and a list of the places
where it got lost. The map was then built from those lines in a scratch copy. The trial
project's text stays in that project; only the method is recorded here.

The reader's list showed four kinds of defect in the old node text:

- terms used before they were defined;
- labels that nothing on the map explains;
- references to documents or rows that the map does not show;
- a row whose status cell held other text, so the reader could not tell whether it was open.

## Known gaps

- The checker finds candidates. It cannot judge whether a sentence is clear; the
  `plain-reader` pass does that, and nothing checks the pass itself.
- 38 sentences over 40 words remain in the template's own rule files, which are written for
  the agent. They were left unchanged because they are outside this change.
- A quoted end goal over 40 words is reported as an error on every page that quotes it.
