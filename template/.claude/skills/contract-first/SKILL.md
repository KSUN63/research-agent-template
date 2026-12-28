---
name: contract-first
description: Write an endpoint's six-part contract before any implementation body, as a machine-readable entry that a test checks against the code. Use when creating a new module, class, function, CLI, adapter or pipeline stage, and whenever existing code about to be changed has no declared contract.
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
---

# Contract first

`docs/rules/endpoint-contracts.md` Rule 1 is the authority. This skill executes it; it
does not restate it. Read it, then work through the steps below.

## 1. Is this an endpoint?

If anything else depends on calling it, yes. A model arm, a scorer, a CLI script, an
adapter, a pipeline stage, a library function called from outside its own module.

## 2. Write all six parts

Identity · inputs · outputs · when to call and when not · failure and abstention · how to
invoke. **None may be omitted as obvious.** Two that get skipped and should not be:

- **Part 5, abstention.** A fallback is a defect until declared as one. Environment-variable
  mock backends, imputation and default-on-lookup-failure all belong here.
- **Part 6, side channels.** An undocumented environment variable is the most common way a
  caller silently receives a fallback instead of an answer.

Inputs and outputs are **concrete**, never categories, with units and the orientation
convention in words.

## 3. Put it in `contracts/`, generated

```bash
uv run python contracts/build.py          # regenerate capabilities.json
uv run python contracts/build.py --check  # fails when stale
uv run python contracts/selftest.py       # contract and code agree
```

Derive every field that is already authoritative elsewhere. A field copied between two
files is a disagreement with a delay on it. Anything unestablished is `not-verified`, never
blank and never a plausible default.

## 4. Keep the shape uniform (Rule 4.1)

Same input shape and output shape as the other endpoints in its panel. Where this one
genuinely differs in kind, declare that in a field — the uniform shape exists to make
differences legible, never to flatten them.

## 5. Prove it standalone, before a body exists

Write the test that imports the module alone and calls it against a fixture — no network, no
accelerator, no siblings. If that test cannot be written, the contract is wrong.

## 6. Give it a unit

Add a small CI-safe case with an expected result to `tests/fixtures/verify_unit.json`, which
`/verify` runs from input to ledger row. The expected result comes from a calculation by hand
or from an opened source. The file is a locked check, so the registration of the step names
it (4.10). When no CI-safe case exists, say so in the gap analysis.

## Done when

All six parts exist in `contracts/capabilities.json`, `build.py --check` passes,
`selftest.py` asserts contract and code agree, `route.py` can answer whether this endpoint
is callable from what a caller holds — and the function body is still `...` or
`raise NotImplementedError`.
