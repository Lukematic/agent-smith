"""``awino best --end`` runs the session-end order."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from awino import cli


def test_best_end_runs_the_session_end_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for var in ("AWINO_HOME", "SMITH_HOME", "AWINO_PROJECT", "SMITH_PROJECT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".awino").mkdir()
    (tmp_path / ".awino" / "MISSION.md").write_text("# Mission\n", encoding="utf-8")

    result = CliRunner().invoke(cli.app, ["best", "--end"])

    assert result.exit_code == 0, result.output
    for step in ("summary", "lesson-check", "mission-refresh", "memory-write"):
        assert f"[{step}]" in result.output
