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


def is_multi_project_container(root: Path) -> bool:
    """Does ``root`` look like a folder holding one or more independent
    projects that did not ask to be treated as part of ``root`` itself?

    ``root`` having no project marker of its own (no .git, no
    pyproject.toml) while containing at least one subdirectory that does is
    enough: that subdirectory has its own declared identity, and scaffolding
    at the parent level would silently absorb it into an unrelated project
    it never opted into. When ``root`` itself already has a real marker, one
    nested subproject (a vendored dependency, a git submodule) is normal and
    must not trip this - only a genuine sibling collision does, which is a
    rarer, harder call left to a human rather than guessed at here.
    """
    subprojects = independent_subprojects(root)
    if not subprojects:
        return False
    root_has_its_own_marker = any((root / marker).exists() for marker in _SUBPROJECT_MARKERS)
    if not root_has_its_own_marker:
        return True
    return len(subprojects) >= 2
