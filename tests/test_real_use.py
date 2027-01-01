"""Bugs that only showed when every command was run the way a person runs it."""

from __future__ import annotations

import subprocess
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from awino import completion_review, fair, heilmeier
from awino.cli import app, registered_command_names
from awino.enforce import Ledger, TaskClass

ROOT = Path(__file__).resolve().parents[1]
MOST_LINES = 32_500
MOST_COMMANDS = 111


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("AWINO_PROJECT", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".awino").mkdir()
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def _review(project: Path, *scope: str) -> completion_review.ReviewReport:
    ledger = Ledger(project / ".awino")
    run = ledger.open(TaskClass.QUESTION, "change the app", file_scope=list(scope))
    return completion_review.review_run(ledger, run, project, run_toolchain=False)


def test_the_persons_own_files_are_not_clutter(project: Path) -> None:
    (project / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (project / "data").mkdir()
    (project / "data" / "a.csv").write_text("1\n", encoding="utf-8")
    assert _review(project, "app.py", "data/").blocking_tidy_findings == []


def test_a_cache_git_ignores_does_not_block_but_one_it_would_ship_does(project: Path) -> None:
    cache = project / "src" / "__pycache__"
    cache.mkdir(parents=True)
    (cache / "app.pyc").write_bytes(b"x")
    assert len(_review(project, "src/").blocking_tidy_findings) == 1
    (project / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    assert _review(project, "src/").blocking_tidy_findings == []


def test_an_empty_mission_is_not_an_answer(project: Path) -> None:
    (project / ".awino" / "project.yaml").write_text("mission: ''\n", encoding="utf-8")
    assert not heilmeier.load(project / ".awino").answers.get("objective")


def test_mission_shows_the_answer_the_person_gave(project: Path) -> None:
    (project / "README.md").write_text("# Shop\n\nSomething older.\n", encoding="utf-8")
    runner = CliRunner()
    runner.invoke(app, ["mission", "--set", "objective=Price orders without mistakes"])
    assert "MISSION   Price orders without mistakes" in runner.invoke(app, ["mission"]).output


@pytest.mark.parametrize("command", ["drift", "knowledge-update"])
def test_a_refused_lookup_is_one_line_not_a_crash(
    project: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    def refuse(_self: httpx.Client, url: str, **_: object) -> httpx.Response:
        return httpx.Response(403, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", refuse)
    result = CliRunner().invoke(app, [command])
    assert result.exit_code == 1
    assert "FETCH_FAILED  book:file list (HTTP 403)" in result.output


def test_looking_up_a_chapter_does_not_fail_the_health_check() -> None:
    assert fair.is_exempt(ROOT / "knowledge" / "accounting", ROOT)


def test_the_code_stays_small() -> None:
    """Something new has to replace something old. Raise these only on purpose."""
    files = [p for p in (ROOT / "src" / "awino").rglob("*.py") if "_vendor" not in p.parts]
    lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in files)
    assert lines <= MOST_LINES
    assert len(registered_command_names()) <= MOST_COMMANDS


def test_the_version_warning_counts_from_the_last_version_change(tmp_path: Path) -> None:
    """It once told users they were on the last git tag, which nothing installs from."""
    from awino import health
    from awino.paths import AwinoPaths

    def git(*args: str) -> None:
        who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
        subprocess.run(["git", *who, *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "version")
    git("tag", "v0.0.1")
    result = health.check_release_drift(AwinoPaths(root=tmp_path))
    assert result.health is health.Health.OK
    for number in range(health.MAX_COMMITS_PAST_VERSION + 1):
        git("commit", "-q", "--allow-empty", "-m", str(number))
    result = health.check_release_drift(AwinoPaths(root=tmp_path))
    assert result.health is health.Health.WARN
    assert "since the version last changed" in result.detail
