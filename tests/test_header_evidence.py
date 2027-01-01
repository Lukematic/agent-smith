"""Tests for truthful header status line generated from stored state."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from awino.cli import app


def test_header_cli_command(tmp_path: Path, monkeypatch) -> None:
    runner = CliRunner()
    monkeypatch.setenv("AWINO_PROJECT", str(tmp_path))
    (tmp_path / ".awino").mkdir(parents=True, exist_ok=True)
    result = runner.invoke(app, ["header"])
    assert result.exit_code == 0
    assert "[A.W.I.N.O. | mode:" in result.output
