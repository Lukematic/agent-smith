"""Global pytest configuration and environment fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _configure_git_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure git operations always succeed in isolated test subprocesses on
    clean CI runners without relying on machine-global git config."""
    monkeypatch.setenv("GIT_AUTHOR_NAME", "A.W.I.N.O. Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "A.W.I.N.O. Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.com")


@pytest.fixture(autouse=True)
def _isolate_from_the_operators_project(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never inherit the project of whoever launched pytest.

    ``bin/awino`` exports AWINO_PROJECT, and ``awino gate record tested --cmd
    pytest`` runs the suite as its child. Subprocess tests then opened real
    runs in the operator's ledger and replaced its current run (found while
    building 0.9.7). Each test names its own project through cwd instead."""
    for name in ("AWINO_PROJECT", "SMITH_PROJECT", "AWINO_HOME", "SMITH_HOME"):
        monkeypatch.delenv(name, raising=False)
