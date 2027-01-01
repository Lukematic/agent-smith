"""Bare ``awino`` prints the help; flags and subcommands are unaffected."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from awino import cli

runner = CliRunner()


@pytest.fixture
def proj(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    monkeypatch.chdir(project)
    return project


def _invoke(args: list[str]):
    return runner.invoke(cli.app, args)


def test_no_args_prints_the_help_and_writes_nothing(proj: Path) -> None:
    result = _invoke([])
    assert result.exit_code == 0, result.output
    assert "Usage:" in result.output
    assert "Commands" in result.output
    assert not (proj / ".awino").exists()


def test_help_still_works(proj: Path) -> None:
    result = _invoke(["--help"])
    assert result.exit_code == 0, result.output
    assert "A.W.I.N.O." in result.output


def test_version_still_works(proj: Path) -> None:
    result = _invoke(["--version"])
    assert result.exit_code == 0, result.output
    assert result.output.startswith("awino ")


def test_subcommand_dispatch_still_works(proj: Path) -> None:
    for args in (["gate", "--help"], ["best", "--help"]):
        result = _invoke(args)
        assert result.exit_code == 0, f"{args}: {result.output}"


def test_unknown_command_still_errors(proj: Path) -> None:
    result = _invoke(["nope"])
    assert result.exit_code != 0
