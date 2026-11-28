"""The file cases of the adversarial battery (rule 4.3), as data.

Each case builds one bad input in a temporary directory and returns its path. A test
parametrises over :data:`FILE_CASES`, so every endpoint that reads a file receives the same
cases. A new case is added here once and then applies to every such endpoint.

The cases of rule 4.3 that concern rows and labels depend on the format of the endpoint.
An endpoint that takes rows adds them beside its own tests, and states in one line each
case that does not apply.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path


def _missing(folder: Path) -> Path:
    return folder / "absent.yaml"


def _empty(folder: Path) -> Path:
    path = folder / "empty.yaml"
    path.write_bytes(b"")
    return path


def _directory(folder: Path) -> Path:
    path = folder / "a_directory.yaml"
    path.mkdir()
    return path


def _invalid_text(folder: Path) -> Path:
    path = folder / "invalid_utf8.yaml"
    path.write_bytes(b"key: \xff\xfe\x00value\n")
    return path


def _unparseable(folder: Path) -> Path:
    path = folder / "unparseable.yaml"
    path.write_text("key: [unclosed\n  other: }\n", encoding="utf-8")
    return path


def _parses_to_nothing(folder: Path) -> Path:
    path = folder / "only_comments.yaml"
    path.write_text("# a comment and no value\n", encoding="utf-8")
    return path


def _no_usable_record(folder: Path) -> Path:
    path = folder / "a_list.yaml"
    path.write_text("- 1\n- 2\n", encoding="utf-8")
    return path


FILE_CASES: dict[str, Callable[[Path], Path]] = {
    "missing file": _missing,
    "empty file": _empty,
    "path of the wrong kind": _directory,
    "bytes that are not valid text": _invalid_text,
    "unparseable input": _unparseable,
    "input that parses to nothing": _parses_to_nothing,
    "file with no usable record": _no_usable_record,
}
