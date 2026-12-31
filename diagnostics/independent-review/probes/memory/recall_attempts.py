"""Probe: how are attempts recalled, and what happens at 2,000 attempts?

Usage: python3 recall_attempts.py <generated project>. The project is a throwaway: this
script overwrites its memory/attempts.jsonl. Run it with a Python of 3.10 or later.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(sys.argv[1]).resolve()
LOG = PROJECT / "memory" / "attempts.jsonl"


def tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "tools/memory.py", *args], cwd=PROJECT, capture_output=True, text=True
    )


def session_start() -> str:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(PROJECT)}
    done = subprocess.run(
        [sys.executable, ".claude/hooks/session_start.py"],
        input=json.dumps({"hook_event_name": "SessionStart", "source": "startup"}),
        cwd=PROJECT,
        env=env,
        capture_output=True,
        text=True,
    )
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def attempts_part(text: str) -> str:
    start = text.find("memory/attempts.jsonl holds")
    return text[start : text.find("\n\n", start)]


def record(**fields: str) -> str:
    args = ["record", "--author", "agent:probe", "--step", "3"]
    for key, value in fields.items():
        args += [f"--{key.replace('_', '-')}", value]
    done = tool(*args)
    return (done.stdout + done.stderr).strip()


print("== 1. A word in another form is not found, and the answer looks complete ==")
LOG.write_text("")
print(
    record(
        goal="Optimise the geometry of the ligand in implicit solvent",
        approach="BFGS with the default step, 500 iterations",
        outcome="failed",
        observed="The optimisation did not converge on 3 of 12 structures",
        evidence="runs/r1/opt.log",
        interpretation="The default step is too large for flexible rings",
        lesson="Start from a smaller step for macrocycles",
        retry_if="A smaller step or a different optimiser is used",
    )
)
for term in ("convergence", "optimization", "converge", "macrocycle"):
    print(f"search {term!r}:", tool("search", term).stdout.splitlines()[0])

print("\n== 2. One entry with any evidence string takes a failure off the session start ==")
failed_id = json.loads(LOG.read_text().splitlines()[0])["id"]
print("before:", attempts_part(session_start()).replace("\n", " | ")[:330])
print(
    record(
        goal="Optimise the geometry of the ligand in implicit solvent",
        approach="The same as before",
        outcome="worked",
        observed="It converged",
        evidence="trust me",
        interpretation="The earlier failure was a fluke",
        lesson="The default step is fine",
        supersedes=failed_id,
    )
)
print("after :", attempts_part(session_start()).replace("\n", " | ")[:330])

print("\n== 3. 2,000 attempts ==")
random.seed(2)
methods = "docking,free-energy perturbation,DFT single point,MD equilibration,QSAR model,conformer search,pKa prediction,active learning loop,graph network training,descriptor pipeline".split(",")
systems = [f"system {chr(65 + i)}" for i in range(20)]
symptoms = "timeout,out of memory,did not converge,NaN loss,wrong units,missing atom types,score drift,overfit,queue limit,corrupt checkpoint".split(",")
outcomes = ["worked", "failed", "partial", "inconclusive", "abandoned"]
lines = []
for n in range(2000):
    method, system, symptom = random.choice(methods), random.choice(systems), random.choice(symptoms)
    outcome = random.choices(outcomes, weights=[40, 30, 10, 10, 10])[0]
    entry = {
        "recorded_at": f"2026-{1 + n // 170:02d}-{1 + n % 28:02d}T10:00:00+00:00",
        "author": "agent:probe",
        "step": str(1 + n // 50),
        "commit": "abc1234",
        "goal": f"Get {method} to run on {system} within the budget of the step",
        "approach": f"Ran {method} on {system} with configuration C{n % 7} and seed {n}",
        "observed": f"{symptom} in {1 + n % 9} of 12 inputs; exit code {n % 3}",
        "interpretation": f"The configuration C{n % 7} is unsuitable for {system}",
        "lesson": f"For {method} on {system}, change the configuration before a retry ({symptom})",
        "outcome": outcome,
        "evidence": [f"runs/r{n}/log.txt"],
        "retry_if": "" if outcome == "worked" else "The configuration changes",
        "tags": [method.split()[0].lower()],
        "supersedes": None,
    }
    digest = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()[:6]
    entry["id"] = f"{entry['recorded_at'][:10]}-{digest}"
    lines.append(json.dumps(entry))
LOG.write_text("\n".join(lines) + "\n")
print(f"file size: {LOG.stat().st_size / 1e6:.2f} MB")
for name, args in (
    ("validate", ("validate",)),
    ("search, index rebuilt", ("search", "docking", "timeout")),
    ("search, index kept", ("search", "docking", "timeout")),
    ("search three terms", ("search", "docking", "system", "timeout")),
    ("search --outcome failed", ("search", "--outcome", "failed", "--limit", "20")),
):
    start = time.perf_counter()
    done = tool(*args)
    took = time.perf_counter() - start
    first = (done.stdout + done.stderr).splitlines()[0]
    print(f"{name}: {took:.2f} s; {first}")
start = time.perf_counter()
print(
    record(
        goal="One more",
        approach="x",
        outcome="failed",
        observed="y",
        evidence="z",
        interpretation="w",
        lesson="v",
        retry_if="u",
    ),
    f"in {time.perf_counter() - start:.2f} s",
)
start = time.perf_counter()
text = session_start()
print(f"SessionStart: {len(text)} characters in {time.perf_counter() - start:.2f} s")
print(attempts_part(text)[:900])
