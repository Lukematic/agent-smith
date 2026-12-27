"""Every hook call goes through :func:`fire`: one valid reply, never silent.

A hook that crashes prints nothing the human sees and Claude Code carries on
without it, which is how A.W.I.N.O. "stopped firing" for months. So:

- the handler's output is buffered, and exactly one well-formed reply leaves;
- a crash becomes a visible ``AWINO DEGRADED`` note plus ``hook-errors.log``,
  and the human's session continues;
- every call appends one line to ``hooks.jsonl``, which ``awino doctor`` reads
  to prove hooks are firing.

Standard library only at import, so it can report anything else failing.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
import traceback
from pathlib import Path

HEARTBEAT = "hooks.jsonl"
ERROR_LOG = "hook-errors.log"
HEARTBEAT_MAX_BYTES = 512_000
# Claude Code replaces hook context over 10,000 characters with a file path.
CONTEXT_BUDGET = 9_000


def fire(event: str) -> int:
    """Run one hook event and write its single reply to stdout."""
    started = time.monotonic()
    buffer = io.StringIO()
    problem = ""
    code = 0
    try:
        from awino import hookrun

        with contextlib.redirect_stdout(buffer):
            code = hookrun.run(event)
        reply = buffer.getvalue()
    except Exception as exc:
        problem = f"{type(exc).__name__}: {' '.join(str(exc).split())[:200]}"
        log = _log_error(event, traceback.format_exc())
        reply = degraded(event, f"{problem} (details: {log})", partial=buffer.getvalue())
    sys.stdout.flush()
    with contextlib.suppress(OSError, ValueError):
        # A piped stdout on Windows defaults to cp1252; hooks speak UTF-8.
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.write(reply)
    sys.stdout.flush()
    with contextlib.suppress(Exception):  # the reply is out; bookkeeping must not undo it
        _heartbeat(event, reply, problem, started)
    return code


def degraded(event: str, problem: str, *, partial: str = "") -> str:
    """The reply for a hook that failed: visible, valid, and never blocking."""
    note = f"AWINO DEGRADED: the {event} hook failed, so its checks did not run. {problem}"
    if event == "session-start":
        return f"{partial}{note}\n"
    return json.dumps({"systemMessage": note}) + "\n"


def context_reply(text: str) -> str:
    """The UserPromptSubmit envelope for ``text``, inside the host's size limit."""
    if len(text) > CONTEXT_BUDGET:
        text = text[: CONTEXT_BUDGET - 40].rstrip() + "\n[awino] context truncated"
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": text,
            }
        },
        separators=(",", ":"),
    )


def _state_root() -> Path:
    try:
        from awino.paths import Workspace

        return Workspace.discover().state_root
    except Exception:
        return Path(os.environ.get("AWINO_PROJECT") or Path.cwd()) / ".awino"


def _log_error(event: str, trace: str) -> str:
    target = _state_root() / ERROR_LOG
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(f"--- {_now()} {event}\n{trace}")
    except OSError:
        return "could not be written"
    return str(target)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _heartbeat(event: str, reply: str, problem: str, started: float) -> None:
    from awino import __version__

    outcome = "ok"
    if problem:
        outcome = "degraded"
    elif '"permissionDecision":"deny"' in reply:
        outcome = "deny"
    elif event == "stop" and '"block"' in reply:
        outcome = "block"
    record = {
        "at": _now(),
        "event": event,
        "ms": int((time.monotonic() - started) * 1000),
        "outcome": outcome,
        "version": __version__,
    }
    if problem:
        record["problem"] = problem
    path = _state_root() / HEARTBEAT
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size > HEARTBEAT_MAX_BYTES:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        path.write_text("\n".join(lines[len(lines) // 2 :]) + "\n", encoding="utf-8")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def heartbeats(state_root: Path) -> list[dict]:
    """Recorded hook calls, oldest first; unreadable lines are skipped."""
    path = state_root / HEARTBEAT
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        with contextlib.suppress(ValueError):
            record = json.loads(line)
            if isinstance(record, dict):
                records.append(record)
    return records
