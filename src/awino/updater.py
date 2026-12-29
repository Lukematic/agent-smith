"""Backup-first, fast-forward-only source update foundation."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

from awino.ownership import MANIFEST_NAME
from awino.paths import project_state_dir, user_config_dir

AUTO_FILE = "update.yaml"
AUTO_EVERY_HOURS = 20
FETCH_TIMEOUT_SECONDS = 8


class PreflightError(RuntimeError):
    def __init__(self, message: str, backup: Path):
        super().__init__(message)
        self.backup = backup


def _git(
    source: Path, *args: str, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=source, capture_output=True, text=True, check=False, timeout=timeout
    )


def _copy(source: Path, destination: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True)
    elif source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def snapshot(source: Path, project: Path, harness_paths: list[Path]) -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination = source / "backups" / timestamp
    destination.mkdir(parents=True)
    state = project_state_dir(project)
    project_items = [
        state / "project.yaml",
        state / "memory",
        state / "run",
        state / "state" / "run",
        state / "specs",
        state / "plans",
        project / "specs",
        project / "thoughts" / "plans",
        project / ".seeds",
    ]
    for item in project_items:
        if item.exists():
            _copy(item, destination / "project" / item.relative_to(project))
    for item in harness_paths:
        if item.exists():
            _copy(item, destination / "harness" / item.name)
        manifest = item.parent / MANIFEST_NAME
        if manifest.is_file():
            _copy(manifest, destination / "harness" / MANIFEST_NAME)
    return destination


def local_changes(source: Path) -> list[str]:
    """`git status --porcelain` lines for the clone, minus our own backups."""
    status = _git(source, "status", "--porcelain")
    if status.returncode != 0:
        raise RuntimeError(f"git status failed: {status.stderr.strip()}")
    return [line for line in status.stdout.splitlines() if not line.endswith(" backups/")]


def _describe(changes: list[str], limit: int = 6) -> str:
    names = [line[3:] for line in changes[:limit]]
    more = f", and {len(changes) - limit} more" if len(changes) > limit else ""
    return ", ".join(names) + more


def update_preflight(
    source: Path,
    project: Path,
    harness_paths: list[Path],
    *,
    keep_local: bool = False,
    report: list[str] | None = None,
) -> Path:
    """Back up, then fast-forward the clone.

    A clone with local changes is refused by default, naming the files. With
    ``keep_local`` the changes are set aside with ``git stash`` (untracked
    files included), the clone is fast-forwarded, and the changes are put
    back. When putting them back conflicts with the new version, the clone
    stays on the new version and the changes stay in the stash, never lost.
    Messages for the human are appended to ``report``.
    """
    notes = report if report is not None else []
    backup = snapshot(source, project, harness_paths)
    try:
        dirty = local_changes(source)
    except RuntimeError as exc:
        raise PreflightError(str(exc), backup) from None
    stashed = False
    if dirty:
        if not keep_local:
            raise PreflightError(
                f"source clone is dirty: {len(dirty)} local change(s) ({_describe(dirty)}); refusing "
                "fetch/pull. They are safe. To set them aside, update, and put them back: "
                "awino update --keep-local",
                backup,
            )
        label = f"awino update {datetime.now(UTC).strftime('%Y-%m-%dT%H%M%SZ')}"
        stash = _git(source, "stash", "push", "--include-untracked", "-m", label)
        if stash.returncode != 0:
            raise PreflightError(
                f"could not set local changes aside: {stash.stderr.strip()}", backup
            )
        stashed = True
        notes.append(f"SET_ASIDE  {len(dirty)} local change(s) in git stash '{label}'")
    try:
        _fast_forward(source, backup)
    except PreflightError:
        if stashed:
            _git(source, "stash", "pop")
            notes.append("RESTORED  local changes put back; nothing was updated")
        raise
    if stashed:
        popped = _git(source, "stash", "pop")
        if popped.returncode == 0:
            notes.append("RESTORED  local changes put back on top of the new version")
        else:
            conflicted = _git(source, "diff", "--name-only", "--diff-filter=U").stdout.split()
            _git(source, "reset", "--quiet", "--hard", "HEAD")
            notes.append(
                "KEPT_ASIDE  some local changes conflict with the new version"
                + (f" ({', '.join(conflicted[:6])})" if conflicted else "")
                + ". The clone is on the new version; your changes are still in "
                "'git stash list' (newest first). Recover with: "
                f'git -C "{source}" stash show -p   then   git -C "{source}" stash pop'
            )
    return backup


def _fast_forward(source: Path, backup: Path) -> None:
    fetch = _git(source, "fetch", "--quiet", "origin")
    if fetch.returncode != 0:
        raise PreflightError(f"git fetch failed: {fetch.stderr.strip()}", backup)
    upstream = _git(source, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0:
        raise PreflightError("source branch has no upstream; refusing pull", backup)
    counts = _git(source, "rev-list", "--left-right", "--count", "HEAD...@{u}")
    if counts.returncode != 0:
        raise PreflightError("cannot compare source with upstream", backup)
    ahead, behind = (int(value) for value in counts.stdout.split())
    if ahead:
        raise PreflightError("source has diverged/local commits; refusing pull", backup)
    if behind:
        pull = _git(source, "pull", "--quiet", "--ff-only")
        if pull.returncode != 0:
            raise PreflightError(f"fast-forward pull failed: {pull.stderr.strip()}", backup)


def is_clone(source: Path) -> bool:
    inside = _git(source, "rev-parse", "--is-inside-work-tree")
    return inside.returncode == 0 and inside.stdout.strip() == "true"


def cached_freshness(source: Path) -> str:
    """Describe source freshness using only already-local Git metadata.

    Startup must never change the running code or incur a network dependency. This
    intentionally does not call ``git fetch``; ``awino update`` is the explicit
    operation that refreshes remote metadata and may fast-forward the clone.
    """
    inside = _git(source, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return "not a Git checkout; run the installed-package update procedure"
    upstream = _git(source, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0:
        return "no upstream configured; run awino update only after configuring one"
    counts = _git(source, "rev-list", "--left-right", "--count", "HEAD...@{u}")
    if counts.returncode != 0:
        return "cached upstream comparison unavailable; run awino update --check"
    ahead, behind = counts.stdout.split()
    return f"cached upstream {upstream.stdout.strip()}: ahead={ahead} behind={behind}"


def restore(backup: Path, project: Path, harness_paths: list[Path]) -> list[Path]:
    """Restore user-owned project and harness files from a preflight snapshot."""
    if not backup.is_dir():
        raise FileNotFoundError(f"backup does not exist: {backup}")
    restored: list[Path] = []
    project_backup = backup / "project"
    if project_backup.is_dir():
        for item in sorted(project_backup.rglob("*")):
            if item.is_file():
                destination = project / item.relative_to(project_backup)
                _copy(item, destination)
                restored.append(destination)
    harness_backup = backup / "harness"
    for destination in harness_paths:
        source = harness_backup / destination.name
        if source.exists():
            _copy(source, destination)
            restored.append(destination)
    return restored


# ── the update check: explicit, or opt-in once a day ────────────────────────


def check_remote(source: Path, timeout: float = FETCH_TIMEOUT_SECONDS) -> tuple[int | None, str]:
    """Fetch the upstream and count commits this clone is behind.

    Returns (behind, detail); behind is None when the check could not run
    (not a clone, no upstream, offline). Only remote-tracking refs change: the
    running code is never touched, which stays ``awino update``'s job.
    """
    inside = _git(source, "rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        # A Claude Code plugin install is a plain copy, not a clone. Until
        # 0.9.7 that meant the daily check silently never ran for the most
        # common install; compare released versions instead.
        if _plugin_manifest(source) is not None:
            return check_plugin_version(source, timeout=timeout)
        return None, "not a Git checkout"
    upstream = _git(source, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if upstream.returncode != 0:
        return None, "no upstream configured"
    try:
        fetched = _git(source, "fetch", "--quiet", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"no answer from the remote within {timeout:g}s"
    if fetched.returncode != 0:
        return None, "could not reach the remote"
    counts = _git(source, "rev-list", "--count", "HEAD..@{u}")
    if counts.returncode != 0:
        return None, "upstream comparison failed"
    behind = int(counts.stdout.strip() or 0)
    return behind, f"{upstream.stdout.strip()}: behind={behind}"


PLUGIN_MANIFEST = Path(".claude-plugin") / "plugin.json"
RELEASE_BRANCH = "main"


def _plugin_manifest(source: Path) -> dict | None:
    try:
        data = json.loads((source / PLUGIN_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def _http_get(url: str, timeout: float) -> str:
    import urllib.request  # lazy: ~50 ms, only needed when checking (0.9.10)

    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8")


def check_plugin_version(
    source: Path, timeout: float = FETCH_TIMEOUT_SECONDS, fetch=None
) -> tuple[int | None, str]:
    """Compare the installed plugin version with the release branch's manifest.

    Returns (1, detail) when a newer version is published, (0, detail) when
    current, (None, detail) when the check could not run. Announce-only: the
    plugin is still installed through ``claude plugin update``.
    """
    local = _plugin_manifest(source)
    if local is None:
        return None, "no plugin manifest"
    repo = str(local.get("repository") or "")
    match = re.match(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", repo)
    if not match:
        return None, "plugin manifest names no GitHub repository"
    owner, name = match.groups()
    url = f"https://raw.githubusercontent.com/{owner}/{name}/{RELEASE_BRANCH}/{PLUGIN_MANIFEST.as_posix()}"
    try:
        remote = json.loads((fetch or _http_get)(url, timeout))
    except Exception:
        return None, "could not reach the plugin release manifest"
    have, latest = str(local.get("version") or "0"), str(remote.get("version") or "0")
    if _version_key(latest) > _version_key(have):
        return 1, f"plugin {have} -> {latest}"
    return 0, f"plugin {have}: up to date"


def _auto_path() -> Path:
    return user_config_dir() / AUTO_FILE


def auto_settings() -> dict:
    path = _auto_path()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, yaml.YAMLError):
        data = {}
    return data if isinstance(data, dict) else {}


def _save_auto(data: dict) -> Path:
    path = _auto_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=True), encoding="utf-8")
    return path


def set_auto(on: bool, apply: bool = True) -> Path:
    """on + apply: check daily and install. on, not apply: check and announce."""
    data = auto_settings()
    data["auto_check"] = bool(on)
    data["auto_apply"] = bool(on and apply)
    return _save_auto(data)


def auto_check(source: Path, now: datetime | None = None) -> str | None:
    """The opt-in daily check that ``awino start`` runs.

    With ``awino update --auto on``, at most once every AUTO_EVERY_HOURS this
    fetches the upstream (time-boxed) and returns a line to show when new
    commits exist. Off by default: startup then stays network-free.
    """
    data = auto_settings()
    if not data.get("auto_check"):
        return None
    now = now or datetime.now(UTC)
    last = data.get("last_check")
    try:
        last_at = datetime.fromisoformat(str(last)) if last else None
    except ValueError:
        last_at = None
    if last_at is not None and (now - last_at).total_seconds() < AUTO_EVERY_HOURS * 3600:
        pending = int(data.get("behind") or 0)
        return _update_line(pending, str(data.get("detail") or "")) if pending else None
    behind, detail = check_remote(source)
    data["last_check"] = now.isoformat(timespec="seconds")
    if behind is not None:
        data["behind"] = behind
        data["detail"] = detail
    _save_auto(data)
    return _update_line(behind, detail) if behind else None


def _update_line(behind: int, detail: str = "") -> str:
    if detail.startswith("plugin "):
        return f"UPDATE AVAILABLE  {detail}; run: awino update"
    return f"UPDATE AVAILABLE  {behind} new commit(s) upstream; run: awino update"


_WINDOWS = os.name == "nt"


def relaunch(
    home: Path, project: Path, *args: str, timeout: float = 900
) -> subprocess.CompletedProcess[str] | None:
    """Run ``awino <args>`` from the code now on disk in ``home``.

    An update pulls new code while the old code is still running; the steps
    after the pull (skills, modes, the Kilo agent) must run in the new code.
    ``uv run --frozen`` also syncs the environment to the new lockfile. On
    Windows that sync must replace the awino.exe this process runs from, which
    Windows refuses, so there the new source runs in the current environment
    first. None when neither is possible (``home`` is not the engine).
    """
    if not (home / "pyproject.toml").is_file():
        return None
    env = {**os.environ, "AWINO_PROJECT": str(project), "PYTHONIOENCODING": "utf-8"}
    env.setdefault("UV_LINK_MODE", "copy")
    env.pop("VIRTUAL_ENV", None)
    env.pop("CONDA_PREFIX", None)
    paths = [str(home / "src"), os.environ.get("PYTHONPATH", "")]
    from_source = {**env, "PYTHONPATH": os.pathsep.join(p for p in paths if p)}
    start = "from awino.cli import app; app()"
    attempts = [([sys.executable, "-c", start, *args], from_source)]
    if shutil.which("uv") is not None:
        synced = ["uv", "run", "--frozen", "--no-dev", "--project", str(home), "awino", *args]
        attempts.insert(len(attempts) if _WINDOWS else 0, (synced, env))
    done = None
    for command, environment in attempts:
        try:
            done = subprocess.run(
                command,
                cwd=project,
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0:
            break
    return done


_KEEP = ("VERSION", "REFUSED", "SET_ASIDE", "RESTORED", "KEPT_ASIDE", "MODE", "FAILED", "KILO")


def auto_step(
    source: Path,
    project: Path,
    *,
    active_run: bool,
    now: datetime | None = None,
    runner=None,
) -> list[str]:
    """What a new session does about updates; returns the lines to show.

    With ``awino update --auto on`` (the default once ``awino update`` has
    run), a waiting update is installed right here: once a day at most, only
    from a git clone, never under an open run, local changes set aside and
    put back. With ``--auto notify`` it is only announced.
    """
    line = auto_check(source, now=now)
    if not line:
        return []
    if not auto_settings().get("auto_apply", True) or not is_clone(source):
        return [line]
    if active_run:
        return [line + " (a run is open in this project: finish it first)"]
    result = (runner or relaunch)(source, project, "update", "--keep-local")
    if result is None:
        return [line]
    kept = [ln for ln in result.stdout.splitlines() if ln.startswith(_KEEP)]
    if result.returncode == 0:
        version = next((ln.split()[1] for ln in kept if ln.startswith("VERSION")), "")
        return [
            f"AUTO_UPDATED  A.W.I.N.O. {version} installed; open a new chat to use it",
            *[ln for ln in kept if not ln.startswith("VERSION")],
        ]
    return ["AUTO_UPDATE_FAILED  nothing was lost; run: awino update", *kept]


def clear_pending() -> None:
    """After a successful update nothing is pending until the next check."""
    data = auto_settings()
    if data.get("behind"):
        data["behind"] = 0
        _save_auto(data)
