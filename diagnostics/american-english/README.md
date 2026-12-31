# American English and plain-English rules in the Markdown files

On 2026-12-14 the user asked for every Markdown file of the repository to use American
spelling and to follow their writing rules. This folder holds the script that converted the
spelling, its tests and the record of both passes. It is not copied into generated projects.

## Scope

All 98 tracked Markdown files were in scope: the root documents, the release plan, the
diagnostics records and the 54 files under `template/`, which every new project copies.
Python code, `copier.yml` and the tests were left alone. Their docstrings and messages still
use some British forms, and one template test checks the wording of a `copier.yml` message.

## Pass 1: spelling

`spelling.py` replaces the British words of its word map with the American forms and keeps
their capitals. It skips fenced code blocks, inline code, Jinja tags, URLs, link targets and
generated blocks. Commands, test names, paths and command-line values such as
`--decision generalise` therefore do not change. `test_spelling.py` covers those cases, and also checks that words like "analyses" and
"otherwise" stay as they are.

```bash
uvx pytest diagnostics/american-english/test_spelling.py -q -p no:cacheprovider
python3 diagnostics/american-english/spelling.py scan    # reports, changes nothing
python3 diagnostics/american-english/spelling.py apply   # rewrites the files
```

| Result | Value |
| --- | --- |
| Tests | 7 of 7 pass |
| Words replaced | 120, in 53 files |
| Most common | behaviour (24), licence (17), judgement (13), colour and its forms (19), labelled (5) |
| Replaced by hand | Three placeholders inside code blocks that an agent reads: `<email>` and `<license>` in `SETUP.md`, and "license" and "judgment" in two prompt templates |
| Scan after the pass | 0 words left |

## Pass 2: the writing rules

The template's own checker, `template/tools/unslop.py check`, found 95 sentences over its
length limit, 6 sentences with two dashes and 13 words that weaken or inflate a claim. The
avoid-list words of the user's rules appeared three times, each as a technical term that was
kept: "robust standard error" twice, which names a statistical method, and "harness adapter",
where "harness" is a noun for test code.

Each long sentence was split into shorter sentences with the same facts. `unslop.py compare`
checked every changed file against its committed version for lost facts.

| Area | Findings before | Findings left, each kept on purpose |
| --- | --- | --- |
| `template/` | 61 | 1 |
| `diagnostics/` | 46 | 18 |
| Root documents and the release plan | 13 | 1 |
| All | 120 | 20 |

The counts leave out the two writing-style findings, which were never on the list. `compare`
reported 0 lost facts for every changed file. A sentence that
began with inline code was often read as part of the sentence before it, so a subject word
was added in front, such as "The file `docs/templates/report.md`".

Two edits in `template/` turned a list set off by dashes into examples, in `/reevaluate` and
`/review-component`. Both were then reworded so that the rule still covers every item of its
kind, not only some of them.

## Kept on purpose

- **Generated blocks, 15 findings.** In `diagnostics/notebook-examples/entries/`, the text
  between `<!-- generated:NAME -->` and `<!-- /generated -->` quotes the trial's step records
  word for word, and `notebook.py check` compares the two. The first version of
  `spelling.py` changed five words inside such blocks, such as "behaviour" in two verdicts.
  Those five blocks were restored to their committed text, the script now skips generated
  blocks, and a test covers it. All 32 generated blocks match the committed text.
- **Lists of short items, 3 findings.** Two table cells of `diagnostics/plan-map/README.md`
  and row F1 of the v0.0.2 plan, which is now only in git history, which lists the seven rules that could stop
  a step.
- **One word that the checker flags, 2 findings.** In `template/.claude/rules/working-method.md` 4.5 it separates
  what has run from what is specified, implemented or tested. In
  `diagnostics/memory-separation/README.md` it separates what a fresh session does from what
  it is told to do.
- **A quoted pattern.** The two writing-style rules quote a denial that is set up to be
  answered, as an example of what to avoid.
