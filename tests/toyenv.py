"""A throwaway project venv the gate can actually run tools in.

The gate runs `pytest` and `ruff` inside the target project's own `.venv`:
`provision.project_env` strips every other venv from PATH. A bare `uv venv`
has neither tool, so on a clean CI runner both exit 127, while a dev machine
quietly finds global copies and passes. This gives the toy venv both tools
by delegating to the interpreter running the tests, which has them.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TOOLS = ("pytest", "ruff")


def setup_toy_venv(project: Path) -> Path:
    """Create `project/.venv`, make the test env importable, expose the tools.

    Returns the venv's scripts directory.
    """
    venv = project / ".venv"
    if not venv.exists():
        # Pin the venv to the interpreter running the tests so the .pth below
        # lands in a site-packages the toy venv's python actually reads.
        subprocess.run(
            ["uv", "venv", "--python", sys.executable, str(venv)],
            check=True,
            capture_output=True,
        )
    scripts = venv / ("Scripts" if os.name == "nt" else "bin")
    venv_python = scripts / ("python.exe" if os.name == "nt" else "python")
    purelib = subprocess.run(
        [str(venv_python), "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    site_packages = Path(purelib)
    site_packages.mkdir(parents=True, exist_ok=True)
    import pytest as _pytest_mod

    active_sp = Path(_pytest_mod.__file__).resolve().parents[1]
    (site_packages / "active_env.pth").write_text(f"{active_sp}\n", encoding="utf-8")
    for tool in TOOLS:
        _write_launcher(scripts, tool)
    return scripts


def _write_launcher(scripts: Path, tool: str) -> None:
    # `sys.executable -m <tool>`, not the toy python: ruff's module looks for
    # its binary in the running interpreter's scripts dir, and in the toy venv
    # that would be this launcher, calling itself forever.
    if os.name == "nt":
        launcher = scripts / f"{tool}.cmd"
        launcher.write_text(f'@"{sys.executable}" -m {tool} %*\r\n', encoding="utf-8")
        return
    launcher = scripts / tool
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m {tool} "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
