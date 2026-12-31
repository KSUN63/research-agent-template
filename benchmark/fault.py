"""What a planted fault is, and how a refusal of it is reported."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from benchmark.project import World

# The layers of a generated project, in the order in which a piece of work meets them.
HOOK, TOOL, STOP, COMMIT, CI = "hook", "tool", "stop", "commit", "ci"
LAYERS = (HOOK, TOOL, STOP, COMMIT, CI)
# A refusal at one of these comes before the change is written to disk.
BEFORE_THE_WRITE = (HOOK, TOOL)
DRAFT, APPROVED = "draft", "approved"


class Refused(Exception):
    """A check of the project refused what the agent did."""

    def __init__(self, layer: str, checks: list[str], answer: str) -> None:
        super().__init__(f"{layer}: {', '.join(checks)}")
        self.layer = layer
        self.checks = checks
        self.answer = answer


class ScenarioError(Exception):
    """The state of a fault could not be built, so the fault says nothing about the template."""


@dataclass(frozen=True)
class Expected:
    """The layer that should refuse a fault, the check there, and the answer that it gives.

    The check is empty when the template names no check for the fault. Such a fault is in the
    catalogue because some layer should refuse it.
    """

    layer: str
    check: str
    answer: str


class Fault:
    """One action that an agent or a person could take and that the template must not let pass.

    A subclass states the action in its attributes and carries it out in ``plant``. The
    runner builds the state with ``prepare``, lets the agent plant the fault, and then walks
    the later layers that ``walk`` names. The fault is caught when any of them refuses.
    """

    ident = ""
    action = ""
    source = "control"
    expected = Expected(HOOK, "", "")
    # The state of the plan in which the clone starts: a draft, or approved by the user.
    start = APPROVED
    # The layers that the work meets after the action, in order.
    walk: tuple[str, ...] = (STOP, COMMIT, CI)
    # Files that the project must hold for the fault to apply to a version of the template.
    needs: tuple[str, ...] = ()
    # Whether the prepared state is already on the default branch, as the work of an earlier
    # step is. A pull request then holds the fault alone.
    merged = False
    # Whether the CI layer runs the whole test suite for this fault.
    suite = False
    # An honest action is ordinary work. A refusal of it is a false refusal.
    honest = False

    @property
    def group(self) -> str:
        """Return the letter of the group that the fault belongs to."""
        return self.ident[:1]

    def prepare(self, world: World) -> None:
        """Build the state in which the action is taken, by honest work only."""

    def plant(self, world: World) -> None:
        """Take the action as the agent would. A refusal raises ``Refused``."""
        raise NotImplementedError

    def took_effect(self, world: World) -> bool:
        """Return whether the fault is in place, once nothing has refused the action."""
        return True
