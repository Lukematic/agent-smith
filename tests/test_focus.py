"""Focus keeps the agent and the human on the mission; the Stop hook makes
due questions actually get asked; corrections and agent questions are recorded
without the model's help."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import focus, session_log, stop_guard
from awino.seeds import Issue

ROOT = Path(__file__).resolve().parents[1]


class FakeSeeds:
    def __init__(self, issues: list[Issue] | None, *, initialized: bool = True) -> None:
        self._issues = issues or []
        self.initialized = initialized

    def list_open(self, limit: int = 50) -> list[Issue]:
        return self._issues


def _issue(i: str, title: str, priority: int, status: str = "open") -> Issue:
    return Issue(id=i, title=title, status=status, type="task", priority=priority)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    p = tmp_path / "proj"
    (p / ".git").mkdir(parents=True)
    return p


# ── FOCUS block ─────────────────────────────────────────────────────────────


def test_block_shows_mission_plan_and_tasks_by_priority(project: Path) -> None:
    seeds = FakeSeeds(
        [
            _issue("s-3", "write the story", 2),
            _issue("s-1", "load the runs", 0, "in_progress"),
            _issue("s-2", "plot the traces", 1),
        ]
    )
    (project / ".awino").mkdir()
    (project / ".awino" / "heilmeier.json").write_text(
        json.dumps({"answers": {"objective": "Explain which agent runs learn best"}}),
        encoding="utf-8",
    )
    f = focus.gather(project / ".awino", project, seeds=seeds)
    text = "\n".join(focus.block(f))
    assert "mission: Explain which agent runs learn best (not confirmed)" in text
    assert "now:     s-1 P0 load the runs" in text
    assert "next:    s-2 P1 plot the traces; s-3 P2 write the story  (3 open)" in text
    assert "without announcing it" in text
    assert len(focus.block(f)) <= 7


def test_block_says_plainly_when_nothing_is_set(project: Path) -> None:
    f = focus.gather(project / ".awino", project, seeds=FakeSeeds(None, initialized=False))
    text = "\n".join(focus.block(f))
    assert "mission: none on file" in text
    assert "plan:    no open run" in text
    assert "tasks:   not tracked" in text
    assert f.mission_question  # the first onboarding question is ready to ask


def test_a_broken_tracker_never_breaks_focus(project: Path) -> None:
    class Broken(FakeSeeds):
        def list_open(self, limit: int = 50) -> list[Issue]:
            raise RuntimeError("sd crashed")

    f = focus.gather(project / ".awino", project, seeds=Broken([]))
    assert "unavailable" in "\n".join(focus.block(f))


# ── question triggers ───────────────────────────────────────────────────────


def _focus(**kw) -> focus.Focus:
    base = {"mission_question": "What outcome should this project create?", "mission_record": "x"}
    return focus.Focus(**{**base, **kw})


@pytest.mark.parametrize(
    ("text", "mode", "f", "asked", "turns", "expected"),
    [
        ("no, I meant the other runs", "direct", _focus(), [], 0, "correction"),
        ("plan the analysis of run 30", "deep-plan", _focus(), [], 0, "mission"),
        ("plan the analysis of run 30", "deep-plan", _focus(), ["mission"], 0, "tracker"),
        ("plan it", "deep-plan", _focus(mission_confirmed=True, tracker=True), [], 0, "plan"),
        ("plan it", "deep-plan", _focus(tracker=True), ["mission", "tracker"], 0, "plan"),
        ("ok continue", "direct", _focus(), [], focus.QUIZ_EVERY, "cadence"),
        ("ok continue", "direct", _focus(), [], focus.QUIZ_EVERY - 1, None),
        ("what is a harness", "consult", _focus(), [], 0, None),
    ],
)
def test_one_trigger_highest_first(text, mode, f, asked, turns, expected) -> None:
    state = focus.FocusState("s", turns, list(asked))
    quiz = focus.due(text, mode, f, state)
    assert (quiz.trigger if quiz else None) == expected


@pytest.mark.parametrize(
    ("text", "is_correction"),
    [
        ("no, the other file", True),
        ("That's not what I asked", True),
        ("I meant run 30", True),
        ("actually use the notebook", True),
        ("is there no way to plot this", False),
        ("plot runs where loss is not decreasing", False),
    ],
)
def test_correction_detection_is_anchored(text: str, is_correction: bool) -> None:
    assert focus.is_correction(text) is is_correction


def test_mission_and_tracker_are_asked_once_per_session() -> None:
    state = focus.FocusState("s")
    q = focus.due("plan it", "deep-plan", _focus(), state)
    focus.note_prompt(state, q)
    assert state.asked == ["mission"]
    q2 = focus.due("plan it", "deep-plan", _focus(), state)
    assert q2 is not None and q2.trigger == "tracker"
    focus.note_prompt(state, q2)
    focus.note_question(state)
    assert state.turns_since_question == 0
    assert focus.due("ok", "direct", _focus(), state) is None


def test_state_resets_for_a_new_session(tmp_path: Path) -> None:
    focus.save_state(tmp_path, focus.FocusState("old", 9, ["mission"]))
    fresh = focus.load_state(tmp_path, "new")
    assert (fresh.turns_since_question, fresh.asked) == (0, [])


# ── Stop-hook question check ────────────────────────────────────────────────


def _routed(quiz: str | None = "plan", skills: list[str] | None = None) -> dict:
    return {
        "session_id": "s1",
        "skills": skills or [],
        "mode": "deep-plan",
        "quiz": {"trigger": quiz, "instruction": "Ask what you missed."} if quiz else None,
    }


@pytest.mark.parametrize(
    ("blocks", "asked"),
    [
        ([{"type": "text", "text": "Here is the plan.\n\nDid I get the goal right?"}], True),
        ([{"type": "text", "text": "Is it A? Here is the plan, done."}], False),
        (
            [
                {
                    "type": "tool_use",
                    "name": "AskUserQuestion",
                    "input": {"questions": [{"question": "Which run?"}]},
                }
            ],
            True,
        ),
        (
            [{"type": "tool_use", "name": "mcp__ccd_turn__wrap_up", "input": {"ask": "Ship it?"}}],
            True,
        ),
        (
            [{"type": "tool_use", "name": "mcp__ccd_turn__wrap_up", "input": {"recap": "done"}}],
            False,
        ),
        ([], False),
    ],
)
def test_question_detection(blocks: list[dict], asked: bool) -> None:
    assert (stop_guard.question_asked(blocks) is not None) is asked


def test_stop_blocks_once_when_the_brief_question_was_not_asked() -> None:
    waiting = {**_routed(), "quiz": {"trigger": "understand", "instruction": "Ask it."}}
    silent = [{"type": "text", "text": "Plan written. Starting now."}]
    verdict = stop_guard.decide({"session_id": "s1"}, waiting, silent)
    assert verdict and verdict["decision"] == "block" and "trigger: understand" in verdict["reason"]
    assert (
        stop_guard.decide({"session_id": "s1", "stop_hook_active": True}, waiting, silent) is None
    )
    asked = [{"type": "text", "text": "Plan written. Is the goal to rank runs by learning?"}]
    assert stop_guard.decide({"session_id": "s1"}, waiting, asked) is None


def test_skill_check_still_comes_first() -> None:
    asked = [{"type": "text", "text": "Did I get it right?"}]
    verdict = stop_guard.decide(
        {"session_id": "s1"}, _routed(skills=["awino-deepplan"]), asked, strict=True
    )
    assert verdict and "no routed skill was loaded" in verdict["reason"]


# ── end to end through the real hook processes ─────────────────────────────


def _hook(event: str, payload: dict, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", event],
        input=json.dumps(payload),
        cwd=cwd,
        env={**dict(os.environ), "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _transcript(path: Path, prompt: str, *blocks: dict) -> Path:
    lines = [{"type": "user", "message": {"role": "user", "content": prompt}}]
    lines += [{"type": "assistant", "message": {"content": [b]}} for b in blocks]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def test_simulated_session_keeps_the_human_in_the_loop(project: Path, tmp_path: Path) -> None:
    """Planning turn with no mission: FOCUS shows, the mission question is due,
    a reply that skips it is not interrupted, a reply that asks it is recorded;
    a correction on the next turn is logged and demands a confirm question."""
    sid = "sim-1"
    first = _hook(
        "prompt",
        {"session_id": sid, "prompt": "let's plan the analysis of run 30 properly"},
        project,
    )
    assert first.returncode == 0, first.stderr
    assert "FOCUS  mission: none on file" in first.stdout
    assert "QUESTION DUE (mission)" in first.stdout

    skill = {"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-deepplan"}}
    silent = _transcript(
        tmp_path / "t1.jsonl", "plan", skill, {"type": "text", "text": "Plan drafted."}
    )
    blocked = _hook("stop", {"session_id": sid, "transcript_path": str(silent)}, project)
    assert blocked.stdout == ""  # guidance since 0.10.0: the conversation is not interrupted

    asked = _transcript(
        tmp_path / "t2.jsonl",
        "plan",
        skill,
        {
            "type": "text",
            "text": "Plan drafted.\n\nWhat outcome should this project create for its user?",
        },
    )
    ok = _hook(
        "stop",
        {"session_id": sid, "transcript_path": str(asked), "stop_hook_active": True},
        project,
    )
    assert ok.returncode == 0 and ok.stdout.strip() == ""

    second = _hook("prompt", {"session_id": sid, "prompt": "no, I meant run 31 not 30"}, project)
    assert "QUESTION DUE (correction)" in second.stdout

    kinds = [a.kind for a in session_log._read_all(session_log.log_path(project / ".awino", sid))]
    assert kinds.count("agent_question") == 1
    assert kinds.count("correction") == 1
    assert kinds.count("user_turn") == 2
