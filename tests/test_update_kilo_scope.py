"""`awino update` must not add Kilo files to a project that does not use Kilo.

0.9.11 found this live: running `awino update` from inside a repo wrote
.kilo/kilo.json and .kilo/agent/awino.md there, so the repo's own health
check failed on a stray directory. Update refreshes an existing Kilo setup;
install and project bootstrap are the only paths that create one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from awino import cli
from awino.cli import maintain


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    monkeypatch.setenv("AWINO_PROJECT", str(root))
    monkeypatch.chdir(root)
    return root


def test_update_never_adds_kilo_to_a_project_without_it(project: Path) -> None:
    maintain._sync_after_update(cli._workspace())
    assert not (project / ".kilo").exists()


def test_update_still_refreshes_an_existing_kilo_setup(project: Path) -> None:
    (project / ".kilo").mkdir()
    maintain._sync_after_update(cli._workspace())
    assert (project / ".kilo" / "kilo.json").is_file()
    assert (project / ".kilo" / "agent" / "awino.md").is_file()
