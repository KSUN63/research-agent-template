"""Provenance values for ledger rows.

A ledger row records the code version and the hash of the frozen values that it ran under.
Both functions raise when the value cannot be established. Neither returns a placeholder,
because a placeholder in a provenance field reads as a measurement.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

__all__ = ["ProvenanceError", "code_version", "frozen_hash"]


class ProvenanceError(RuntimeError):
    """A provenance value cannot be established."""


def _git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProvenanceError(f"git could not run in {repo}: {exc}") from exc
    if done.returncode != 0:
        raise ProvenanceError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout


def code_version(repo: Path) -> str:
    """Return the commit that *repo* is at, with ``-dirty`` when files differ from it.

    Parameters
    ----------
    repo
        A directory inside the git repository.

    Returns
    -------
        The full commit hash, followed by ``-dirty`` when the working tree has changes.

    Raises
    ------
    ProvenanceError
        *repo* is not in a git repository, the repository has no commit, or git failed.
    """
    commit = _git(repo, "rev-parse", "HEAD").strip()
    dirty = bool(_git(repo, "status", "--porcelain").strip())
    return f"{commit}-dirty" if dirty else commit


def frozen_hash(frozen_dir: Path) -> str:
    """Return a SHA-256 over the names and the bytes of every file in *frozen_dir*.

    Parameters
    ----------
    frozen_dir
        The directory that holds the frozen values.

    Returns
    -------
        The hexadecimal digest. The digest changes when a file is added, removed, renamed
        or edited.

    Raises
    ------
    ProvenanceError
        *frozen_dir* is not a directory, or it holds no file.
    """
    if not frozen_dir.is_dir():
        raise ProvenanceError(f"frozen directory is absent: {frozen_dir}")
    files = sorted(p for p in frozen_dir.rglob("*") if p.is_file())
    if not files:
        raise ProvenanceError(f"frozen directory holds no file: {frozen_dir}")
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(frozen_dir).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()
