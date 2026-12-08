"""Plugin installs (plain copies, not clones) get a real update check."""

from __future__ import annotations

import json
from pathlib import Path

from awino import updater


def _install(
    tmp_path: Path, version: str, repo: str = "https://github.com/Lukematic/agent-smith"
) -> Path:
    root = tmp_path / "plugin"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "awino", "version": version, "repository": repo}), encoding="utf-8"
    )
    return root


def _serve(version: str, seen: list[str] | None = None):
    def fetch(url: str, timeout: float) -> str:
        if seen is not None:
            seen.append(url)
        return json.dumps({"version": version})

    return fetch


def test_newer_release_is_reported(tmp_path: Path) -> None:
    seen: list[str] = []
    behind, detail = updater.check_plugin_version(
        _install(tmp_path, "0.9.6"), fetch=_serve("0.9.7", seen)
    )
    assert (behind, detail) == (1, "plugin 0.9.6 -> 0.9.7")
    assert seen == [
        "https://raw.githubusercontent.com/Lukematic/agent-smith/main/.claude-plugin/plugin.json"
    ]
    assert updater._update_line(behind, detail) == (
        "UPDATE AVAILABLE  plugin 0.9.6 -> 0.9.7; run: awino update"
    )


def test_same_or_older_is_current(tmp_path: Path) -> None:
    root = _install(tmp_path, "0.9.10")
    assert updater.check_plugin_version(root, fetch=_serve("0.9.10"))[0] == 0
    assert updater.check_plugin_version(root, fetch=_serve("0.9.9"))[0] == 0


def test_offline_is_skipped_not_failed(tmp_path: Path) -> None:
    def offline(url: str, timeout: float) -> str:
        raise OSError("no network")

    behind, detail = updater.check_plugin_version(_install(tmp_path, "0.9.6"), fetch=offline)
    assert behind is None and "could not reach" in detail


def test_check_remote_uses_the_manifest_for_non_clones(tmp_path: Path, monkeypatch) -> None:
    root = _install(tmp_path, "0.9.6")
    monkeypatch.setattr(updater, "_http_get", _serve("1.0.0"))
    assert updater.check_remote(root) == (1, "plugin 0.9.6 -> 1.0.0")


def test_non_github_repository_is_explained(tmp_path: Path) -> None:
    root = _install(tmp_path, "0.9.6", repo="https://example.com/x")
    assert updater.check_plugin_version(root, fetch=_serve("9.9.9"))[0] is None
