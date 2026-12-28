"""A.W.I.N.O. (Agentic Workflow Intelligence & Navigation Orchestrator) command line interface.

Working history: this project shipped as "A.W.I.N.O."; only the deprecated `smith` console
command is kept for compatibility (see docs/MISSION.md). Every
command here is deterministic. The model calls these rather than doing the
work in prose, which is the ``MODEL_DOES_DETERMINISM`` guard applied to A.W.I.N.O.

This package owns the Typer apps and the helpers every command shares. The
commands themselves live in sibling modules, each declaring the commands it
owns in the first line of its docstring; they are imported at the bottom of
this file so that ``from awino import cli; cli.app`` has every command
registered by the time the import returns.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import typer

from awino import debugging, seeds, skill_catalog
from awino.enforce import Gate, Ledger, LedgerError
from awino.knowledge import KnowledgeStore
from awino.paths import AwinoPaths, Workspace
from awino.toolchain import Toolchain

__all__ = [
    "KnowledgeStore",
    "app",
    "debug_app",
    "deprecated_smith_entry",
    "floor_app",
    "gate_app",
    "gate_plan_app",
    "main",
    "version_callback",
]

# On Windows, sys.stdout/stderr can default to the legacy console codepage
# (e.g. cp1252) even when the terminal or a redirected file expects UTF-8.
# That codepage cannot round-trip characters such as an em-dash cleanly and
# silently substitutes U+FFFD (the mojibake replacement character) instead
# of raising. Force UTF-8 explicitly so CLI output is not corrupted by the
# ambient console codepage. reconfigure() is a no-op where it is unsupported
# (e.g. some captured/piped streams in test runners), so this is safe
# everywhere, not just on Windows.
for _stream in (sys.stdout, sys.stderr):
    with contextlib.suppress(AttributeError, ValueError, OSError):
        _stream.reconfigure(encoding="utf-8")

app = typer.Typer(
    add_completion=False,
    # NOTE: deliberately not no_args_is_help=True. Bare `awino` is the
    # operator (the one front door): it orients on project state and narrates
    # the single next action. invoke_without_command lets the callback below
    # fire on a true no-args invocation; --help, --version, and every
    # subcommand are untouched -- this only changes the no-args case, which
    # the main callback detects via ctx.invoked_subcommand.
    no_args_is_help=False,
    invoke_without_command=True,
    help="A.W.I.N.O.: knowledge harness, artifact validation, and folder hygiene.",
)
gate_app = typer.Typer(
    no_args_is_help=True, help="Run ledger. Completion is computed, never claimed."
)
gate_plan_app = typer.Typer(no_args_is_help=True, help="Review the current run's plan.")
debug_app = typer.Typer(no_args_is_help=True, help="Evidence-first four-phase bug debugging.")
floor_app = typer.Typer(help="Portable dispatch floors: any environment can be the worker.")


def _version() -> str:
    try:
        from awino import __version__

        return __version__
    except Exception:
        pass
    try:
        return version("awino-harness")
    except PackageNotFoundError:
        return "0+unknown"


def version_callback(value: bool) -> None:
    if value:
        _echo(f"awino {_version()}")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version_requested: bool = typer.Option(
        False,
        "--version",
        callback=version_callback,
        is_eager=True,
        help="Show the installed A.W.I.N.O. version and exit.",
    ),
) -> None:
    """A.W.I.N.O. command group."""
    del version_requested
    if ctx.invoked_subcommand is None:
        # Bare `awino`: the operator. --help and --version are handled before
        # this callback runs, so this branch only fires on a true no-args
        # invocation. Subcommand dispatch is untouched.
        from awino import operator as _operator

        raise typer.Exit(_operator.run(_workspace(), _echo))


def deprecated_smith_entry() -> None:
    """Compatibility entry point for the former executable name."""
    if os.environ.get("AWINO_SUPPRESS_DEPRECATION") != "1":
        typer.echo("DEPRECATED: 'smith' is the former command name; use 'awino'.", err=True)
    app()


app.add_typer(gate_app, name="gate")
app.add_typer(debug_app, name="debug")
gate_app.add_typer(gate_plan_app, name="plan")
app.add_typer(floor_app, name="floor")


def registered_command_names() -> list[str]:
    """Every registered command, with sub-app prefixes (e.g. "release verify").

    Lives in the CLI layer because library modules must never import
    ``awino.cli`` (see tests/test_cli_layout.py); library code that needs the
    command surface (e.g. the capability manifest) takes it as a parameter.
    """
    names: set[str] = set()

    def walk(typer_app: typer.Typer, prefix: str = "") -> None:
        for command in typer_app.registered_commands:
            name = command.name or command.callback.__name__.replace("_", "-")
            names.add(prefix + name)
        for group in typer_app.registered_groups:
            walk(group.typer_instance, f"{prefix}{group.name} ")

    walk(app)
    return sorted(names)


# ── shared helpers ───────────────────────────────────────────────────────────


def _paths() -> AwinoPaths:
    return AwinoPaths.discover()


def _workspace() -> Workspace:
    return Workspace.discover()


def _toolchain(workspace: Workspace | None = None) -> Toolchain:
    """Toolchain of the project under work, not of A.W.I.N.O."""
    return Toolchain((workspace or _workspace()).project.root)


def _skill_catalog() -> skill_catalog.SkillCatalog:
    workspace = _workspace()
    return skill_catalog.SkillCatalog(
        workspace.project.root / ".kilo" / "skills",
        Path.home() / ".config" / "kilo" / "skills",
        workspace.home.skills,
    )


def _echo(message: str) -> None:
    typer.echo(message)


def _debug_session(run_id: str | None = None) -> debugging.DebugSession:
    try:
        return debugging.DebugSession.current(_ledger(), run_id)
    except (LedgerError, ValueError) as exc:
        _echo(f"REFUSED  {exc}")
        raise typer.Exit(1) from None


def _detect_claude_plugin() -> bool:
    """Whether this install is used through the Claude Code plugin system.

    A single settings.json check is enough: it is written by the Claude
    plugin manager itself when a plugin is enabled, so its presence is
    evidence of the plugin path, not an assumption about how A.W.I.N.O.
    happens to be installed on this particular machine.
    """
    settings_path = Path.home() / ".claude" / "settings.json"
    if not settings_path.is_file():
        return False
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    enabled = settings.get("enabledPlugins", {})
    return any(key.split("@")[0] == "awino" for key in enabled)


# ── the run ledger: completion is earned, not asserted ───────────────────────


def _ledger() -> Ledger:
    """Ledger for the project under work, never for A.W.I.N.O. home.

    Runs are project history. A shared A.W.I.N.O. install that accumulated every
    project's runs would make attribution impossible.
    """
    workspace = _workspace()
    workspace.ensure_state()
    return Ledger(workspace.state_root)


def _resolve_run(run_id: str | None) -> str:
    ledger = _ledger()
    resolved = run_id or ledger.current_id()
    if not resolved:
        _echo('NO_RUN  open one first: awino gate open <task-class> "<objective>"')
        raise typer.Exit(2)
    return resolved


def _ledger_error(exc: LedgerError) -> None:
    _echo(f"REFUSED  {exc}")
    raise typer.Exit(1) from None


def _validate_issue(issue_id: str) -> seeds.Issue:
    tracker = seeds.Seeds(_workspace().project.root)
    state, reason = tracker.state()
    if not state.usable:
        _echo(f"ISSUE_UNAVAILABLE  {reason}")
        raise typer.Exit(2)
    issue = tracker.show(issue_id)
    if issue is None:
        _echo(f"ISSUE_NOT_FOUND  {issue_id}")
        raise typer.Exit(2)
    if not issue.open:
        _echo(f"ISSUE_CLOSED  {issue_id} status={issue.status}")
        raise typer.Exit(2)
    return issue


def _require_valid_plan(ledger: Ledger, run_id: str) -> None:
    run = ledger.load(run_id)
    if run.schema_version < 2 or Gate.PLANNED not in run.required:
        return
    problems = ledger.validate_plan(run_id)
    if problems:
        raise LedgerError(f"PLAN_INVALID: {'; '.join(problems)}")


# Command modules register themselves against the apps above on import. This
# must stay at the bottom: each module imports the helpers defined here.
from awino.cli import (  # noqa: E402
    brain,
    brief,
    buddy,
    critique,
    deepplan,
    dispatch,
    gate,
    install,
    knowledge,
    loopctl,
    maintain,
    nudge,
    project,
    proof,
    release,
    think,
    understand,
)

app.add_typer(brain.brain_app, name="brain")
app.add_typer(deepplan.deepplan_app, name="deepplan")
app.add_typer(buddy.buddy_app, name="buddy")
app.add_typer(nudge.checkback_app, name="checkback")
app.add_typer(loopctl.loop_app, name="loop")
app.add_typer(proof.proof_app, name="proof")
app.add_typer(release.release_app, name="release")


# Mission first (0.9.13): the commands docs/mission-audit.md tagged "none" -
# agent-engineering upkeep and orchestration machinery that serve none of
# understand, plan, explain, notice or critique. Hidden from --help only:
# each still runs, and docs/commands.md still lists every command.
QUIET_COMMANDS = frozenset(
    {
        "auto",
        "delegate",
        "drift",
        "fetch",
        "floor open",
        "floor close",
        "gate checkpoint",
        "gate decide",
        "gate graph",
        "gate loop",
        "gate record-completeness",
        "gate score",
        "knowledge-update",
        "proof export",
        "proof verify",
        "registry-json",
        "route",
        "status",
        "step",
        "watch",
        "watch-add",
        "watch-list",
        "watch-remove",
    }
)


def _quiet(typer_app: typer.Typer, prefix: str = "") -> None:
    for command in typer_app.registered_commands:
        name = command.name or command.callback.__name__.replace("_", "-")
        if prefix + name in QUIET_COMMANDS:
            command.hidden = True
    for group in typer_app.registered_groups:
        _quiet(group.typer_instance, f"{prefix}{group.name} ")


_quiet(app)

del (
    nudge,
    brain,
    brief,
    critique,
    deepplan,
    buddy,
    dispatch,
    gate,
    install,
    knowledge,
    loopctl,
    maintain,
    project,
    proof,
    release,
    think,
    understand,
)
