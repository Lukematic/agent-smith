@echo off
setlocal
if not defined AWINO_PROJECT set "AWINO_PROJECT=%CD%"
set "PLUGIN_ROOT=%~dp0.."

rem Hooks run from source on any Python 3.11+; they never sync or download.
if /i not "%~1"=="hook" goto cli
if defined CLAUDE_PROJECT_DIR set "AWINO_PROJECT=%CLAUDE_PROJECT_DIR%"
set "HOOK=%~dp0awino_hook.py"
set "RECENT=import sys; sys.exit(sys.version_info < (3, 11))"
"%PLUGIN_ROOT%\.venv\Scripts\python.exe" -c "%RECENT%" >nul 2>nul && goto venvhook
py -3 -c "%RECENT%" >nul 2>nul && goto pyhook
python -c "%RECENT%" >nul 2>nul && goto pythonhook
echo AWINO DEGRADED: no Python 3.11 or newer was found, so A.W.I.N.O. hooks cannot run.
exit /b 0
:venvhook
"%PLUGIN_ROOT%\.venv\Scripts\python.exe" "%HOOK%" %2
exit /b %errorlevel%
:pyhook
py -3 "%HOOK%" %2
exit /b %errorlevel%
:pythonhook
python "%HOOK%" %2
exit /b %errorlevel%

:cli
where uv >nul 2>nul
if errorlevel 1 (
  >&2 echo DEGRADED: A.W.I.N.O. agent and skills are active, but the deterministic ledger CLI needs uv and Python.
  >&2 echo Install uv, then run this command again. The locked CLI environment will be prepared automatically.
  exit /b 1
)

if not defined UV_LINK_MODE set "UV_LINK_MODE=copy"
set "VIRTUAL_ENV="
set "CONDA_PREFIX="
uv run --frozen --no-dev --directory "%PLUGIN_ROOT%" awino %*
