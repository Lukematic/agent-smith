"""The Stop hook enforces that a routed skill was loaded - once, and fail-open."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from awino import stop_guard

SMITH_ROOT = Path(__file__).resolve().parents[1]


def _transcript(tmp_path: Path, *assistant_blocks: dict) -> Path:
    lines = [
        {"type": "user", "message": {"role": "user", "content": "earlier turn"}},
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-debug"}}
                ]
            },
        },
        {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "now"}]}},
        {
            "type": "user",
            "message": {"content": [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}]},
        },
    ]
    for block in assistant_blocks:
        lines.append({"type": "assistant", "message": {"content": [block]}})
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def _strict(*args: object, **kwargs: object) -> dict | None:
    """The routed-skill check as it blocks when opted in (advisory by default)."""
    return stop_guard.decide(*args, strict=True, **kwargs)  # type: ignore[arg-type]


def _routed(*skills: str, session: str = "s1") -> dict:
    return {"session_id": session, "skills": list(skills), "mode": "debug"}


def _payload(transcript: Path, **extra: object) -> dict:
    return {"session_id": "s1", "transcript_path": str(transcript), **extra}


def test_blocks_when_routed_skill_never_loaded(tmp_path: Path) -> None:
    # The Skill call for awino-debug happened in an *earlier* turn: it does not count.
    t = _transcript(tmp_path, {"type": "text", "text": "answered directly"})
    verdict = _strict(_payload(t), _routed("awino-debug"))
    assert verdict is not None and verdict["decision"] == "block"
    assert "awino:awino-debug" in verdict["reason"]


def test_allows_when_skill_loaded_this_turn(tmp_path: Path) -> None:
    t = _transcript(
        tmp_path, {"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-triage"}}
    )
    assert _strict(_payload(t), _routed("awino-triage")) is None


def test_a_tie_is_satisfied_by_any_shortlisted_skill(tmp_path: Path) -> None:
    t = _transcript(
        tmp_path, {"type": "tool_use", "name": "Skill", "input": {"skill": "awino-deepplan"}}
    )
    assert _strict(_payload(t), _routed("awino-rpi", "awino-deepplan")) is None


def test_a_gate_skill_receipt_counts(tmp_path: Path) -> None:
    t = _transcript(
        tmp_path,
        {"type": "tool_use", "name": "Bash", "input": {"command": "awino gate skill awino-rpi"}},
    )
    assert _strict(_payload(t), _routed("awino-rpi")) is None


def test_never_blocks_twice(tmp_path: Path) -> None:
    t = _transcript(tmp_path)
    assert _strict(_payload(t, stop_hook_active=True), _routed("awino-debug")) is None


def test_fails_open_on_unreadable_transcript(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json\n", encoding="utf-8")
    assert _strict(_payload(bad), _routed("awino-debug")) is None
    missing = tmp_path / "missing.jsonl"
    assert _strict(_payload(missing), _routed("awino-debug")) is None


def test_ignores_other_sessions_and_unrouted_turns(tmp_path: Path) -> None:
    t = _transcript(tmp_path)
    assert _strict(_payload(t), _routed("awino-debug", session="other")) is None
    assert _strict(_payload(t), _routed()) is None
    assert _strict(_payload(t), None) is None


def _hook(event: str, payload: dict, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", event],
        input=json.dumps(payload),
        cwd=cwd,
        env={**dict(os.environ), "PYTHONPATH": str(SMITH_ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def test_end_to_end_prompt_then_stop(tmp_path: Path) -> None:
    """Simulate one Claude Code turn: prompt hook routes, model skips the skill.
    Since 0.9.9 the Stop hook does not block for it; it logs skill_skipped."""
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    prompt = {"session_id": "s1", "prompt": "pytest is failing with a ValueError in the loader"}
    routed = _hook("prompt", prompt, project)
    assert routed.returncode == 0, routed.stderr
    assert "awino-debug" in routed.stdout

    t = _transcript(tmp_path, {"type": "text", "text": "Here's my guess at the bug."})
    first = _hook("stop", _payload(t), project)
    assert first.returncode == 0, first.stderr
    assert first.stdout.strip() == ""
    logged = (project / ".awino" / "session" / "s1.jsonl").read_text(encoding="utf-8")
    skipped = [json.loads(x) for x in logged.splitlines() if '"skill_skipped"' in x]
    assert skipped and skipped[-1]["text"] == "awino-debug"

    second = _hook("stop", _payload(t, stop_hook_active=True), project)
    assert second.returncode == 0
    assert second.stdout.strip() == ""


def test_a_skill_expansion_is_not_a_new_human_turn(tmp_path: Path) -> None:
    """Claude Code writes the loaded skill's text back as an isMeta user entry
    right after the Skill call. 0.9.7 took that for a human turn, so every real
    skill load fell into the "previous" turn and the guard always blocked."""
    lines = [
        {"type": "user", "message": {"role": "user", "content": "fix the bug"}},
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-debug"}}
                ]
            },
        },
        {
            "type": "user",
            "isMeta": True,
            "message": {"content": [{"type": "text", "text": "Base directory for this skill"}]},
        },
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Fixed."}]}},
    ]
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    assert _strict(_payload(path), _routed("awino-debug")) is None
