"""owns: release verify

`awino release`: verify the artifact."""

from __future__ import annotations

from pathlib import Path

import typer

from awino import release as _release
from awino.cli import registered_command_names

release_app = typer.Typer(
    no_args_is_help=True,
    help="Verify the artifact before a release.",
)


def _default_root() -> Path:
    """The checkout this code runs from.

    Prefers the current directory when it looks like the A.W.I.N.O. checkout
    (so `awino release verify` checks the tree you're standing in), else the
    checkout containing this file.
    """
    cwd = Path.cwd()
    if (cwd / "pyproject.toml").is_file() and (cwd / "src" / "awino").is_dir():
        return cwd
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    return cwd


def _resolve_root(root: str | None) -> Path:
    return Path(root).resolve() if root else _default_root()


@release_app.command("verify")
def verify_command(
    root: str | None = typer.Option(
        None, "--root", help="Artifact root to verify (default: this A.W.I.N.O. checkout)."
    ),
) -> None:
    """Verify the artifact: manifest accuracy, bundle completeness.

    On a good artifact lists the verified capabilities; on a broken one says
    exactly what is broken and exits 1.
    """
    report = _release.verify_artifact(_resolve_root(root), registered_command_names())
    if report.ok:
        typer.echo(f"VERIFIED  artifact {report.version}: {len(report.capabilities)} capabilities")
        for cap in report.capabilities:
            typer.echo(f"  - {cap}")
    else:
        typer.echo(f"REFUSED  artifact is broken ({len(report.problems)} problem(s)):")
        for problem in report.problems:
            typer.echo(f"  - {problem}")
        raise typer.Exit(1) from None
