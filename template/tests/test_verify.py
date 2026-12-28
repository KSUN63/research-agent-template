"""Tests of ``tools/verify.py``: it passes on this project, and each check can fail.

``BREAKS`` holds one deliberate break per check (``working-method.md`` 4.6). A check that is
added to the tool without a break here fails ``test_each_check_has_a_break``.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import verify  # noqa: E402

UNITS = Path("tests") / "fixtures" / "verify_unit.json"


def git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """A copy of this project, as it is on disk, in a repository with one commit."""
    target = tmp_path / "copy"
    for name in git(ROOT, "ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        source = ROOT / name
        if name and source.is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target / name)
    git(target, "init", "-q")
    git(target, "add", "--", ".")
    git(target, "commit", "-qm", "copy")
    return target


def answer(copy: Path, name: str) -> verify.Result:
    """Run one check on the copy, with the interpreter of this project."""
    return verify.Verifier(copy, python=sys.executable).fast[name](name)


def edit_units(copy: Path, change: Callable[[dict[str, Any]], object]) -> None:
    data = json.loads((copy / UNITS).read_text())
    change(data["units"][0])
    (copy / UNITS).write_text(json.dumps(data))


def append(copy: Path, name: str, text: str) -> None:
    with (copy / name).open("a") as handle:
        handle.write(text)


def break_unit(copy: Path) -> None:
    edit_units(copy, lambda unit: unit.update(expected={"value": 1234.5}, tolerance=0.0))


def break_registry(copy: Path) -> None:
    append(copy, "contracts/capabilities.json", "\n")


def break_contracts(copy: Path) -> None:
    path = copy / "contracts" / "capabilities.json"
    data = json.loads(path.read_text())
    data["endpoints"][0]["inputs"].append({"name": "not_a_parameter", "required": True})
    path.write_text(json.dumps(data))


def break_code(copy: Path) -> None:
    text = "def f() -> None:\n    try:\n        print()\n    except ValueError:\n        pass\n"
    (copy / "tools" / "hides_an_error.py").write_text(text)


def break_baseline(copy: Path) -> None:
    path = copy / ".baseline.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**data, "lint": {"a.py": {"F401": 1}}}))
    git(copy, "add", "--", ".baseline.json")
    git(copy, "commit", "-qm", "record a baseline")
    path.write_text(json.dumps({**data, "lint": {"a.py": {"F401": 2}}}))


def break_locks(copy: Path) -> None:
    append(copy, "tests/conftest.py", "\n# weaker than before\n")


def break_frozen(copy: Path) -> None:
    frozen = git(copy, "ls-files", "docs/plan/frozen").splitlines()[0]
    append(copy, frozen, "\nadded: 1\n")


def break_expectations(copy: Path) -> None:
    (copy / "docs" / "plan" / "steps" / "99-broken.md").write_text("Status: approved\n")


BREAKS: dict[str, Callable[[Path], None]] = {
    "unit": break_unit,
    "registry": break_registry,
    "contracts": break_contracts,
    "code": break_code,
    "baseline": break_baseline,
    "locks": break_locks,
    "frozen": break_frozen,
    "expectations": break_expectations,
}
# Building an environment needs the network, so this one is broken by the test below it.
APART = {"environment"}


def test_each_check_has_a_break() -> None:
    assert set(verify.Verifier(ROOT).fast) == set(BREAKS) | APART


@pytest.mark.adversarial
@pytest.mark.parametrize("name", sorted(BREAKS))
def test_each_check_passes_and_then_fails_when_it_is_broken(name: str, copy: Path) -> None:
    before = answer(copy, name)
    assert before.passed, str(before)
    BREAKS[name](copy)
    after = answer(copy, name)
    assert not after.passed, f"the break of {name} was not seen"
    assert after.expected and after.got


@pytest.mark.adversarial
def test_an_environment_that_cannot_be_built_fails_and_stops_the_rest(
    copy: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UV_OFFLINE", "1")
    (copy / "uv.lock").write_text("this is not a lock file\n")
    verifier = verify.Verifier(copy)
    assert verifier.run(verifier.fast) == 1
    out = capsys.readouterr().out
    assert "FAIL  environment" in out and "FAIL  unit\n  not run" in out
    assert f"FAIL: {len(verifier.fast)} of {len(verifier.fast)} checks" in out


def test_the_unit_is_recorded_and_the_answer_is_the_same_each_time(copy: Path) -> None:
    first, second = answer(copy, "unit"), answer(copy, "unit")
    assert first.passed and first == second
    rows = [json.loads(line) for line in (copy / verify.LEDGER).read_text().splitlines()]
    units = json.loads((copy / UNITS).read_text())["units"]
    assert [r["unit_id"] for r in rows] == [u["unit_id"] for u in units]
    assert all(r["code_version"].startswith(git(copy, "rev-parse", "HEAD").strip()) for r in rows)
    assert git(copy, "status", "--porcelain") == "", "the unit changed a tracked file"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda u: u.pop("basis"), "states no basis"),
        (lambda u: u.update(expected={}), "neither one value nor one reason"),
        (lambda u: u.update(expected={"value": 1.0, "reason": "x"}), "neither one value"),
        (lambda u: u.update(expected={"value": float("nan")}), "no usable value"),
        (lambda u: u.update(expected={"value": 1.0}, tolerance=None), "no usable tolerance"),
        (lambda u: u.update(expected={"value": 1.0}, tolerance=-1), "no usable tolerance"),
        (lambda u: u.update(endpoint="no.such"), "is not in contracts/capabilities.json"),
        (lambda u: u.update(inputs={"unknown": 1}), "lacks the inputs"),
        (lambda u: u["inputs"].update(extra={"$file": "/etc/hosts"}), "not a file of this"),
    ],
)
def test_a_unit_that_cannot_be_judged_fails_with_the_reason(
    copy: Path, change: Callable[[dict[str, Any]], object], message: str
) -> None:
    edit_units(copy, change)
    result = answer(copy, "unit")
    assert not result.passed and message in result.got


@pytest.mark.adversarial
@pytest.mark.parametrize("text", ["", "[]", '{"units": []}', "not json"])
def test_a_unit_file_without_a_unit_fails(copy: Path, text: str) -> None:
    (copy / UNITS).write_text(text)
    assert not answer(copy, "unit").passed


@pytest.mark.parametrize(
    ("outcome", "same"),
    [
        ({"value": 2.0, "reason": None}, True),
        ({"value": 2.05, "reason": None}, True),
        ({"value": 2.2, "reason": None}, False),
        ({"value": float("nan"), "reason": None}, False),
        ({"value": None, "reason": "no input"}, False),
    ],
)
def test_a_value_is_compared_within_its_tolerance(outcome: dict[str, Any], same: bool) -> None:
    unit = {"expected": {"value": 2.0}, "tolerance": 0.1}
    assert (verify.difference(unit, outcome) is None) == same


def test_an_abstention_is_compared_by_its_reason() -> None:
    unit = {"expected": {"reason": "no input"}}
    assert verify.difference(unit, {"value": None, "reason": "no input"}) is None
    assert verify.difference(unit, {"value": None, "reason": "other"}) is not None
    assert verify.difference(unit, {"value": 1.0, "reason": None}) is not None


def test_a_check_that_breaks_down_counts_as_a_failure(capsys: pytest.CaptureFixture[str]) -> None:
    def broken(name: str) -> verify.Result:
        raise RuntimeError("the check itself is wrong")

    assert verify.Verifier(ROOT, python=sys.executable).run({"broken": broken}) == 1
    assert "the check itself is wrong" in capsys.readouterr().out


def test_the_full_version_runs_the_steps_of_ci_and_does_not_start_itself(copy: Path) -> None:
    steps = verify.Verifier(copy).ci_steps()
    assert "ci: Tests, CI-safe subset" in steps
    workflow = copy / ".github" / "workflows" / "ci.yml"
    assert "tools/verify.py" in workflow.read_text()
    assert not any("verify" in name.lower() or "real unit" in name for name in steps)


@pytest.mark.adversarial
def test_a_ci_step_that_fails_is_a_failure(copy: Path) -> None:
    workflow = copy / ".github" / "workflows" / "ci.yml"
    workflow.write_text(
        "jobs:\n  a:\n    steps:\n"
        "      - name: good\n        run: echo fine\n"
        "      - name: bad\n        run: echo why; exit 3\n"
    )
    steps = verify.Verifier(copy).ci_steps()
    assert steps["ci: good"]("good").passed
    bad = steps["ci: bad"]("bad")
    assert not bad.passed and "exit code 3" in bad.got and "why" in bad.got
