"""Tests of the contract registry tooling."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parent.parent


def script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "contracts" / name), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "contracts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_registry_is_current_and_agrees_with_the_code() -> None:
    check = script("build.py", "--check")
    assert check.returncode == 0, check.stderr
    selftest = script("selftest.py")
    assert selftest.returncode == 0, selftest.stderr
    assert "checked 0 endpoints" not in selftest.stdout


@pytest.mark.adversarial
def test_build_fails_on_a_package_with_no_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "emptypkg").mkdir()
    (tmp_path / "emptypkg" / "__init__.py").write_text("")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    done = script("build.py", "--check", "--package", "emptypkg")
    assert done.returncode == 1
    assert "no CONTRACT found" in done.stderr


@pytest.mark.adversarial
def test_selftest_reports_a_contract_that_disagrees_with_the_signature() -> None:
    selftest = load("selftest")
    endpoint = json.loads((ROOT / "contracts" / "capabilities.json").read_text())["endpoints"][0]
    assert selftest.check(endpoint) == []

    extra = json.loads(json.dumps(endpoint))
    extra["inputs"].append({"name": "threshold", "required": True})
    assert any("'threshold' is not a parameter" in f for f in selftest.check(extra))

    fewer = json.loads(json.dumps(endpoint))
    removed = fewer["inputs"].pop()["name"]
    assert any(f"required parameter '{removed}'" in f for f in selftest.check(fewer))

    gone = json.loads(json.dumps(endpoint))
    gone["entrypoint"] = gone["entrypoint"] + "_absent"
    assert any("does not resolve" in f for f in selftest.check(gone))


def test_ci_must_fail() -> None:
    """Fail on purpose, to show that the template CI goes red. Never merge this."""
    assert False, "deliberate failure to prove that CI can fail"
