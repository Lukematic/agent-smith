"""Regression for a real user request: a generic pyproject.toml/justfile
template A.W.I.N.O. instantiates fresh into a target project - never storing
any real project's name, dependencies, or description in A.W.I.N.O.'s own
repository or any shared location.
"""

from __future__ import annotations

from pathlib import Path

from awino.project_template import (
    independent_subprojects,
)


class TestMultiProjectContainerDetection:
    """Regression for a real, live-caught bug, twice: running project-scaffold
    against the actual ai_explained workspace (21 loose topic subfolders, no
    .git of its own, exactly one real subproject: .awino) silently wrote a
    real pyproject.toml at the wrong level. The first fix attempt required
    two marker-bearing siblings before refusing and STILL passed against the
    real folder, because it has only one - the real signal is not "how many
    siblings", it is "does this folder itself have no identity of its own
    while something inside it already does.\""""

    def test_hidden_directories_are_not_counted_as_subprojects(self, tmp_path: Path) -> None:
        (tmp_path / ".git").mkdir()
        (tmp_path / ".venv" / "pyproject.toml").parent.mkdir(parents=True)
        assert independent_subprojects(tmp_path) == []
