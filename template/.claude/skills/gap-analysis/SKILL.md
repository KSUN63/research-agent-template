---
name: gap-analysis
description: State the gap between what is specified, implemented, tested and actually run, as a table with three states and denominators. Use before reporting anything as finished, at every checkpoint, and whenever asked what is left.
allowed-tools: Read, Write, Grep, Glob, Bash
---

# Gap analysis

`.claude/rules/working-method.md` 4.5 is the authority.

## Four sets, not two

They are never the same set, and **the difference is the real status**.

| Unit | Specified | Implemented | Tested | Run |
| --- | --- | --- | --- | --- |
| … | present / absent / `not-verified` | … | … | … |

**Three states, never two.** A blank cell and a plausible default are both lies. Where
something was not established, the cell reads `not-verified`.

**Every negative carries its denominator.** "No unit fails this check" means nothing until
the reader knows how many units the check could run on at all. State both numbers.

## Cover the whole panel, not your own unit

A finished component in a panel of twenty that does not state what the other nineteen lack
has reported its own status and concealed the project's. The table spans every unit of work,
including the ones nobody has started.

## Classify what is missing

- **Missing implementation** — known how, not built. Schedule it.
- **Missing decision** — needs a human. Escalate it by its own name, with what it blocks and
  when it is needed. An unescalated decision silently becomes an agent's guess.
- **Missing knowledge** — nobody knows yet. The dangerous kind: it is on no task list and
  surfaces as a failed assumption halfway through something expensive.

## Also check

- Does any number the end goal requires come from a path with no provenance record?
- Can every claimed check actually fail (4.6)? State an input for which it does.
- Would any result look identical whether or not the thesis holds?
- Which tests were deselected by a marker (`compute`, `local_data`) and were therefore not run?
- Which changed lines does no test execute?

## Done when

The table is written to `docs/plan/gaps-<date>.md`, every negative carries its denominator,
every missing decision has a named owner and a date, and it was produced **before**
completion was claimed rather than when asked.
