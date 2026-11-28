"""Append-only run ledger.

One row per unit of work, written as the unit completes rather than batched at the end. A
crashed run then loses one unit instead of a day, and partial results stay interpretable.

.. note::
   The ledger is the only authoritative output. A number that cannot be produced by a
   query over it is a number this project cannot defend.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path

from .contracts import LedgerRow

__all__ = ["Ledger", "TruncatedLedgerError"]


class TruncatedLedgerError(RuntimeError):
    """The ledger ends in a partial row, so a writer died mid-append."""


class Ledger:
    """A JSONL ledger of completed units of work.

    Append-only by construction: the class exposes no update and no delete.

    Parameters
    ----------
    path
        File that holds the rows. Parent directories are created.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, row: LedgerRow) -> None:
        """Append one row durably.

        Parameters
        ----------
        row
            The record to append.

        .. note::
           The line is serialised in full before the file is opened, so a failure during
           serialisation cannot leave a partial line. ``fsync`` means a row reported as
           written survives a power loss.
        """
        line = row.model_dump_json() + "\n"
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def read(self) -> Iterator[LedgerRow]:
        """Yield every row in order.

        Yields
        ------
            Each recorded row.

        Raises
        ------
        TruncatedLedgerError
            The final line is incomplete, which means a writer died mid-append.

        .. note::
           Skipping a truncated tail quietly is how a dataset becomes subtly wrong, so
           this reports the problem instead.
        """
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            for lineno, raw in enumerate(fh, 1):
                if not raw.endswith("\n"):
                    raise TruncatedLedgerError(
                        f"{self.path}:{lineno} is a partial row; a writer died mid-append. "
                        "Inspect and truncate deliberately rather than ignoring it."
                    )
                stripped = raw.strip()
                if not stripped:
                    continue
                yield LedgerRow.model_validate(json.loads(stripped))

    def count(self) -> int:
        """Return the number of recorded rows.

        Returns
        -------
            Count of rows the ledger holds.
        """
        return sum(1 for _ in self.read())
