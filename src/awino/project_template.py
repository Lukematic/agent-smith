"""Generic project scaffolding: pyproject.toml and a justfile, generated fresh
into a target project - never storing any real project's name, dependencies,
or description in A.W.I.N.O.'s own repository or any shared location.

Modelled on a real, working reference project's own pyproject.toml/justfile
(a uv-managed FastAPI service with a Windows+POSIX justfile), reduced to
generic, uv-based, project-name-agnostic scaffolding. Only ever writes into
the target project; nothing here is project-specific.
"""

from __future__ import annotations

from pathlib import Path

# Same real markers ProjectPaths.discover() already uses to recognize a
# single project boundary. Reused here for a related but distinct question:
# not "is this folder a project", but "does something inside it already
# have its own independent identity that this folder does not share."
_SUBPROJECT_MARKERS = (".git", "pyproject.toml", "package.json", "Cargo.toml", "go.mod")


def independent_subprojects(root: Path) -> list[Path]:
    """Immediate subdirectories that carry their own project marker.

    Live-caught bug: the real incident folder (a loose workspace of many
    unrelated topic folders, ai_explained/) has no .git of its own and 21
    subdirectories, but only ONE of them (.awino) has a real marker - a
    first version of this check required two marker-bearing siblings before
    refusing, so it silently passed here. A single genuinely independent
    subproject living inside a folder that itself declares no project
    identity is exactly the case that matters: that subproject did not ask
    to be absorbed into whatever the parent folder becomes.
    """
    if not root.is_dir():
        return []
    found: list[Path] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if any((child / marker).exists() for marker in _SUBPROJECT_MARKERS):
            found.append(child)
    # A dotted directory (.awino, .git-alike tooling installs) can itself be
    # a real, independent project even though the general loop above skips
    # dot-prefixed names as noise (.venv, .pytest_cache, .ruff_cache). Check
    # those specifically rather than blanket-including every dotfile.
    for child in sorted(root.iterdir()):
        if not child.is_dir() or not child.name.startswith("."):
            continue
        if child.name in {".venv", ".git", ".pytest_cache", ".ruff_cache", ".mypy_cache"}:
            continue
        if any((child / marker).exists() for marker in _SUBPROJECT_MARKERS):
            found.append(child)
    return found
