"""`awino reflect` replays logged requests and proposes improvements from counts."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from awino import reflect
from awino.skill_catalog import SkillCatalog

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def catalog(tmp_path: Path) -> SkillCatalog:
    return SkillCatalog(tmp_path / "p", tmp_path / "g", ROOT / "skills")


def _log(state_root: Path, sid: str, *entries: tuple[str, str]) -> None:
    path = state_root / "session" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            json.dumps({"kind": k, "text": t, "turn": i}) for i, (k, t) in enumerate(entries)
        ),
        encoding="utf-8",
    )


def test_logged_turns_reads_every_session(tmp_path: Path) -> None:
    state = tmp_path / ".awino"
    _log(state, "a", ("user_turn", "fix the KeyError"), ("correction", "no, the other file"))
    _log(state, "b", ("user_turn", "what is a harness"), ("agent_question", "which?"))
    turns, corrections = reflect.logged_turns(state)
    assert turns == ["fix the KeyError", "what is a harness"]
    assert corrections == ["no, the other file"]


def test_replay_and_render_count_modes(tmp_path: Path, catalog: SkillCatalog) -> None:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    rows = reflect.replay(
        ["pytest fails with a KeyError in loader.py", "hi", "make a plan for the release"],
        catalog,
        project,
    )
    assert [r.skill for r in rows] == ["awino-debug", None, "awino-deepplan"]
    assert not any(r.silent_miss for r in rows)
    text = reflect.render(rows, [], now=datetime(2026, 11, 20, tzinfo=UTC))
    assert "| routed to a skill | 2 | 67% |" in text
    assert "no change proposed" in text
    assert not (project / ".awino-reflect-scratch-never-created").exists()


def test_silent_miss_drives_the_first_proposal() -> None:
    miss = reflect.Replay(
        "please go over all of it and sort out whatever seems off to you", "direct", None, ()
    )
    assert miss.silent_miss
    first = reflect.proposals([miss], [])[0]
    assert "INTENT_PHRASES" in first


def test_repeated_corrections_point_to_triage() -> None:
    row = reflect.Replay("fix the KeyError", "debug", "awino-debug", ())
    props = reflect.proposals([row], ["a", "b", "c"])
    assert any("awino-triage" in p for p in props)


def test_write_lands_in_reflections(tmp_path: Path) -> None:
    path = reflect.write(tmp_path / ".awino", "x\n", now=datetime(2026, 11, 20, tzinfo=UTC))
    assert path == tmp_path / ".awino" / "reflections" / "2026-11-20.md"
    assert path.read_text(encoding="utf-8") == "x\n"


def test_due_waits_for_enough_turns_then_for_the_interval(tmp_path: Path) -> None:
    state = tmp_path / ".awino"
    now = datetime(2026, 11, 20, tzinfo=UTC)
    _log(state, "a", *[("user_turn", f"request {i}") for i in range(reflect.REFLECT_MIN_TURNS - 1)])
    assert reflect.due(state, now=now) is None
    _log(state, "b", ("user_turn", "one more"))
    assert "last reflection never" in (reflect.due(state, now=now) or "")
    reflect.write(state, "x", now=datetime(2026, 11, 16, tzinfo=UTC))
    assert reflect.due(state, now=now) is None
    assert "2026-11-16" in (reflect.due(state, now=datetime(2026, 11, 24, tzinfo=UTC)) or "")


def test_session_start_hook_prints_reflect_due(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    _log(project / ".awino", "old", *[("user_turn", f"r{i}") for i in range(25)])
    result = subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", "session-start"],
        input="{}",
        cwd=project,
        env={**dict(os.environ), "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "REFLECT DUE  25 requests logged" in result.stdout
