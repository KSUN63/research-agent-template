---
name: stress-fixtures
description: Run an endpoint through the standard adversarial battery and assert it raises or abstains rather than returning a plausible number. Use while building any endpoint, before it is reviewed or shipped, and whenever a new way to break something is found.
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
---

# Adversarial battery

`.claude/rules/working-method.md` 4.3 holds the battery and is the authority. This skill
runs it.

## The battery is data, not per-method code

Every endpoint goes through the **same** cases. `tests/battery.py` holds the file cases as
data (`FILE_CASES`), and a test parametrises over them; `tests/test_contracts.py` shows the
pattern on `load_frozen`. Inputs that cannot be generated live in
`tests/fixtures/adversarial/`, each with its origin. A per-method special case is how a method quietly skips the
one input that breaks it. Extend the shared set whenever a new failure mode is found; never
fork it.

## Two acceptable behaviours, and only two

**Raise with a clear reason**, or **abstain with a recorded reason.** Returning a plausible
number is the failure the battery exists to catch, because nothing downstream can detect it.

```python
# Wrong: passes when the code fails for an unrelated reason
with pytest.raises(Exception):
    endpoint(bad_input)

# Right: the specific failure, and a reason a caller can act on
with pytest.raises(ValidationError) as exc:
    endpoint(bad_input)
assert "unknown field 'deptth'" in str(exc.value)
```

An abstention is asserted the same way: the sentinel **and** the recorded reason.

## Check the battery can fail (4.6)

After writing it, **state an input for which each check fails**, then break the endpoint on
purpose and confirm the matching case goes red. A battery that reports a plausible-number
case as a pass is itself the defect.

Clear `__pycache__` between the break and the re-run. Stale bytecode reports a pass against
code you just broke, and a check that can be fooled manufactures confidence.

Treat as defects until shown otherwise: a `try`/`except` around an assertion, a skip that
renders like a pass, and a comparison that normalises both sides.

## Done when

Every case in 4.3 either has a fixture or a one-line note stating why it cannot apply here.
"Not applicable" is a valid answer; silence is not.
