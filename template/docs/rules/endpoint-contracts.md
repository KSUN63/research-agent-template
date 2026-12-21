# Endpoint Contracts

Rules 1 and 2. What an endpoint must be, before any question of how it is built.

## Rule 1 — the endpoint contract

An **endpoint** is anything another person or agent can call to get a result. Examples are a
model arm, a scorer, a CLI script, a harness adapter, an MCP tool, a pipeline stage, and a
library function meant to be called from outside its own module. If something else depends on calling it, it
is an endpoint.

Every endpoint carries a contract, and **the contract is its documentation**. An endpoint
without one is not finished, however well it runs. A number produced by an endpoint with no
contract is not reportable, because nobody can state what was fed in or what came out.

A contract has six parts. All six are required; none may be omitted as "obvious".

1. **Identity** — a stable id, the folder that owns it, and a version.
2. **Inputs** — for each input: its name, its concrete format, where it comes from, whether
   it is required, and any naming convention. *Concrete* means the real thing a caller must
   produce, not its category. Write `runs/<run>/<ID>.csv, UTF-8, one header row, one row per
   item`, never "a table". For in-memory inputs give the dtype, shape and units.
   Where an id convention differs between the caller and the file on disk, state it — that
   mismatch is where callers break.
3. **Outputs** — the concrete format, the units, and the orientation convention spelled out
   in words: "lower = better", not a sign the reader has to infer. State what one output
   value corresponds to: one item, one pair, one group.
4. **When to call it, and when not** — the scenario the endpoint is for, and at least one
   scenario it is not for. If a result is valid only under some condition, or is a ceiling
   rather than a forecast, that belongs here and not in a report written later.
5. **Failure and abstention** — what it does when it cannot answer. Raise, return a
   sentinel with a recorded reason, or fall back to some value. **A fallback is a defect
   until it is declared as one.** This covers a mock backend chosen by an environment
   variable, imputation for a missing input, and a default path used when a lookup fails.
   Silence is the thing being ruled out: a caller must never receive a plausible number that
   did not come from the computation it asked for.
6. **How to invoke it** — the environment, the entrypoint, every environment variable or
   side channel it reads, whether it needs an accelerator, and the rough cost per unit of
   work. An undocumented side channel is the most common way a caller silently gets a
   fallback instead of an answer.

### How contracts are kept honest

- **Machine-readable, next to the code, generated or tested — never loose prose.** Prose
  drifts from the code and nothing notices. A test asserts that the contract and the code
  agree, and it fails when they disagree. A contract nothing checks is worth about as much
  as no contract.
- **Derive, never restate.** If a field is already authoritative somewhere, inherit it
  rather than copying it, so the two cannot disagree.
- **`not-verified` over a guess.** An unestablished value is written `not-verified`
  explicitly. It is never left blank and never filled with a plausible default, because a
  default is indistinguishable from a measurement once written down.
- **A contract records what the code does, not what it was meant to do.** When the two
  differ, the contract follows the code and the gap is reported.

### Reference implementation

A working instance lives in `contracts/`. New work follows its shape rather than inventing
another:

| File | Role |
| --- | --- |
| `EndpointContract` in `src/<package>/contracts.py` | The schema of a contract. There is no second copy of it. |
| `contracts/capabilities.json` | The contracts themselves — generated |
| `contracts/build.py` | Generates them; `--check` fails when stale |
| `contracts/route.py` | Answers "given what I hold, which endpoints can I call, and why not the rest" |
| `contracts/selftest.py` | Compares each contract with the signature of its entrypoint; fails on an empty registry |

**The routing tool is the point of the exercise.** A contract that only a human reads has
not earned the work; one an agent can filter on turns "which method should I use?" into a
query.

## Rule 2 — one block, one home

An endpoint lives in exactly one folder, and that folder holds its code, its environment,
its contract and its results. If results for the same endpoint exist in two places, one of
them is stale: state which, and remove or relocate it. A folder must not declare an endpoint
it did not produce.
