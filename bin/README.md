# `bin`

## Contents

Cross-platform `awino` launchers for native plugin sessions and standalone clones.

## Usage

Claude Code adds this directory to the Bash tool `PATH` while the plugin is enabled.

For a standalone Windows clone, `install.ps1` creates the small user command
wrapper `~/.local/bin/awino.ps1`, which forwards to this directory. After that:

```powershell
awino start
awino best
awino update
```

all use the clone's locked environment while treating the current directory as
the target project. The wrapper does not copy the installation or create a
target-project Python environment.

`awino hook <event>` is what `hooks/hooks.json` calls. It runs `awino_hook.py` from
source on the venv Python or any Python 3.11+, never syncs or downloads, and reports
`AWINO DEGRADED` instead of failing silently.

## Format

POSIX shell and Windows command scripts.

## Stability

Launchers capture the caller directory as `AWINO_PROJECT`, then unset `VIRTUAL_ENV`
and `CONDA_PREFIX` only in the launcher child process before using
`uv run --frozen --no-dev`. This keeps the backend in its version-specific locked
environment without deactivating the user's shell or confusing the target project
with a plugin cache directory. They report `DEGRADED` only when `uv` is unavailable
or locked environment preparation fails.
