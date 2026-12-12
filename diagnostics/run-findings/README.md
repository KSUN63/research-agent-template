# Four findings from the first run of a locked plan

The `sar-explore` trial ran its row 0 on 2026-12-11 from a registration that the approval of
the plan had locked. The run showed four general defects of the template. This folder records
how each fix was checked. The project's own files are not copied here.

| Finding | Fix | Check |
| --- | --- | --- |
| `report.py` refused `confirmed` whenever an assumption failed, even when the expectation had said beforehand what follows if it fails | An assumption line that says "covered by the expectation" in the locked registration no longer refuses `confirmed` when it fails (rule 5.10, third edge; 5.11; `/register-step`) | `test_report_accepts_confirmed_when_the_failed_assumption_was_covered` failed on the earlier `report.py` and passes now. `test_report_refuses_confirmed_when_only_another_assumption_was_covered` shows that covering one assumption does not excuse another |
| A removal check such as "no reference to a removed path remains" fired on the step record, which names what it removed | `/adopt` writes that check to leave out `docs/plan/steps/` | Text only; not testable by a unit test |
| A session that shares a folder may be refused writes under `.claude/`, so it could not write review records to `.claude/reviews/` | Records go to `docs/reviews/`; the stop gate reads both folders (`stop_gate.py`, `/review-component`, the pull request template) | `test_stop_gate_is_cleared_only_by_a_record_of_the_present_state` now uses `docs/reviews/`; `test_stop_gate_still_reads_a_record_in_the_earlier_folder` covers projects that already wrote records there |
| An agent ended its turn twice while its reviewer subagent ran, and lost the review with the step's work staged | `/review-component` says to wait for the reviewer in the same turn, and never to end a turn with a step's work staged and the step not closed | Text only; whether agents follow it is seen in the next run |

## Results on 2026-12-11

In a project generated from the working tree, the five tests named above passed (5 passed,
141 deselected). The 13 template tests in `tests/test_generate.py` passed in 146 seconds.
