---
name: record-attempt
description: Append one honest entry to memory/attempts.jsonl for an approach that was tried - what was attempted, what was observed, the evidence, and the lesson. Use when a step is closed, when an approach is abandoned for another, when a spike ends, when a run gives a result that cannot be interpreted, and whenever the user says that something did not work.
allowed-tools: Read, Grep, Glob, Bash
---

# Record an attempt

`.claude/rules/memory-and-data.md` 6.1 and 6.2 are the authority.

Write the entry now, while the evidence is on the screen. An entry that is written later
from memory reports a cleaner story than the one that occurred.

## 1. Collect the evidence first

Before any sentence is written, collect what a reader can open: the command and the file
that holds its output, ledger row ids, the commit, the CI run. When there is none, the
evidence is `not-verified` and the outcome cannot be `worked`.

## 2. Choose the outcome by the worst part

| Outcome | Use when |
| --- | --- |
| `worked` | The done-condition was met, and the evidence shows it |
| `partial` | One part met its condition and another did not; the entry states which |
| `failed` | The approach was carried out and did not meet its condition |
| `abandoned` | The approach was stopped before a result; the entry states the reason |
| `inconclusive` | There is a result, and it does not decide the question |

The outcome states whether the done-condition was met and what the evidence shows. It does
not wait for the commit or for the acceptance of the step record, which come later in
`/work`.

## 3. Record

```bash
python3 tools/memory.py record \
  --step "<plan row or branch>" \
  --author "agent:<model>" \
  --goal "<what the attempt was meant to achieve>" \
  --approach "<what was done, with enough detail to repeat it>" \
  --outcome failed \
  --observed "<facts: numbers with denominators, error text, exit codes>" \
  --evidence "<command, path, row ids, commit or URL>" \
  --interpretation "<what is inferred; this may be wrong>" \
  --lesson "<what to do differently, no wider than the evidence>" \
  --retry-if "<the condition under which a retry is reasonable>" \
  --tag <topic>
```

The tool refuses an entry that breaks a rule and states the rule. Fix the entry; do not
change the outcome to make the tool accept it.

## 4. Check the text against these questions

- Does `observed` hold only what was seen? Move every "because" to `interpretation`.
- Does the lesson claim more than the evidence? "Failed on system A with configuration C"
  is a lesson. "Does not work" is not.
- Would a reader who trusts this entry skip an approach that deserves another attempt? Then
  `retry_if` is too narrow.
- Is a failure described with less detail than a success would be?

## 5. Commit

Stage `memory/attempts.jsonl` by path, in the commit of the step. When the code of the
attempt is discarded, commit the entry alone with the subject `memory: <summary>`.

To correct an earlier entry, record a new one with `--supersedes <id>`. Never edit a line.

## 6. Then re-evaluate

An attempt entry states what happened. `/reevaluate` states what it means against the
expectation that the step record locked before the work, and what changes in the plan. The
Stop hook blocks once when an entry was added and the open step record holds no result.
