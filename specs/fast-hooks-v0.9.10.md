# 0.9.10 - fast hooks, honest buddy

## Problem (measured, 2026-12-16, installed 0.9.9, best of 3)

- Every hook costs ~1.1-1.2 s (prompt 1.16, stop 1.24, pre-tool 1.14,
  session-start 1.13) and `awino --version`, which does nothing, costs 1.02 s.
  PreToolUse fires on every Bash/Edit/Write call, so a 10-tool turn carries
  ~13-14 s of hook overhead. Breakdown: `uv run` environment check ~0.22 s,
  Python start ~0.13 s, importing the whole CLI ~0.5 s (every command module,
  httpx, typer, importlib.metadata). Importing only the modules the hooks use
  takes ~0.38 s.
- `awino buddy` checks the current project's `docs/` for documentation of
  A.W.I.N.O.'s own commands: 140 false DOCS_COVERAGE warnings in a user
  project. In the A.W.I.N.O. repo it correctly reports full coverage.

## Changes

1. **Docs coverage and docs drift run only in the A.W.I.N.O. repo.** Elsewhere
   buddy prints one line saying they were skipped. Dead-code (ruff) stays.
2. **Launcher runs the locked venv directly.** When the plugin's `.venv`
   exists and a sync stamp is newer than `uv.lock`, `bin/awino` execs it with
   the environment `uv run` gives (venv first on PATH, VIRTUAL_ENV, UV).
   Otherwise it runs `uv sync --frozen --no-dev --inexact` (inexact, like
   `uv run`, so a dev venv keeps its test tools), writes the stamp, and execs.
   `uv` missing stays DEGRADED. Windows `.cmd`/`.ps1` launchers are unchanged
   (hooks use the sh launcher).
3. **Hooks run outside the CLI package.** The hook body moves from
   `cli/maintain.py` to `awino/hookrun.py`, which imports only what hooks use.
   `awino hook <event>` (full CLI) and the launcher's fast path
   (`python -m awino.hookrun <event>`) call the same function, so they cannot
   drift; a test runs both on the same inputs and compares output.
4. **Lazy heavy imports** used only off the hot path (urllib in the updater,
   httpx in knowledge fetching).
5. **Idle PreToolUse exits in the shell.** It acts only when the project has
   `.awino/project.yaml` (or a legacy `.smith/` one); with neither, the
   launcher exits 0 before starting Python. Unchanged behaviour, tested.
6. **Hook output is UTF-8** with unencodable characters replaced: a piped
   stdout on Windows is cp1252, and session-start echoes the human's turns
   (an arrow crashed both 0.9.9 and the new path; found while testing).

Added after approval (implementation detail, re-approval requested): the
inexact sync in change 2, VIRTUAL_ENV export, fork-free plugin-root
resolution that accepts backslash paths, and changes 5-6 spelled out.

## Acceptance

- Re-run the same timing script: report before/after per hook. Target under
  0.5 s per hook; report the real number either way.
- `awino buddy` in harness-awino: 0 DOCS_COVERAGE warnings.
- Full suite, lint, tests_not_weakened, scope via the gate ledger; routing
  eval unchanged (no routing change in this release).
- Release only after the above; the human approved building 0.9.10.

## Found, not fixed here

PreToolUse runs `project_guard.pre_tool_decision` (which carries the debug
production-edit lock) only when the project intent is confirmed, so the lock
is not enforced in unconfirmed projects. Separate change.
