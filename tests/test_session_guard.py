"""One task per session means one *materially new* task, not one gated run.

0.9.7 refused any second run in a session - even Part B of the same Seed - and
opened the refused run before refusing, leaving an orphan as the current run.
These pin the intended behaviour (see project_guard's "materially new task")."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import onboarding, session_state, stop_guard
from awino.enforce import Ledger

ROOT = Path(__file__).resolve().parents[1]


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    intent = onboarding.ProjectIntent(mission="analyse agent runs", confirmed_at="2026-12-08")
    onboarding.save(project, intent)
    return project


def _awino(args: list[str], project: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", *args],
        cwd=project,
        env={**dict(os.environ), "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def _runs(project: Path) -> list[str]:
    base = project / ".awino" / "run"
    return sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


def test_a_refused_open_leaves_no_orphan_run(tmp_path: Path) -> None:
    project = _project(tmp_path)
    session_state.start(project / ".awino", "s1")
    first = _awino(["gate", "open", "question", "task A"], project)
    assert first.returncode == 0, first.stdout + first.stderr
    ledger = Ledger(project / ".awino")
    first_id = ledger.current_id()
    before = _runs(project)

    refused = _awino(["gate", "open", "question", "an unrelated task B"], project)
    assert refused.returncode == 2, refused.stdout
    assert "NEW_SESSION_REQUIRED" in refused.stdout
    assert _runs(project) == before, "the refused run was created anyway"
    assert ledger.current_id() == first_id


def test_continuing_the_same_issue_is_not_a_new_task(tmp_path: Path) -> None:
    state = tmp_path / ".awino"
    session_state.start(state, "s1")
    session_state.bind_run(state, "run-1", enforce_one_task=True, issue_id="vast_2027-1145")
    # Part B of the same Seed: allowed.
    session_state.bind_run(state, "run-2", enforce_one_task=True, issue_id="vast_2027-1145")
    # A different issue is a materially new task: still refused.
    with pytest.raises(RuntimeError, match="materially new task"):
        session_state.bind_run(state, "run-3", enforce_one_task=True, issue_id="vast_2027-2000")


def test_a_run_without_an_issue_still_needs_a_new_session(tmp_path: Path) -> None:
    state = tmp_path / ".awino"
    session_state.start(state, "s1")
    session_state.bind_run(state, "run-1", enforce_one_task=True)
    with pytest.raises(RuntimeError):
        session_state.bind_run(state, "run-2", enforce_one_task=True)


def test_continue_reason_allows_and_is_explicit(tmp_path: Path) -> None:
    state = tmp_path / ".awino"
    session_state.start(state, "s1")
    session_state.bind_run(state, "run-1", enforce_one_task=True)
    session_state.bind_run(
        state, "run-2", enforce_one_task=True, continue_reason="part B of the same analysis"
    )
    assert session_state.load(state).run_id == "run-2"


def test_stop_hook_accepts_a_better_fit_canonical_skill_on_a_tie() -> None:
    routed = {
        "session_id": "s1",
        "skills": ["awino-self-update", "awino-bootstrap", "awino-deepplan"],
        "mode": "ask",
        "quiz": None,
    }
    triage = [{"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-triage"}}]
    assert stop_guard.decide({"session_id": "s1"}, routed, triage, strict=True) is None
    # A high-confidence route still needs its own skill.
    routed_high = {**routed, "skills": ["awino-debug"], "mode": "debug"}
    assert stop_guard.decide({"session_id": "s1"}, routed_high, triage, strict=True) is not None


def test_routed_file_is_plain_json(tmp_path: Path) -> None:
    stop_guard.record(tmp_path, "s1", ["awino-rpi"], "build")
    assert (
        json.loads((tmp_path / stop_guard.ROUTED_FILE).read_text(encoding="utf-8"))["mode"]
        == "build"
    )


def test_continue_session_opens_a_second_run_and_records_why(tmp_path: Path) -> None:
    project = _project(tmp_path)
    session_state.start(project / ".awino", "s1")
    assert _awino(["gate", "open", "question", "part A"], project).returncode == 0
    second = _awino(
        ["gate", "open", "question", "part B", "--continue-session", "part B of the same task"],
        project,
    )
    assert second.returncode == 0, second.stdout + second.stderr
    run_id = Ledger(project / ".awino").current_id()
    assert run_id is not None
    run_dir = project / ".awino" / "run" / run_id
    recorded = "".join(p.read_text(encoding="utf-8") for p in run_dir.rglob("*") if p.is_file())
    assert "part B of the same task" in recorded
