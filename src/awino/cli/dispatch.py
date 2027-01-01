"""owns: floor open, floor close, gate loop

Bounded delegation surfaces: portable floors and the retry loop. Neither closes a
run; ``gate close`` remains the completion authority.
"""

from __future__ import annotations

import typer

from awino import (
    dispatch,
    loop,
    provision,
)
from awino.cli import (
    _echo,
    _ledger,
    _resolve_run,
    _skill_catalog,
    _workspace,
    floor_app,
    gate_app,
)
from awino.enforce import (
    MAX_ATTEMPTS,
    Gate,
)


def _resolve_contract_option(value: str | None, project_root) -> object | None:
    """Parse ``--contract plan/contract[@revision]`` and return the stored
    contract, or None when the option was not given.

    Refuses (exit 2) on a malformed reference, an unknown contract, or a
    pinned revision that is not the stored one. The dispatch gate
    re-validates approval and staleness against disk before any floor, so
    this is the CLI boundary, not the authority.
    """
    if not value:
        return None
    from awino.paths import project_state_dir
    from awino.task_contract import ContractError, ContractRef, load_contract

    try:
        ref = ContractRef.parse(value)
        stored = load_contract(project_state_dir(project_root), ref.plan_id, ref.contract_id)
    except ContractError as exc:
        _echo(f"REFUSED  {exc}")
        raise typer.Exit(2) from exc
    if ref.pinned and stored.contract_revision != ref.revision:
        _echo(
            f"REFUSED  contract {ref.contract_id!r} is at r{stored.contract_revision}, "
            f"not the pinned r{ref.revision}; re-review the current revision first"
        )
        raise typer.Exit(2)
    _echo(
        f"CONTRACT  {stored.plan_id}/{stored.contract_id} "
        f"r{stored.contract_revision} ({stored.state})"
    )
    return stored


@gate_app.command("loop")
def gate_loop(
    gate: Gate = typer.Argument(..., help="Which gate this evidence satisfies"),
    cmd: str = typer.Option(..., "--cmd", help="Command to execute, automatically retried"),
    max_iterations: int = typer.Option(3, "--max-iterations", help="Never exceeds THREE_STRIKES"),
    run_id: str = typer.Option(None, "--run", help="Run id, defaults to current"),
) -> None:
    """Automatically re-invoke --cmd until it passes or the budget is spent.

    For a genuinely non-deterministic command (a flaky test, a resource
    that needs a moment to become ready) where retrying the SAME command
    can plausibly succeed. This is not the tool for "the fix needs to
    change between attempts" - that decision belongs to whoever is fixing
    the problem, recorded via ordinary 'gate record' calls between edits.
    Never exceeds the ledger's own THREE_STRIKES cap regardless of
    --max-iterations.
    """
    resolved = _resolve_run(run_id)
    ledger = _ledger()
    capped = min(max_iterations, MAX_ATTEMPTS)
    result = loop.run_loop(
        ledger, resolved, gate, lambda _n: cmd, max_iterations=capped, cwd=_workspace().project.root
    )
    for item in result.iterations:
        mark = "PASS" if item.passed else "FAIL"
        _echo(f"  [{item.number}] {mark}  exit={item.exit_code}")
    _echo(f"{result.outcome.value.upper()}  {result.reason}")
    if result.outcome is not loop.LoopOutcome.SHIPPED:
        raise typer.Exit(1)


@floor_app.command("open")
def floor_open(
    request: str = typer.Argument(..., help="Plain-language description of what needs to happen"),
    verify: str = typer.Option(
        None,
        "--verify",
        help="Real verification command; discovered from justfile/Makefile/pytest when omitted",
    ),
    scope: list[str] = typer.Option(..., "--scope", help="Writable file; repeatable"),
    max_floors: int = typer.Option(MAX_ATTEMPTS, "--max-floors"),
    run_id: str = typer.Option(None, "--run", help="Run id, defaults to current"),
    contract: str = typer.Option(
        None,
        "--contract",
        help="Task contract as plan/contract or plan/contract@revision; "
        "validated against the stored approved revision before the floor opens",
    ),
) -> None:
    """Route the request and write a floor prompt for whatever agent is present
    to execute - this session, Claude Code, Cline, or a human. No external agent
    CLI or login is needed; the harness that is already running does the work,
    then calls 'awino floor close', which re-runs verification itself.
    """
    workspace = _workspace()
    if not verify:
        discovered = provision.discover_verification(workspace.project.root)
        if discovered is None:
            _echo('REFUSED  no verification command found; pass --verify "<real check>"')
            raise typer.Exit(2)
        verify, source = discovered
        _echo(f"VERIFY  {verify} (from {source})")
    ledger = _ledger()
    resolved = _resolve_run(run_id)
    catalog = _skill_catalog()
    task_contract = _resolve_contract_option(contract, workspace.project.root)
    try:
        state = dispatch.open_floor(
            ledger,
            resolved,
            request,
            catalog,
            workspace.home.root,
            verify,
            file_scope=scope,
            max_floors=max_floors,
            project=workspace.project.root,
            contract=task_contract,
        )
    except ValueError as exc:
        _echo(f"REFUSED  {exc}")
        raise typer.Exit(2) from exc
    _echo(f"FLOOR_OPEN  floor={state.floor}/{state.max_floors}  skill={state.skill}")
    _echo(f"INVOCATION  {state.invocation_id}")
    _echo(f"PROMPT  {state.prompt_path}")
    _echo("Execute the prompt in this or any agent environment, then run: awino floor close")


@floor_app.command("close")
def floor_close(
    run_id: str = typer.Option(None, "--run", help="Run id, defaults to current"),
) -> None:
    """Independently verify the pending floor's work and route the trip.

    The closer runs the verification command itself; a worker's completion claim
    is never sufficient, regardless of which environment did the work.
    """
    workspace = _workspace()
    ledger = _ledger()
    resolved = _resolve_run(run_id)
    try:
        result = dispatch.close_floor(ledger, resolved, workspace.project.root)
    except ValueError as exc:
        _echo(f"REFUSED  {exc}")
        raise typer.Exit(2) from exc
    _echo(f"{result.outcome.value.upper()}  {result.detail}")
    if result.next_state is not None:
        _echo(
            f"FLOOR_OPEN  floor={result.next_state.floor}/{result.next_state.max_floors}"
            f"  skill={result.next_state.skill}"
        )
        _echo(f"PROMPT  {result.next_state.prompt_path}")
    _echo("NOTE  floor completion does not close the run; gate close remains authoritative")
    if result.outcome is not dispatch.DispatchOutcome.COMPLETE:
        raise typer.Exit(1)
