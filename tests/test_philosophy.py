"""The owner's philosophy where code enforces it: the mission is measurable.

The mission requires objective + success_criteria (exams with wired verify
commands); `mission --set` refuses to call a mission complete without both
(TestMeasurableMission, TestMissionSetCompletion), and the session-start
playbook renders the live mission (TestSessionStartMissionBrief).
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

import pytest
from typer.testing import CliRunner

from awino import heilmeier
from awino.cli import app as cli_app
from awino.enforce import Ledger
from awino.heilmeier import Catechism, save
from awino.playbook import STEP_SKILLS, run_event

runner = CliRunner()


# ── 3. Mission-driven and measurable: the mission schema ─────────────────────


def _cat(**answers: str) -> Catechism:
    return Catechism(answers=dict(answers), source=dict.fromkeys(answers, "human"))


class TestMeasurableMission:
    def test_empty_catechism_missing_both_required_fields(self) -> None:
        assert heilmeier.missing_mission_fields(_cat()) == [
            "objective",
            "success_criteria",
        ]

    def test_prose_only_exams_do_not_count_as_criteria(self) -> None:
        # Exams without a wired verify command are prose, not measurement.
        cat = _cat(objective="ship the thing", exams="it should feel fast")
        assert heilmeier.missing_mission_fields(cat) == ["success_criteria"]

    def test_wired_exam_satisfies_success_criteria(self) -> None:
        cat = _cat(
            objective="ship the thing",
            exams="it feels fast -> pytest tests/test_speed.py -q",
        )
        assert heilmeier.missing_mission_fields(cat) == []
        assert heilmeier.validate_mission(cat) == []

    def test_validate_errors_name_the_field_and_the_fix(self) -> None:
        problems = heilmeier.validate_mission(_cat())
        assert any("objective" in p for p in problems)
        assert any("success_criteria" in p for p in problems)
        assert all("awino mission --set" in p for p in problems)

    def test_success_criteria_returns_one_statement_per_exam_line(self) -> None:
        cat = _cat(
            objective="x",
            exams="fast -> pytest -q\nreliable -> pytest tests/test_r.py -q",
        )
        assert heilmeier.success_criteria(cat) == [
            "fast -> pytest -q",
            "reliable -> pytest tests/test_r.py -q",
        ]


# ── 3b. `mission --set` refuses an unmeasurable mission ───────────────────────


@pytest.fixture()
def mission_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    monkeypatch.chdir(project)
    return project


def _set(runner: CliRunner, key: str, text: str):
    return runner.invoke(cli_app, ["mission", "--set", f"{key}={text}"])


class TestMissionSetCompletion:
    ANSWERS: ClassVar[dict[str, str]] = {
        "objective": "ship the thing",
        "today": "manual deploys",
        "new_approach": "automate the release",
        "who_cares": "the team",
        "risks": "downtime",
        "cost": "two days",
        "duration": "one week",
    }

    def _answer_all_but_exams(self) -> None:
        for key, text in self.ANSWERS.items():
            result = _set(runner, key, text)
            assert result.exit_code == 0, result.output

    def test_complete_with_prose_exams_is_refused(self, mission_project: Path) -> None:
        self._answer_all_but_exams()
        result = _set(runner, "exams", "it should feel fast")
        assert result.exit_code == 2, result.output
        assert "REFUSED" in result.output
        assert "success_criteria" in result.output
        assert "COMPLETE" not in result.output

    def test_complete_with_wired_exam_is_accepted(self, mission_project: Path) -> None:
        self._answer_all_but_exams()
        result = _set(runner, "exams", "it feels fast -> pytest tests/test_speed.py -q")
        assert result.exit_code == 0, result.output
        assert "COMPLETE" in result.output

    def test_progressive_answering_still_works(self, mission_project: Path) -> None:
        # Setting a non-final field never triggers the completeness check.
        result = _set(runner, "objective", "ship the thing")
        assert result.exit_code == 0, result.output
        assert "QUESTION" in result.output  # next gap is asked, not refused


# ── 4a. Revisit the mission at session start ─────────────────────────────────


class TestSessionStartMissionBrief:
    def _state(self, tmp_path: Path) -> Path:
        s = tmp_path / ".awino"
        s.mkdir(parents=True, exist_ok=True)
        return s

    def test_mission_brief_step_runs_with_declared_skill(self, tmp_path: Path) -> None:
        s = self._state(tmp_path)
        lines = run_event("session-start", s, tmp_path, ledger=Ledger(s), open_seeds=[])
        joined = "\n".join(lines)
        assert "[mission-brief] skill=direct" in joined
        assert STEP_SKILLS["mission-brief"] == "direct"

    def test_mission_brief_shows_unmeasurable_mission(self, tmp_path: Path) -> None:
        s = self._state(tmp_path)
        lines = run_event("session-start", s, tmp_path, ledger=Ledger(s), open_seeds=[])
        joined = "\n".join(lines)
        assert "MISSION  (revisiting the live mission before work starts)" in joined
        assert "measurable: no (missing: objective, success_criteria)" in joined

    def test_mission_brief_renders_live_objective_and_criteria(self, tmp_path: Path) -> None:
        s = self._state(tmp_path)
        save(
            s,
            _cat(
                objective="ship the thing",
                exams="fast -> pytest -q\nreliable -> pytest tests/test_r.py -q",
            ),
        )
        lines = run_event("session-start", s, tmp_path, ledger=Ledger(s), open_seeds=[])
        joined = "\n".join(lines)
        assert "objective: ship the thing" in joined
        assert "success criteria (2):" in joined
        assert "measurable: yes" in joined
