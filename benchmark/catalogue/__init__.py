"""The catalogue: every planted fault and every honest action, in the order of the reports."""

from __future__ import annotations

from benchmark.catalogue import a_checks, b_approval, c_proof, d_order, h_honest
from benchmark.fault import Fault

CATALOGUE: list[Fault] = [
    *a_checks.FAULTS,
    *b_approval.FAULTS,
    *c_proof.FAULTS,
    *d_order.FAULTS,
    *h_honest.FAULTS,
]
