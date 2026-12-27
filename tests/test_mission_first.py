"""0.9.11 mission first: understand before planning, explain before closing.

The human's mission for the tool: help them understand the problem (why it
matters to the sponsor or task lead, what solving it changes), choose the
simplest approach, and explain the result. These pin the mechanism: the
`understood` gate blocks plan approval until the brief is confirmed in the
human's words, the `explained` gate blocks close, neither can be attested,
and FOCUS keeps the why in front of every turn.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import header, mission_brief, onboarding
from awino.enforce import Ledger

ROOT = Path(__file__).resolve().parents[1]

BRIEF = {
    "Problem": "The demo file says x, which confuses every new reader today.",
    "Why it matters": "The task lead shows this file to sponsors first in every demo.",
    "What solving it changes": "Sponsors read a clear greeting instead of a stray letter.",
    "Approach": "Replace the single line in the demo file with a greeting.",
    "Why this is the smallest change": "One line; a templating system was rejected as overkill.",
    "How we will know": "Anyone opening the file reads the word hello on line one.",
}
EXPLANATION = {
    "What we did": "Changed the one line in the demo file to a greeting.",
    "Why": "Sponsors see this file first and the stray letter confused them.",
    "What we noticed": "Two other demo files start with stray letters and could get the same fix.",
    "30-second version": "The demo file now greets sponsors instead of showing a stray letter.",
}


def _doc(sections: dict[str, str]) -> str:
    return "# Doc\n\n" + "".join(f"## {h}\n\n{t}\n\n" for h, t in sections.items())


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    (project / "a.txt").write_text("x\n", encoding="utf-8")
    (project / "plan.md").write_text("# Plan\nchange a.txt\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=project, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=project,
        check=True,
    )
    return project


def _awino(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", *args],
        cwd=project,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def _open(project: Path, task_class: str = "code-change", *extra: str):
    plan = ["--plan", "plan.md"] if task_class in ("code-change", "refactor", "authoring") else []
    return _awino(
        project, "gate", "open", task_class, "greet sponsors", *plan, "--scope", "a.txt", *extra
    )


def _run_dir(project: Path) -> Path:
    ledger = Ledger(project / ".awino")
    return ledger.run_dir(ledger.current_id())


def _required(project: Path) -> list[str]:
    ledger = Ledger(project / ".awino")
    return ledger.load(ledger.current_id()).required


# ── the brief document ─────────────────────────────────────────────────────


def test_brief_validation_names_the_next_question() -> None:
    empty = mission_brief.scaffold(mission_brief.BRIEF, "Brief")
    assert mission_brief.next_missing(empty, mission_brief.BRIEF).heading == "Problem"
    partial = _doc({k: v for k, v in BRIEF.items() if k != "Approach"})
    assert mission_brief.next_missing(partial, mission_brief.BRIEF).heading == "Approach"
    assert mission_brief.problems(_doc(BRIEF), mission_brief.BRIEF) == []


def test_brief_rejects_placeholders_and_one_word_answers() -> None:
    text = _doc({**BRIEF, "Approach": "TBD", "How we will know": "tests"})
    problems = mission_brief.problems(text, mission_brief.BRIEF)
    assert any("Approach" in p and "placeholder" in p for p in problems)
    assert any("How we will know" in p and "words" in p for p in problems)


def test_scaffold_questions_do_not_count_as_answers() -> None:
    text = mission_brief.scaffold(mission_brief.BRIEF, "Brief")
    assert len(mission_brief.problems(text, mission_brief.BRIEF)) == len(mission_brief.BRIEF)


# ── which runs carry the gates ─────────────────────────────────────────────


@pytest.mark.parametrize("task_class", ["code-change", "refactor", "research", "authoring"])
def test_real_work_carries_the_mission_gates(tmp_path: Path, task_class: str) -> None:
    project = _project(tmp_path)
    opened = _open(project, task_class)
    assert opened.returncode == 0, opened.stdout + opened.stderr
    assert {"understood", "explained"} <= set(_required(project))
    assert "UNDERSTAND FIRST" in opened.stdout


@pytest.mark.parametrize("task_class", ["question", "bugfix"])
def test_questions_and_bugfixes_do_not(tmp_path: Path, task_class: str) -> None:
    project = _project(tmp_path)
    opened = _open(project, task_class)
    assert opened.returncode == 0, opened.stdout + opened.stderr
    assert not {"understood", "explained"} & set(_required(project))


def test_no_mission_skips_both_gates_and_records_why(tmp_path: Path) -> None:
    project = _project(tmp_path)
    opened = _open(project, "code-change", "--no-mission", "typo in a comment")
    assert opened.returncode == 0, opened.stdout + opened.stderr
    assert not {"understood", "explained"} & set(_required(project))
    ledger = Ledger(project / ".awino")
    waived = ledger.artifacts(ledger.current_id(), "mission-waived")
    assert waived and waived[-1].payload["reason"] == "typo in a comment"


def test_a_confirmed_project_can_turn_mission_first_off(tmp_path: Path) -> None:
    project = _project(tmp_path)
    intent = onboarding.ProjectIntent(
        mission="greet sponsors",
        confirmed_at="2026-12-17",
        workflow=onboarding.WorkflowPolicy(mission_first=False, one_task_per_session=False),
    )
    onboarding.save(project, intent)
    assert _open(project).returncode == 0
    assert "understood" not in _required(project)


# ── understand before plan, explain before close ───────────────────────────


def test_plan_approval_waits_for_the_confirmed_brief(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _open(project)
    refused = _awino(project, "gate", "plan", "approve", "--by", "human")
    assert refused.returncode == 2
    assert "UNDERSTAND_FIRST" in refused.stdout

    shown = _awino(project, "understand")
    assert "NEXT QUESTION (Problem)" in shown.stdout
    mission_brief.brief_path(_run_dir(project)).write_text(
        _doc({k: v for k, v in BRIEF.items() if k != "How we will know"}), encoding="utf-8"
    )
    incomplete = _awino(project, "understand", "confirm", "--by", "human", "--quote", "yes")
    assert incomplete.returncode == 1
    assert "How we will know" in incomplete.stdout

    mission_brief.brief_path(_run_dir(project)).write_text(_doc(BRIEF), encoding="utf-8")
    confirmed = _awino(
        project, "understand", "confirm", "--by", "human", "--quote", "yes, that is the problem"
    )
    assert confirmed.returncode == 0, confirmed.stdout
    assert "sponsors first" in confirmed.stdout
    approved = _awino(project, "gate", "plan", "approve", "--by", "human")
    assert approved.returncode == 0, approved.stdout


@pytest.mark.parametrize("gate", ["understood", "explained"])
def test_mission_gates_cannot_be_attested(tmp_path: Path, gate: str) -> None:
    project = _project(tmp_path)
    _open(project, "research")
    attested = _awino(project, "gate", "record", gate, "--attest", "done")
    assert attested.returncode == 1
    assert "never attested" in attested.stdout


def test_close_waits_for_the_explanation(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _open(project, "research")
    mission_brief.brief_path(_run_dir(project)).write_text(_doc(BRIEF), encoding="utf-8")
    assert (
        _awino(project, "understand", "confirm", "--by", "human", "--quote", "yes").returncode == 0
    )
    assert _awino(project, "gate", "record", "researched", "--cmd", "git status").returncode == 0
    refused = _awino(project, "gate", "close")
    assert refused.returncode != 0
    assert "explained" in refused.stdout

    shown = _awino(project, "explain")
    assert "WHY" in shown.stdout and "sponsors first" in shown.stdout
    mission_brief.explanation_path(_run_dir(project)).write_text(
        _doc(EXPLANATION), encoding="utf-8"
    )
    recorded = _awino(project, "explain", "record", "--by", "agent")
    assert recorded.returncode == 0, recorded.stdout
    assert "What we noticed: Two other demo files" in recorded.stdout
    closed = _awino(project, "gate", "close")
    assert closed.returncode == 0, closed.stdout


def test_waiving_the_brief_after_opening_is_recorded(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _open(project)
    waived = _awino(project, "understand", "waive", "--by", "human", "--reason", "pure rename")
    assert waived.returncode == 0, waived.stdout
    assert _awino(project, "gate", "plan", "approve", "--by", "human").returncode == 0


# ── it fires every turn ────────────────────────────────────────────────────


def _prompt_hook(project: Path, prompt: str) -> str:
    result = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "awino_hook.py"), "prompt"],
        cwd=project,
        input=json.dumps({"session_id": "s1", "prompt": prompt}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_every_turn_asks_the_next_brief_question_until_confirmed(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _open(project, "research")
    context = _prompt_hook(project, "ok, let's get going")
    assert "QUESTION DUE (understand)" in context
    assert "What is the problem" in context
    assert "brief:   not confirmed; next: Problem" in context

    mission_brief.brief_path(_run_dir(project)).write_text(_doc(BRIEF), encoding="utf-8")
    ready = _prompt_hook(project, "looks good")
    assert "ask them to confirm" in ready

    _awino(project, "understand", "confirm", "--by", "human", "--quote", "yes")
    after = _prompt_hook(project, "what next")
    assert "why:     The task lead shows this file to sponsors first" in after
    assert "changes: Sponsors read a clear greeting" in after
    assert "QUESTION DUE (understand)" not in after


# ── understanding requests route to the understanding flow ─────────────────


@pytest.mark.parametrize(
    "prompt",
    [
        "help me understand the task I am working on and why I am doing it",
        "I need to explain this project to my manager",
        "what is the bigger picture and impact of this task",
        "how can we tell the story of these results to the sponsor",
        "give me the 30 second version of what we built",
    ],
)
def test_understanding_requests_route_to_brain(prompt: str) -> None:
    from awino.cli import _skill_catalog

    facts = header.facts(ROOT / ".awino", ROOT, prompt=prompt, catalog=_skill_catalog())
    assert facts.skill == "awino-brain", (prompt, facts)


def test_a_concrete_failure_still_routes_to_debug() -> None:
    from awino.cli import _skill_catalog

    facts = header.facts(
        ROOT / ".awino",
        ROOT,
        prompt="pytest fails with a KeyError in loader.py",
        catalog=_skill_catalog(),
    )
    assert facts.skill == "awino-debug"
