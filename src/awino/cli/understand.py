"""owns: understand confirm, understand waive, explain record

Mission first (0.9.11). `awino understand` walks the task brief one question
at a time before the plan; `awino explain` closes the task with what we did,
why, and what we noticed. Each satisfies its gate only through these
commands, never through `gate record --attest`.
"""

from __future__ import annotations

import typer

from awino import mission_brief
from awino.cli import _echo, _ledger, _ledger_error, _resolve_run, app
from awino.enforce import Gate, LedgerError

understand_app = typer.Typer(
    no_args_is_help=False,
    help="Understand the task before planning it: the brief, one question at a time.",
)
explain_app = typer.Typer(
    no_args_is_help=False,
    help="Explain the result: what we did, why, and what we noticed.",
)


def _requires(run_id: str, gate: Gate) -> bool:
    return str(gate) in _ledger().load(run_id).required


def _satisfied(run_id: str, gate: Gate) -> bool:
    return any(e.gate == str(gate) and e.passed for e in _ledger().evidence(run_id))


def _not_required(run_id: str, gate: Gate) -> None:
    run = _ledger().load(run_id)
    waived = _ledger().artifacts(run_id, "mission-waived")
    why = f"waived: {waived[-1].payload.get('reason', '')}" if waived else f"class {run.task_class}"
    _echo(f"NOT_REQUIRED  run {run_id} does not carry the {gate} gate ({why}).")


def _report(path, sections, title: str, objective: str) -> str:
    """Create the scaffold if needed, print the section status, return the text."""
    if not path.is_file():
        path.write_text(mission_brief.scaffold(sections, f"{title}: {objective}"), encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    parsed = mission_brief.parse(text)
    for section in sections:
        body = parsed.get(section.heading.lower())
        ok = not mission_brief.problems(f"## {section.heading}\n{body or ''}", (section,))
        mark = "x" if ok else " "
        _echo(f"  [{mark}] {section.heading}")
    return text


@understand_app.callback(invoke_without_command=True)
def understand_default(
    ctx: typer.Context,
    run_id: str = typer.Option(None, "--run", help="Run id, defaults to current"),
) -> None:
    """Show the task brief and the one question to ask next."""
    if ctx.invoked_subcommand is not None:
        return
    resolved = _resolve_run(run_id)
    if not _requires(resolved, Gate.UNDERSTOOD):
        _not_required(resolved, Gate.UNDERSTOOD)
        return
    run = _ledger().load(resolved)
    path = mission_brief.brief_path(_ledger().run_dir(resolved))
    _echo(f"TASK BRIEF  {path}")
    text = _report(path, mission_brief.BRIEF, "Brief", run.objective)
    if _satisfied(resolved, Gate.UNDERSTOOD):
        _echo("CONFIRMED  the brief is confirmed; plan and build in service of it.")
        return
    nxt = mission_brief.next_missing(text, mission_brief.BRIEF)
    if nxt is not None:
        _echo(f"NEXT QUESTION ({nxt.heading}): {nxt.question}")
        _echo("  Ask the human this one question, with your proposed answer for them to")
        _echo(f"  correct. Write their answer under '## {nxt.heading}' in the brief.")
        return
    _echo("READY TO CONFIRM  show the human the whole brief, then record their words:")
    _echo('  awino understand confirm --by human --quote "<their words>"')


@understand_app.command("confirm")
def understand_confirm(
    by: str = typer.Option(..., "--by", help="Who confirmed the brief."),
    quote: str = typer.Option(..., "--quote", help="Their words confirming it."),
    run_id: str = typer.Option(None, "--run"),
) -> None:
    """Record the human's confirmation of the brief: satisfies `understood`."""
    resolved = _resolve_run(run_id)
    if not _requires(resolved, Gate.UNDERSTOOD):
        _not_required(resolved, Gate.UNDERSTOOD)
        raise typer.Exit(2)
    if not quote.strip():
        _echo("QUOTE_REQUIRED  record the human's own words, not a summary")
        raise typer.Exit(2)
    path = mission_brief.brief_path(_ledger().run_dir(resolved))
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    problems = mission_brief.problems(text, mission_brief.BRIEF)
    if problems:
        _echo("BRIEF_INCOMPLETE")
        for problem in problems:
            _echo(f"  - {problem}")
        _echo("  Run: awino understand   (shows the next question)")
        raise typer.Exit(1)
    try:
        _ledger().mission_record(resolved, Gate.UNDERSTOOD, text, by, f"quote: {quote}")
    except LedgerError as exc:
        _ledger_error(exc)
    _echo(f"UNDERSTOOD  confirmed by {by}")
    _echo(f"  why:     {mission_brief.field(text, 'Why it matters')}")
    _echo(f"  changes: {mission_brief.field(text, 'What solving it changes')}")
    _echo("  Next: plan, then awino gate plan approve.")


@understand_app.command("waive")
def understand_waive(
    by: str = typer.Option(..., "--by", help="Who decided to skip the brief."),
    reason: str = typer.Option(..., "--reason", help="Why no brief is needed."),
    run_id: str = typer.Option(None, "--run"),
) -> None:
    """Skip the brief for this run ("no mission"), with the reason, logged."""
    resolved = _resolve_run(run_id)
    if not reason.strip():
        _echo("REASON_REQUIRED  say why no brief is needed")
        raise typer.Exit(2)
    try:
        _ledger().mission_record(resolved, Gate.UNDERSTOOD, "", by, f"waived: {reason}")
        _ledger().append_artifact(resolved, "mission-waived", by, {"reason": reason})
    except LedgerError as exc:
        _ledger_error(exc)
    _echo(f"WAIVED  the brief for {resolved}: {reason}")


@explain_app.callback(invoke_without_command=True)
def explain_default(
    ctx: typer.Context,
    run_id: str = typer.Option(None, "--run", help="Run id, defaults to current"),
    audience: str = typer.Option(
        "", "--for", help="Reshape the recorded explanation for: manager, sponsor, peer, general."
    ),
) -> None:
    """Show the explanation scaffold, with the brief it must answer to."""
    if ctx.invoked_subcommand is not None:
        return
    if audience:
        _explain_for(run_id, audience)
        return
    resolved = _resolve_run(run_id)
    if not _requires(resolved, Gate.EXPLAINED):
        _not_required(resolved, Gate.EXPLAINED)
        return
    ledger = _ledger()
    run = ledger.load(resolved)
    brief_path = mission_brief.brief_path(ledger.run_dir(resolved))
    if brief_path.is_file():
        brief = brief_path.read_text(encoding="utf-8")
        problem = mission_brief.field(brief, "Problem")
        why = mission_brief.field(brief, "Why it matters") or mission_brief.field(brief, "Goal")
        if problem:
            _echo(f"PROBLEM  {problem}")
        if why:
            _echo(f"WHY      {why}")
    path = mission_brief.explanation_path(ledger.run_dir(resolved))
    _echo(f"EXPLANATION  {path}")
    text = _report(path, mission_brief.EXPLANATION, "What we did", run.objective)
    if _satisfied(resolved, Gate.EXPLAINED):
        _echo("RECORDED  the explanation is on the run.")
        return
    nxt = mission_brief.next_missing(text, mission_brief.EXPLANATION)
    if nxt is not None:
        _echo(f"NEXT ({nxt.heading}): {nxt.question}")
        _echo("  Plain words, for someone who was not here. Tie it back to the problem above.")
        return
    _echo("READY  record it: awino explain record --by <who>")


@explain_app.command("record")
def explain_record(
    by: str = typer.Option(..., "--by", help="Who wrote the explanation."),
    run_id: str = typer.Option(None, "--run"),
) -> None:
    """Check the explanation, print it for the human, and satisfy `explained`."""
    resolved = _resolve_run(run_id)
    if not _requires(resolved, Gate.EXPLAINED):
        _not_required(resolved, Gate.EXPLAINED)
        raise typer.Exit(2)
    path = mission_brief.explanation_path(_ledger().run_dir(resolved))
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    problems = mission_brief.problems(text, mission_brief.EXPLANATION)
    if problems:
        _echo("EXPLANATION_INCOMPLETE")
        for problem in problems:
            _echo(f"  - {problem}")
        _echo("  Run: awino explain")
        raise typer.Exit(1)
    short = mission_brief.field(text, "30-second version")
    try:
        _ledger().mission_record(resolved, Gate.EXPLAINED, text, by, short)
    except LedgerError as exc:
        _ledger_error(exc)
    _echo("EXPLAINED  show the human this, in your reply:")
    for section in mission_brief.EXPLANATION:
        _echo(f"  {section.heading}: {mission_brief.field(text, section.heading)}")
    _echo(
        "TEACH-BACK  then ask the human to give the 30-second version in their own words, "
        'and critique theirs (awino critique --text "<their words>" --for manager). '
        "For another audience: awino explain --for manager|sponsor|peer|general"
    )


# What each audience hears first, from the recorded explanation and brief.
_ORDER = {
    "manager": ("30-second version", "What we noticed", "What we did"),
    "sponsor": ("Why", "30-second version", "What we noticed"),
    "peer": ("What we did", "Why", "What we noticed"),
    "general": ("30-second version", "Why"),
}


def _explain_for(run_id: str | None, audience: str) -> None:
    from awino import critique as critique_lib

    if audience not in critique_lib.AUDIENCES:
        _echo(f"REFUSED  --for must be one of: {', '.join(critique_lib.AUDIENCES)}")
        raise typer.Exit(2)
    resolved = _resolve_run(run_id)
    path = mission_brief.explanation_path(_ledger().run_dir(resolved))
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if mission_brief.problems(text, mission_brief.EXPLANATION):
        _echo("NOT_YET  write and record the explanation first: awino explain")
        raise typer.Exit(1)
    reader = critique_lib.AUDIENCES[audience]
    _echo(f"FOR {reader.reader.upper()}")
    _echo(f"  lead with: {reader.lead_with}")
    _echo(f"  cut:       {reader.cut}")
    _echo(f"  length:    {reader.length}")
    _echo("SOURCE (in the order this reader needs it):")
    for heading in _ORDER[audience]:
        _echo(f"  {heading}: {mission_brief.field(text, heading)}")
    _echo(
        "WRITE  the version for this reader from the source above, in their words; then "
        "show the human what you cut and why, so they learn to do it themselves."
    )


app.add_typer(understand_app, name="understand")
app.add_typer(explain_app, name="explain")
