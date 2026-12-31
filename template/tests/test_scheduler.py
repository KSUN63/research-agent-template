"""Tests of how the end of a scheduler job is read: ``tools/scheduler.py`` and its two users.

``tools/tickets.py`` asks it when a ticket wakes, and ``tools/runs.py`` asks it before a run
is recorded as done. The scheduler is the stand-in of ``fake_slurm.py``.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_tickets import approved_project, ok, repo, state, ticket  # noqa: F401

from fake_slurm import FakeSlurm
from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import scheduler  # noqa: E402

NOT_COMPLETED = ("FAILED", "TIMEOUT", "OUT_OF_MEMORY", "CANCELLED", "NODE_FAIL", "PREEMPTED")


@pytest.fixture
def slurm(tmp_path: Path) -> FakeSlurm:
    return FakeSlurm(tmp_path)


def end_of(slurm: FakeSlurm, job: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / "tools" / "scheduler.py"), "end", job],
        env=slurm.env,
        capture_output=True,
        text=True,
        check=False,
    )


# -- tools/scheduler.py -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "code", "said"),
    [
        ("COMPLETED|0:0", 0, "Job 7 ended COMPLETED with exit code 0:0, as sacct reports."),
        ("FAILED|1:0", 1, "Job 7 ended FAILED with exit code 1:0, as sacct reports."),
        ("TIMEOUT|0:0", 1, "Job 7 ended TIMEOUT with exit code 0:0"),
        ("OUT_OF_MEMORY|0:125", 1, "Job 7 ended OUT_OF_MEMORY with exit code 0:125"),
        ("CANCELLED by 1000|0:0", 1, "Job 7 ended CANCELLED with exit code 0:0"),
        ("NODE_FAIL|1:0", 1, "Job 7 ended NODE_FAIL"),
        ("COMPLETED|2:0", 1, "Job 7 ended COMPLETED with exit code 2:0"),
    ],
)
def test_the_end_of_a_job_is_read_from_the_accounting(
    slurm: FakeSlurm, line: str, code: int, said: str
) -> None:
    slurm.account("7", line)
    done = end_of(slurm, "7")
    assert done.returncode == code and said in done.stdout, done.stdout + done.stderr


def test_a_job_of_several_tasks_completed_only_when_each_task_did(slurm: FakeSlurm) -> None:
    slurm.account("7", "COMPLETED|0:0", "FAILED|1:0", "COMPLETED|0:0")
    assert "ended FAILED with exit code 1:0" in end_of(slurm, "7").stdout
    slurm.account("8", "COMPLETED|0:0", "RUNNING|0:0")
    done = end_of(slurm, "8")
    assert done.returncode == 2 and "Job 8 is RUNNING, as sacct reports, and has not ended" in (
        done.stdout
    )


def test_a_cluster_without_accounting_is_asked_through_scontrol(slurm: FakeSlurm) -> None:
    slurm.no_accounting()
    slurm.control("7", "FAILED", "1:0")
    done = end_of(slurm, "7")
    assert done.returncode == 1
    assert "Job 7 ended FAILED with exit code 1:0, as scontrol reports." in done.stdout
    assert [call.split()[0] for call in slurm.calls()] == ["sacct", "scontrol"]


@pytest.mark.adversarial
def test_an_end_that_no_command_states_is_not_known_and_never_a_success(slurm: FakeSlurm) -> None:
    slurm.no_accounting()
    done = end_of(slurm, "7")
    assert done.returncode == 2 and "The end state of job 7 is not known" in done.stdout
    assert "sacct: Slurm accounting storage is disabled" in done.stdout
    end = scheduler.JobEnd("7", source="sacct: nothing")
    assert not end.known and not end.completed and end.stated == ""
    assert end_of(slurm, "7; rm x").returncode == 2


# -- tools/tickets.py: what the agent of a ticket is told when its job is over ------------


def waiting(project: Path, slurm: FakeSlurm, job: str = "601") -> None:
    """Start row 1 on a project with Slurm, and pause it for a job that is in the queue."""
    record = project / ".local" / "environment.json"
    values = json.loads(record.read_text())
    values["scheduler"]["kind"] = "slurm"
    record.write_text(json.dumps(values))
    ok(project, "start", "1")
    ok(project, "agent", "1", "agent-7")
    slurm.queue(job, "RUNNING")
    done = ticket(project, "pause", "1", "--job", job, path=slurm.path)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.adversarial
@pytest.mark.parametrize("ended", NOT_COMPLETED)
def test_a_job_that_did_not_complete_wakes_its_agent_with_that_fact(
    repo: Path,  # noqa: F811
    slurm: FakeSlurm,
    ended: str,
) -> None:
    """Before, every end of a job gave the same sentence, and the job id was erased."""
    waiting(repo, slurm)
    assert "still waits" in ticket(repo, "watch", "--minutes", "0", path=slurm.path).stdout
    slurm.queue("601")
    slurm.account("601", f"{ended}|1:0")
    assert "Wake it" in ticket(repo, "watch", "--minutes", "0", path=slurm.path).stdout
    woken = ticket(repo, "wake", "1", path=slurm.path)
    assert woken.returncode == 0, woken.stderr
    assert f"the job did not complete. Job 601 ended {ended} with exit code 1:0" in woken.stdout
    assert "finish the run as `failed` or `stopped`" in woken.stdout
    assert "Its output is not a result." in woken.stdout
    held = state(repo, 1)
    assert (held.job, held.last_job, held.job_end) == ("", "601", f"{ended} 1:0")
    assert slurm.calls("sacct"), "the accounting was asked"


def test_a_completed_job_wakes_its_agent_to_read_the_output(
    repo: Path,  # noqa: F811
    slurm: FakeSlurm,
) -> None:
    waiting(repo, slurm)
    slurm.queue("601")
    slurm.account("601", "COMPLETED|0:0")
    woken = ticket(repo, "wake", "1", path=slurm.path).stdout
    assert "Job 601 ended COMPLETED with exit code 0:0, as sacct reports." in woken
    assert "A completed job can still hold a wrong result" in woken
    assert state(repo, 1).job_end == "COMPLETED 0:0"


@pytest.mark.adversarial
def test_a_job_that_the_queue_lists_as_ended_ends_the_wait(
    repo: Path,  # noqa: F811
    slurm: FakeSlurm,
) -> None:
    """Slurm lists a job for some minutes after its end, and before that was read as waiting."""
    waiting(repo, slurm)
    slurm.queue("601", "FAILED")
    watched = ticket(repo, "watch", "--minutes", "0", path=slurm.path).stdout
    assert "job 601 is listed as FAILED" in watched and "Wake it" in watched
    woken = ticket(repo, "wake", "1", path=slurm.path).stdout
    assert "Job 601 ended FAILED, as squeue reports" in woken
    slurm.account("601", "FAILED|9:0")
    assert state(repo, 1).job_end == "FAILED", "the accounting had not caught up"


@pytest.mark.adversarial
def test_a_job_whose_end_nothing_states_is_not_reported_as_a_success(
    repo: Path,  # noqa: F811
    slurm: FakeSlurm,
) -> None:
    waiting(repo, slurm)
    slurm.queue("601")
    slurm.no_accounting()
    woken = ticket(repo, "wake", "1", path=slurm.path).stdout
    assert "because the job left the queue. The end state of job 601 is not known" in woken
    assert "Nothing here says that it succeeded" in woken
    assert state(repo, 1).job_end == "not-verified"


# -- tools/runs.py: a run is not recorded as done against the scheduler -------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "memory").mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def runs(project: Path, slurm: FakeSlurm, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / "tools" / "runs.py"), "--root", str(project), *args],
        cwd=project,
        env=slurm.env,
        capture_output=True,
        text=True,
        check=False,
    )


def started(project: Path, slurm: FakeSlurm, job: str = "") -> None:
    plan = ("plan", "Time the method", "--step", "1", "--where", "the cluster", "--cost", "1 hour")
    assert runs(project, slurm, *plan).returncode == 0
    done = runs(project, slurm, "start", "R1", *(("--job", job) if job else ()))
    assert done.returncode == 0, done.stderr


def finish(
    project: Path, slurm: FakeSlurm, outcome: str, evidence: str = "not-verified"
) -> subprocess.CompletedProcess[str]:
    end = ("--outcome", outcome, "--cost", "50 minutes", "--result", "It ended.")
    return runs(project, slurm, "finish", "R1", *end, "--evidence", evidence)


def events(project: Path) -> list[dict[str, str]]:
    lines = (project / "memory" / "runs.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


@pytest.mark.adversarial
@pytest.mark.parametrize("ended", NOT_COMPLETED)
def test_a_run_is_not_done_when_its_job_did_not_complete(
    project: Path, slurm: FakeSlurm, ended: str
) -> None:
    """Before, the agent that ran the job chose the outcome, and nothing read the scheduler."""
    started(project, slurm, "601")
    slurm.account("601", f"{ended}|1:0")
    done = finish(project, slurm, "done")
    assert done.returncode == 2
    assert f"Job 601 ended {ended} with exit code 1:0, as sacct reports" in done.stderr
    assert "the outcome of R1 is `failed` or `stopped`, and not `done`" in done.stderr
    assert [event["kind"] for event in events(project)] == ["plan", "start"]
    assert finish(project, slurm, "failed").returncode == 0
    assert events(project)[-1]["end_state"] == f"{ended} 1:0"
    assert f"job 601 ended {ended} 1:0" in runs(project, slurm, "list").stdout


def test_a_run_whose_job_completed_is_recorded_with_that_state(
    project: Path, slurm: FakeSlurm
) -> None:
    started(project, slurm, "601")
    slurm.account("601", "RUNNING|0:0")
    early = finish(project, slurm, "done")
    assert early.returncode == 2 and "Finish the run once the job is over." in early.stderr
    slurm.account("601", "COMPLETED|0:0")
    assert finish(project, slurm, "done").returncode == 0
    assert events(project)[-1]["end_state"] == "COMPLETED 0:0"


def test_a_run_without_a_stated_end_says_so(project: Path, slurm: FakeSlurm) -> None:
    started(project, slurm, "601")
    slurm.no_accounting()
    assert finish(project, slurm, "done").returncode == 0
    assert events(project)[-1]["end_state"] == "not-verified"
    bad = runs(project, slurm, "start", "R1", "--job", "x; y")
    assert bad.returncode == 2 and "not a Slurm job id" in bad.stderr


@pytest.mark.adversarial
def test_the_evidence_of_a_run_exists_and_its_checksum_is_kept(
    project: Path, slurm: FakeSlurm
) -> None:
    """Before, any text was taken as the evidence of a run."""
    started(project, slurm)
    missing = finish(project, slurm, "done", "runs/R1/out.csv")
    assert missing.returncode == 2 and "names no file or folder that exists" in missing.stderr
    assert finish(project, slurm, "done", " ").returncode == 2
    output = project / "runs" / "R1" / "out.csv"
    output.parent.mkdir(parents=True)
    output.write_text("4.1\n")
    assert finish(project, slurm, "done", "runs/R1/out.csv").returncode == 0
    last = events(project)[-1]
    assert last["evidence_sha256"] == hashlib.sha256(b"4.1\n").hexdigest()
    assert "end_state" not in last, "a run without a job has no state of the scheduler"
    assert finish(project, slurm, "done", "runs/R1").returncode == 0
    assert "evidence_sha256" not in events(project)[-1], "a folder has no single checksum"
    assert runs(project, slurm, "check").returncode == 0
