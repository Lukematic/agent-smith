from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from awino import fair
from awino.spawn import Assignment, Role, Runner, spawn_one

ROOT = Path(__file__).parents[1]


def test_spawn_one_uses_fresh_real_subprocess_invocation_identities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assignment = Assignment(
        "worker",
        Role.BUILDER,
        "run the subprocess",
        ["x.py"],
        verification='python -c "pass"',
    )

    def command(_runner: Runner, _prompt: Path, *, read_only: bool) -> list[str]:
        del read_only
        return [sys.executable, "-c", 'print("worker COMPLETE")']

    monkeypatch.setattr(Runner, "command", command)
    first = spawn_one(assignment, tmp_path, tmp_path, Runner.CLAUDE)
    second = spawn_one(assignment, tmp_path, tmp_path, Runner.CLAUDE)

    assert first.outcome == second.outcome == "CLAIMED"
    assert first.invocation_id
    assert second.invocation_id
    assert first.invocation_id != second.invocation_id
    prompts = list((tmp_path / ".awino" / "state" / "assignments").glob("worker-*.md"))
    assert len(prompts) == 2
    assert prompts[0].read_bytes() != prompts[1].read_bytes()
    assert not (tmp_path / ".awino" / "assignments").exists()


@pytest.mark.parametrize(
    ("error", "outcome"),
    [(subprocess.TimeoutExpired("agent", 1), "TIMEOUT"), (OSError("cannot start"), "FAILED")],
)
def test_spawn_failure_preserves_invocation_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, outcome: str
) -> None:
    assignment = Assignment(
        "worker",
        Role.BUILDER,
        "time out",
        ["x.py"],
        verification='python -c "pass"',
    )

    def fail(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", fail)
    result = spawn_one(assignment, tmp_path, tmp_path, Runner.CLAUDE, timeout=1)

    assert result.outcome == outcome
    assert result.invocation_id.startswith("worker-")


def test_specs_directory_has_a_genuine_fair_readme() -> None:
    status = fair.inspect(ROOT / "specs", ROOT)

    assert status.ok
    body = (ROOT / "specs" / "README.md").read_text(encoding="utf-8")
    assert fair.GENERATED_MARKER not in body
    assert fair.STUB_MARKER not in body
    for principle in ("Findable", "Accessible", "Interoperable", "Reusable"):
        assert principle in body
