"""Verify the release artifact: an accurate manifest and a complete bundle.

The check says exactly what is broken, or lists the verified capabilities.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from awino import manifest as _manifest


@dataclass(frozen=True)
class ArtifactReport:
    ok: bool
    problems: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    version: str = ""


def verify_artifact(root: Path, commands: Sequence[str]) -> ArtifactReport:
    """Verify a source tree artifact: accurate manifest, complete bundle.

    ``commands`` is the registered command surface, supplied by the caller
    (the CLI layer introspects it; library code must not import awino.cli).
    Returns a report; never raises for a broken artifact — the brokenness is
    the report, with specific reasons.
    """
    problems = _manifest.verify_manifest(root, commands)
    recorded = _manifest.load_manifest(root)
    capabilities = recorded.provides if recorded is not None else ()
    version = recorded.version if recorded is not None else ""
    return ArtifactReport(
        ok=not problems,
        problems=tuple(problems),
        capabilities=capabilities,
        version=version,
    )
