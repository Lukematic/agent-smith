"""owns: nudge, checkback add, checkback list, checkback close

``awino nudge`` shows, silences or restores the prompt hook's hints.
``awino checkback`` keeps decisions and process changes until it is time to
judge them; the hook brings each one up on its day.
"""

from __future__ import annotations

from datetime import date

import typer

from awino import checkback as store
from awino import nudge as hints
from awino.cli import _echo, _workspace, app

checkback_app = typer.Typer(help="Decisions and changes to look back on.", no_args_is_help=True)


@app.command("nudge")
def nudge_command(
    switch: str = typer.Argument("status", help="on, off or status"),
) -> None:
    """Turn the hints that take the lead on or off for this project."""
    root = _workspace().state_root
    if switch not in {"on", "off", "status"}:
        _echo("REFUSED  use: awino nudge on|off|status")
        raise typer.Exit(2)
    if switch != "status":
        hints.set_off(root, switch == "off")
    state = hints.load(root)
    _echo(f"NUDGES  {'off' if state.get('off') else 'on'}")
    today = date.today().isoformat()
    for kind, until in sorted((state.get("rest") or {}).items()):
        if until > today:
            _echo(f"  {kind}: quiet until {until} (ignored {hints.IGNORED_LIMIT} times)")


def _refuse(exc: store.CheckbackError) -> None:
    _echo(f"REFUSED  {exc}")
    raise typer.Exit(2) from None


@checkback_app.command("add")
def checkback_add(
    what: str = typer.Argument(..., help="What was decided or changed, in plain words."),
    expect: str = typer.Option(..., "--expect", help="What you expect to see if it was right."),
    wait: str = typer.Option("2w", "--in", help="When to look: 10d, 2w."),
    kind: str = typer.Option("decision", "--kind", help="decision or change"),
) -> None:
    """Save a decision or change, with the day to judge it."""
    try:
        item = store.add(_workspace().state_root, kind, what, expect, wait)
    except store.CheckbackError as exc:
        _refuse(exc)
    _echo(f"SAVED  {item.id}  look back on {item.due}: {item.what}")


@checkback_app.command("list")
def checkback_list() -> None:
    """Show open check-backs, past verdicts and how often they came out right."""
    try:
        items = store.load(_workspace().state_root)
    except store.CheckbackError as exc:
        _refuse(exc)
    for item in items:
        state = f"due {item.due}" if item.open else f"{item.verdict}: {item.result}"
        _echo(f"{item.id}  {item.kind}  {item.what}  (expected: {item.expect})  {state}")
    _echo(f"SCORE  {store.score(items)}")


@checkback_app.command("close")
def checkback_close(
    item_id: str = typer.Argument(..., help="The id from awino checkback list."),
    verdict: str = typer.Option(..., "--verdict", help="right, wrong or mixed"),
    result: str = typer.Option(..., "--result", help="What actually happened."),
) -> None:
    """Record how it turned out."""
    root = _workspace().state_root
    try:
        item = store.close(root, item_id, verdict, result)
        _echo(f"CLOSED  {item.id} {item.verdict}. {store.score(store.load(root))}")
    except store.CheckbackError as exc:
        _refuse(exc)
