"""One-task-per-session state for onboarded projects.

Each session gets its own state file, keyed by session_id
(state_root/session/<id>.json) - mirroring session_log.py's convention.
A small pointer file (state_root/session/.active) records which session_id
is "current" for callers that ask without naming one, such as the
UserPromptSubmit hook. Before this fix, every session shared one
state_root/session.json: a second session with a different id silently
overwrote the first's run_id binding with no record of what was replaced,
and enforce_one_task (the entire reason this file exists) could not
distinguish two genuinely concurrent sessions from one continuing session.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass
class SessionState:
    session_id: str
    started_at: str
    run_id: str | None = None
    # What the bound run serves, so Part B of the same Seed or plan is
    # recognised as the same task rather than a materially new one.
    issue_id: str | None = None
    plan_path: str | None = None


def _session_dir(state_root: Path) -> Path:
    return state_root / "session"


def _active_pointer(state_root: Path) -> Path:
    return _session_dir(state_root) / ".active"


def path_for(state_root: Path, session_id: str) -> Path:
    return _session_dir(state_root) / f"{session_id}.json"


def start(state_root: Path, session_id: str) -> SessionState:
    current = load(state_root, session_id)
    if current is not None:
        _set_active(state_root, session_id)
        return current
    state = SessionState(session_id=session_id, started_at=datetime.now(UTC).isoformat())
    _write(state_root, state)
    _set_active(state_root, session_id)
    return state


def _set_active(state_root: Path, session_id: str) -> None:
    pointer = _active_pointer(state_root)
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(session_id, encoding="utf-8")


def _active_session_id(state_root: Path) -> str | None:
    pointer = _active_pointer(state_root)
    if not pointer.is_file():
        return None
    value = pointer.read_text(encoding="utf-8").strip()
    return value or None


def load(state_root: Path, session_id: str | None = None) -> SessionState | None:
    """Load one session's state. With no session_id, load whichever session
    most recently called start() in this project - the same convenience the
    single-file design used to provide, now backed by a real per-session
    file instead of one file every session overwrote."""
    resolved = session_id or _active_session_id(state_root)
    if resolved is None:
        return None
    path = path_for(state_root, resolved)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {k: v for k, v in data.items() if k in SessionState.__dataclass_fields__}
    return SessionState(**known)


def _write(state_root: Path, state: SessionState) -> None:
    path = path_for(state_root, state.session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")


def refusal(
    state_root: Path,
    run_id: str | None,
    *,
    enforce_one_task: bool,
    issue_id: str | None = None,
    plan_path: str | None = None,
    continue_reason: str | None = None,
    session_id: str | None = None,
) -> str | None:
    """Why opening ``run_id`` in this session is refused, or None.

    The rule is one *materially new* task per session, not one gated run:
    a run that serves the same issue or the same plan as the session's bound
    run continues that task, and so does a run opened with an explicit,
    recorded continuation reason. Call this BEFORE creating the run, so a
    refusal has no side effects."""
    if not enforce_one_task:
        return None
    state = load(state_root, session_id)
    if state is None or not state.run_id or state.run_id == run_id:
        return None
    if issue_id and state.issue_id == issue_id:
        return None
    if plan_path and state.plan_path == plan_path:
        return None
    if continue_reason and continue_reason.strip():
        return None
    return (
        f"session {state.session_id} already served run {state.run_id}"
        f"{f' (issue {state.issue_id})' if state.issue_id else ''}, and this looks like a "
        "materially new task; start a new Claude Code session for it, or, if it continues "
        "the same work, reopen with the same --issue or --plan, or with "
        '--continue-session "<why this is the same task>"'
    )


def bind_run(
    state_root: Path,
    run_id: str,
    *,
    enforce_one_task: bool,
    issue_id: str | None = None,
    plan_path: str | None = None,
    continue_reason: str | None = None,
    session_id: str | None = None,
) -> None:
    why = refusal(
        state_root,
        run_id,
        enforce_one_task=enforce_one_task,
        issue_id=issue_id,
        plan_path=plan_path,
        continue_reason=continue_reason,
        session_id=session_id,
    )
    if why:
        raise RuntimeError(why)
    state = load(state_root, session_id)
    if state is None:
        return
    state.run_id = run_id
    state.issue_id = issue_id or (state.issue_id if continue_reason else None)
    state.plan_path = plan_path or (state.plan_path if continue_reason else None)
    _write(state_root, state)
