"""0.9.10: hooks run fast, and the fast path cannot drift from the CLI.

Hooks fire on every prompt, reply and tool call. 0.9.9 paid ~1.1 s per hook:
`uv run` re-checked the environment and every hook imported the whole CLI.
These tests pin the fast path: the launcher execs the locked venv directly,
hooks run from source through `bin/awino_hook.py` (no CLI import, no sync), PreToolUse skips Python
where it has nothing to check, and both entry points print the same bytes.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="needs a POSIX sh for bin/awino")


def _env(project: Path, **extra: str) -> dict[str, str]:
    env = {**os.environ, "AWINO_PROJECT": str(project), "PYTHONPATH": str(ROOT / "src")}
    for key in ("PYTHONIOENCODING", "PYTHONUTF8"):
        env.pop(key, None)
    env.update(extra)
    return env


def _project(tmp_path: Path, name: str) -> Path:
    project = tmp_path / name
    (project / ".git").mkdir(parents=True)
    return project


# ── hookrun stays light ─────────────────────────────────────────────────────


def test_hookrun_imports_without_the_cli_or_the_network_stack() -> None:
    probe = (
        "import sys, awino.hookrun\n"
        "heavy = [m for m in ('awino.cli', 'typer', 'httpx', 'urllib.request')"
        " if m in sys.modules]\n"
        "print(heavy)\n"
        "sys.exit(1 if heavy else 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# ── both entry points, same bytes ──────────────────────────────────────────


def _transcript(tmp_path: Path) -> Path:
    path = tmp_path / "transcript.jsonl"
    rows = [
        {"type": "user", "origin": {"kind": "human"}, "message": {"content": "is it done?"}},
        {
            "type": "assistant",
            "message": {"content": [{"type": "text", "text": "Yes. Want the summary?"}]},
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("event", "payload"),
    [
        ("session-start", {"session_id": "s1"}),
        ("prompt", {"session_id": "s1", "prompt": "pytest fails with a KeyError in loader.py"}),
        ("prompt", {"session_id": "s1", "prompt": "Labels look right"}),
        ("stop", {"session_id": "s1", "transcript_path": "TRANSCRIPT"}),
        ("pre-tool", {"session_id": "s1", "tool_name": "Edit", "tool_input": {"file_path": "a"}}),
        ("pre-compact", {"session_id": "s1"}),
        ("no-such-event", {}),
    ],
)
def test_fast_path_and_cli_hook_print_the_same_bytes(
    tmp_path: Path, event: str, payload: dict
) -> None:
    if payload.get("transcript_path") == "TRANSCRIPT":
        payload = {**payload, "transcript_path": str(_transcript(tmp_path))}
    runs = {}
    for name, command in {
        "hookrun": [sys.executable, str(ROOT / "bin" / "awino_hook.py"), event],
        "cli": [sys.executable, "-m", "awino.cli", "hook", event],
    }.items():
        project = _project(tmp_path, name)
        result = subprocess.run(
            command,
            cwd=project,
            input=json.dumps(payload).encode(),
            capture_output=True,
            env=_env(project),
            check=False,
        )
        runs[name] = (result.returncode, result.stdout.replace(str(project).encode(), b"<P>"))
    assert runs["hookrun"] == runs["cli"]


def test_hook_output_survives_characters_the_console_code_page_lacks(tmp_path: Path) -> None:
    """Session-start echoes the human's recent turns; one arrow crashed it on cp1252."""
    project = _project(tmp_path, "p")
    said = "ship it → then check ✓ 🚀"
    for event, payload in (
        ("prompt", {"session_id": "s1", "prompt": said}),
        ("session-start", {"session_id": "s1"}),
    ):
        result = subprocess.run(
            [sys.executable, str(ROOT / "bin" / "awino_hook.py"), event],
            cwd=project,
            input=json.dumps(payload).encode(),
            capture_output=True,
            env=_env(project),
            check=False,
        )
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert "→" in result.stdout.decode("utf-8")


# ── buddy: docs coverage is about A.W.I.N.O.'s own docs ────────────────────


def _buddy_health(project: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "awino.cli", "buddy", "health"],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_env(project),
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_buddy_skips_docs_coverage_in_a_user_project(tmp_path: Path) -> None:
    project = _project(tmp_path, "user-project")
    (project / "docs").mkdir()
    (project / "docs" / "guide.md").write_text("# Our guide\n", encoding="utf-8")
    out = _buddy_health(project)
    assert "skipped: not the A.W.I.N.O. repo" in out
    assert "has no documentation" not in out


def test_buddy_still_checks_docs_coverage_in_the_awino_repo() -> None:
    out = _buddy_health(ROOT)
    assert "skipped: not the A.W.I.N.O. repo" not in out
    assert "DOCS_COVERAGE" in out


# ── launcher: sync once, exec the venv, skip idle PreToolUse ───────────────

FAKE_UV = """#!/bin/sh
echo "uv $*" >> "$UV_LOG"
if [ "$1" = sync ]; then
  mkdir -p "$FAKE_VENV/bin"
  printf '#!/bin/sh\\necho "PY $* VENV=$VIRTUAL_ENV"\\n' > "$FAKE_VENV/bin/python"
  printf '#!/bin/sh\\necho "CLI $*"\\n' > "$FAKE_VENV/bin/awino"
  chmod +x "$FAKE_VENV/bin/python" "$FAKE_VENV/bin/awino"
  exit 0
fi
echo "UVRUN $*"
"""


def _fake_plugin(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    plugin = tmp_path / "plugin"
    (plugin / "bin").mkdir(parents=True)
    shutil.copy2(ROOT / "bin" / "awino", plugin / "bin" / "awino")
    (plugin / "uv.lock").write_text("lock\n", encoding="utf-8")
    fake_bin = tmp_path / "fakebin"
    fake_bin.mkdir()
    uv = fake_bin / "uv"
    uv.write_bytes(FAKE_UV.encode())
    uv.chmod(0o755)
    project = _project(tmp_path, "project")
    log = tmp_path / "uv.log"
    tools = {str(Path(p).parent) for p in (shutil.which("mkdir"), shutil.which("chmod")) if p}
    env = {
        **os.environ,
        "HOME": str(tmp_path / "home"),
        "PATH": os.pathsep.join([str(fake_bin), *sorted(tools)]),
        "AWINO_PROJECT": str(project),
        "UV_LOG": str(log),
        "FAKE_VENV": str(plugin / ".venv"),
    }
    return plugin, log, env


def _launch(plugin: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [SH, str(plugin / "bin" / "awino"), *args],
        input="{}",
        capture_output=True,
        text=True,
        env=env,
        cwd=env["AWINO_PROJECT"],
        check=False,
        timeout=60,
    )


def _syncs(log: Path) -> int:
    if not log.is_file():
        return 0
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if " sync " in line)


@needs_sh
def test_launcher_syncs_once_then_execs_the_venv_directly(tmp_path: Path) -> None:
    plugin, log, env = _fake_plugin(tmp_path)
    first = _launch(plugin, env, "--version")
    second = _launch(plugin, env, "--version")
    assert first.stdout.strip() == "CLI --version", first.stdout + first.stderr
    assert second.stdout.strip() == "CLI --version", second.stdout + second.stderr
    assert _syncs(log) == 1
    assert "--inexact" in log.read_text(encoding="utf-8")  # never strips a dev venv
    assert "uv run" not in log.read_text(encoding="utf-8")


@needs_sh
def test_launcher_resyncs_when_the_lock_changes(tmp_path: Path) -> None:
    plugin, log, env = _fake_plugin(tmp_path)
    _launch(plugin, env, "--version")
    stamp = plugin / ".venv" / ".awino-synced"
    assert stamp.is_file()
    later = stamp.stat().st_mtime + 60
    os.utime(plugin / "uv.lock", (later, later))
    _launch(plugin, env, "--version")
    assert _syncs(log) == 2


def _fake_venv(plugin: Path) -> None:
    python = plugin / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_bytes(b'#!/bin/sh\necho "PY $*"\n')
    python.chmod(0o755)


def _ran_hook(result: subprocess.CompletedProcess[str], event: str) -> bool:
    """The venv Python got the plugin's own hook script. Git Bash spells the
    same path /c/..., so compare from the plugin folder down."""
    out = result.stdout.strip().replace("\\", "/")
    return out.startswith("PY ") and out.endswith(f"/plugin/bin/awino_hook.py {event}")


@needs_sh
def test_hooks_use_the_venv_python_and_never_sync(tmp_path: Path) -> None:
    plugin, log, env = _fake_plugin(tmp_path)
    _fake_venv(plugin)
    result = _launch(plugin, env, "hook", "prompt")
    assert _ran_hook(result, "prompt"), result.stdout + result.stderr
    assert not log.exists()  # uv was never called: nothing to download, nothing to wait on


@needs_sh
def test_idle_pre_tool_hook_does_not_start_python(tmp_path: Path) -> None:
    plugin, log, env = _fake_plugin(tmp_path)
    idle = _launch(plugin, env, "hook", "pre-tool")
    assert idle.returncode == 0
    assert idle.stdout == "" and idle.stderr == ""
    assert not log.exists()  # not even the sync check ran

    project = Path(env["AWINO_PROJECT"])
    (project / ".awino").mkdir()
    (project / ".awino" / "project.yaml").write_text("source: confirmed\n", encoding="utf-8")
    _fake_venv(plugin)
    active = _launch(plugin, env, "hook", "pre-tool")
    assert _ran_hook(active, "pre-tool"), active.stdout + active.stderr


@needs_sh
def test_idle_pre_tool_hook_still_runs_for_a_legacy_smith_project(tmp_path: Path) -> None:
    plugin, _log, env = _fake_plugin(tmp_path)
    project = Path(env["AWINO_PROJECT"])
    (project / ".smith").mkdir()
    (project / ".smith" / "project.yaml").write_text("source: confirmed\n", encoding="utf-8")
    _fake_venv(plugin)
    result = _launch(plugin, env, "hook", "pre-tool")
    assert _ran_hook(result, "pre-tool"), result.stdout + result.stderr
