"""owns: critique

Critique the human's writing (0.9.12, mission first). The command measures;
the agent judges. It prints the counted signals with quotes, the audience the
writing is for, how this compares with the human's last critique, and the
protocol the reply must follow so the human learns the principle, not just
receives a rewrite.
"""

from __future__ import annotations

import sys
from pathlib import Path

import typer

from awino import critique as critique_lib
from awino.cli import _echo, _workspace, app

PROTOCOL = (
    "1. Say back in one line what they are trying to say, and ask if that is right.",
    "2. Name at most three problems, quoting their exact words for each.",
    "3. Show a rewrite for the audience above.",
    "4. Say why the rewrite is better as a principle they can reuse (one line each).",
    "5. Ask them to rewrite one sentence themselves, then critique that.",
)


def _trend(previous: dict, current: dict) -> str:
    parts = []
    for key, label in (
        ("long_sentences", "long sentences"),
        ("hedges", "hedges"),
        ("undefined_acronyms", "undefined acronyms"),
        ("passive", "passive"),
    ):
        before = critique_lib.per_hundred(previous, key)
        now = critique_lib.per_hundred(current, key)
        arrow = "better" if now < before else "worse" if now > before else "same"
        parts.append(f"{label} {before}->{now} per 100 words ({arrow})")
    return "; ".join(parts)


@app.command("critique")
def critique_command(
    path: Path = typer.Argument(None, help="File with the writing. Omit to read --text or stdin."),
    text: str = typer.Option("", "--text", help="The writing itself, instead of a file."),
    audience: str = typer.Option(
        "manager", "--for", help="Who will read it: manager, sponsor, peer, or general."
    ),
    remember: bool = typer.Option(
        True, "--remember/--no-remember", help="Keep the counts to show progress next time."
    ),
) -> None:
    """Measure a piece of the human's writing and print the critique protocol."""
    if audience not in critique_lib.AUDIENCES:
        _echo(f"REFUSED  --for must be one of: {', '.join(critique_lib.AUDIENCES)}")
        raise typer.Exit(2)
    if path is not None:
        resolved = path if path.is_absolute() else _workspace().project.root / path
        if not resolved.is_file():
            _echo(f"REFUSED  not a file: {resolved}")
            raise typer.Exit(2)
        body = resolved.read_text(encoding="utf-8")
    elif text:
        body = text
    elif not sys.stdin.isatty():
        body = sys.stdin.read()
    else:
        body = ""
    if not body.strip():
        _echo("REFUSED  nothing to critique: pass a file, --text, or pipe the writing in")
        raise typer.Exit(2)

    reader = critique_lib.AUDIENCES[audience]
    found = critique_lib.signals(body)
    _echo(f"CRITIQUE  {found.words} words, {found.sentences} sentences, for {reader.reader}")
    _echo(f"  lead with: {reader.lead_with}")
    _echo(f"  cut:       {reader.cut}")
    _echo(f"  length:    {reader.length}")
    _echo(f"SIGNALS (counted, not judged; long = over {critique_lib.LONG_SENTENCE} words)")
    _echo(f"  long sentences ({len(found.long_sentences)}):")
    for sentence in found.long_sentences[:3]:
        _echo(f'    "{sentence}"')
    _echo(
        f"  undefined acronyms ({len(found.undefined_acronyms)}): "
        f"{', '.join(found.undefined_acronyms) or 'none'}"
    )
    _echo(f"  hedges ({len(found.hedges)}): {', '.join(dict.fromkeys(found.hedges)) or 'none'}")
    _echo(
        f"  passive ({len(found.passive)}): "
        f"{', '.join(f'{p!r}' for p in found.passive[:4]) or 'none'}"
    )
    if remember:
        previous = critique_lib.remember(_workspace().state_root, found, audience)
        if previous:
            _echo(f"SINCE LAST  {_trend(previous, found.as_record())}")
    _echo("REPLY  follow this, in order:")
    for step in PROTOCOL:
        _echo(f"  {step}")
    _echo("  Counts are evidence, not the critique: judge clarity, claims, and order yourself.")
