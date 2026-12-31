"""Tests of ``tools/auto_mode.py``, which changes a file outside the project."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import auto_mode  # noqa: E402

OWN = {"model": "opus", "permissions": {"defaultMode": "plan", "deny": ["Read(./.env)"]}}


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    return auto_mode.settings_path()


def answer(monkeypatch: pytest.MonkeyPatch, word: str) -> None:
    monkeypatch.setattr("builtins.input", lambda _: word)


def test_a_new_file_is_made(settings: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, "y")
    assert auto_mode.install(settings, []) == 0
    assert json.loads(settings.read_text()) == {"permissions": {"defaultMode": "auto"}}


def test_other_settings_stay_and_the_earlier_file_is_kept(
    settings: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.parent.mkdir()
    settings.write_text(json.dumps(OWN))
    answer(monkeypatch, "yes")
    assert auto_mode.install(settings, ["Compute: the debug queue"]) == 0
    now = json.loads(settings.read_text())
    assert now["model"] == "opus" and now["permissions"]["deny"] == ["Read(./.env)"]
    assert now["permissions"]["defaultMode"] == "auto"
    assert now["autoMode"]["environment"] == ["$defaults", "Compute: the debug queue"]
    kept = settings.with_name(settings.name + auto_mode.BACKUP)
    assert json.loads(kept.read_text()) == OWN
    assert '-    "defaultMode": "plan",' in capsys.readouterr().out

    written = settings.read_text()
    assert auto_mode.install(settings, ["Compute: the debug queue"]) == 0
    assert settings.read_text() == written and json.loads(kept.read_text()) == OWN


@pytest.mark.adversarial
@pytest.mark.parametrize("word", ["", "n", "maybe"])
def test_without_a_yes_nothing_is_written(
    settings: Path, monkeypatch: pytest.MonkeyPatch, word: str
) -> None:
    answer(monkeypatch, word)
    assert auto_mode.install(settings, []) == 1
    assert not settings.exists()


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "text", ["{broken", "[]", '{"permissions": []}', '{"autoMode": {"environment": "x"}}']
)
def test_a_file_that_it_cannot_understand_is_left_alone(
    settings: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    settings.parent.mkdir()
    settings.write_text(text)
    answer(monkeypatch, "y")
    with pytest.raises(auto_mode.SettingsError, match="nothing was changed"):
        auto_mode.install(settings, ["a sentence"])
    assert settings.read_text() == text


@pytest.mark.adversarial
def test_an_agent_without_a_terminal_changes_nothing(tmp_path: Path) -> None:
    done = subprocess.run(
        [PYTHON, str(ROOT / "tools" / "auto_mode.py")],
        env={**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path)},
        input="y\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2 and "a person runs this in a terminal" in done.stderr
    assert not list(tmp_path.iterdir())
