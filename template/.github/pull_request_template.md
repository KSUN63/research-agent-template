<!-- One step, one pull request. `.claude/rules/change-scope.md` (Rule 3) states the limits. -->

## Step

<!-- One sentence, and the done-condition as a command with its expected result. -->

- Plan row:
- Step record: `docs/plan/steps/…`, verdict confirmed / contradicted / undecided
- Tier: trivial / standard / load-bearing

## Changes

## Reason

## Tests

<!-- The commands that were run, and the file that holds their output. -->

## Not done, not run

<!-- What this pull request does not do, and what has not been run against real inputs.
     Write "nothing" only when that is true. -->

## Checklist

- [ ] One concern. Refactoring and behaviour changes are in separate pull requests.
- [ ] Tests for the change are in this pull request. A bug fix has a test that failed before the fix.
- [ ] `contracts/capabilities.json` was regenerated when a contract changed.
- [ ] Review record: `.claude/reviews/…` (standard and load-bearing tiers).
- [ ] Attempt entries: `memory/attempts.jsonl` ids … (failed attempts included).
- [ ] Step record: approved before the work, registration unchanged, analysis accepted.
- [ ] No frozen value changed, or the decision log has the entry.
- [ ] No data file, run output or unrelated formatting.
