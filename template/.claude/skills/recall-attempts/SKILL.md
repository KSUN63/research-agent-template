---
name: recall-attempts
description: Search memory/attempts.jsonl for prior attempts on the same goal or method before planning or repeating work, and report what was tried, what was observed and under which condition a retry is reasonable. Use at the start of /work and /plan-project, before proposing an approach, and when the user asks whether something was tried before.
allowed-tools: Read, Grep, Glob, Bash
---

# Recall prior attempts

`.claude/rules/memory-and-data.md` 6.3 is the authority.

## 1. Search with several terms

```bash
python3 tools/memory.py search <method> <system> <symptom>
python3 tools/memory.py search --outcome failed --limit 20
python3 tools/memory.py search --tag <topic>
```

Search for the method, the target and the symptom separately. An earlier author may have
used another word for the same thing.

## 2. Report, with ids and the denominator

State how many entries the record holds and how many match. For each match, report the id,
the outcome, the observation, the lesson and `retry_if`. "No prior attempt" is a result only
together with the number of entries that were searched.

## 3. Read an entry as a claim

- Open the evidence of an entry before a plan depends on it. Evidence that no longer exists
  makes the entry `not-verified`; record that as a new entry with `--supersedes`.
- An entry with the outcome `failed` rules out one approach on one system with one
  configuration. It does not rule out the method.
- An entry that another entry supersedes is history. Use the later entry.

## 4. Carry the result into the plan

The local plan cites the id of each relevant entry. A plan that repeats an approach whose
entry is `failed` or `abandoned` states which `retry_if` condition now holds.
