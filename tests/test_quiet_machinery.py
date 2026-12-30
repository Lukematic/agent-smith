"""0.9.13 quiet the machinery, delete nothing (mission first, P3).

docs/mission-audit.md tagged 21 commands "none": they serve none of
understand, plan, explain, notice or critique. They leave `--help` so the
default surface is about the human's work, but every one still runs and
docs/commands.md still lists them all.
"""

from __future__ import annotations

import re
from pathlib import Path

from typer.testing import CliRunner

from awino import cli
from awino.cli import QUIET_COMMANDS, registered_command_names

runner = CliRunner()


def test_every_quiet_name_is_a_real_command() -> None:
    assert set(registered_command_names()) >= QUIET_COMMANDS
    assert len(QUIET_COMMANDS) == 21


def _rows(output: str) -> set[str]:
    """Command names listed in a help screen (the first word of each row)."""
    # Typer forces a colour terminal under GITHUB_ACTIONS; the names are the same.
    output = re.sub(r"\x1b\[[0-9;]*m", "", output)
    return set(re.findall(r"^\W ([a-z][a-z0-9-]*)\s", output, re.M))


def test_quiet_commands_leave_help_but_mission_commands_stay() -> None:
    top = _rows(runner.invoke(cli.app, ["--help"]).output)
    assert not {"watch-add", "registry-json", "knowledge-update", "drift", "fetch"} & top
    assert {"understand", "explain", "critique", "best", "gate"} <= top
    gate_rows = _rows(runner.invoke(cli.app, ["gate", "--help"]).output)
    assert not {"record-completeness", "checkpoint", "score"} & gate_rows
    assert {"open", "close", "record", "plan"} <= gate_rows


def test_quiet_commands_still_run() -> None:
    for args in (["watch-list", "--help"], ["gate", "score", "--help"], ["route", "--help"]):
        result = runner.invoke(cli.app, args)
        assert result.exit_code == 0, (args, result.output)


def test_the_reference_still_lists_every_command() -> None:
    reference = (Path(__file__).parents[1] / "docs" / "commands.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| `awino ([^`]+)` \|", reference, re.M))
    assert listed >= QUIET_COMMANDS
