"""Claude Code hook decisions derived from confirmed project workflow policy."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from awino.enforce import Ledger, TaskClass
from awino.onboarding import ProjectIntent
from awino.paths import project_state_dir

_BRANCH_CREATE = re.compile(r"\bgit\s+(?:switch\s+-c|checkout\s+-b)\s+([^\s;&|]+)", re.I)
_COMMIT_OR_PUSH = re.compile(r"\bgit\s+(?:commit|push)\b", re.I)


def project_context(intent: ProjectIntent) -> str:
    lines = ["A.W.I.N.O. project memory (human-confirmed):", f"Mission: {intent.mission}"]
    if intent.goals:
        lines.append("Goals: " + "; ".join(intent.goals))
    if intent.tenets:
        lines.append("Binding tenets: " + "; ".join(intent.tenets))
    if intent.expectations:
        lines.append("Expectations: " + "; ".join(intent.expectations))
    workflow = intent.workflow
    if workflow.one_task_per_session:
        lines.append(
            "Session boundary: one task only; more runs for the same issue or plan continue it, "
            "a materially new task needs a new session."
        )
    lines.append(f"Planning interview: {workflow.planning_interview}")
    if workflow.issue_required:
        lines.append("Guardrail: a valid issue ID is required before opening implementation work.")
    if workflow.branch_pattern:
        lines.append(f"Guardrail: branch names must match {workflow.branch_pattern}")
    if workflow.changelog_file:
        lines.append(f"Guardrail: commits must include {workflow.changelog_file}")
    return "\n".join(lines)


def pre_tool_decision(intent: ProjectIntent | None, payload: dict, project: Path) -> dict | None:
    edit_decision = _debug_edit_decision(payload, project)
    if edit_decision is not None:
        return edit_decision
    if payload.get("tool_name") != "Bash":
        return None
    if intent is None:
        return None
    command = str((payload.get("tool_input") or {}).get("command") or "")
    workflow = intent.workflow
    created = _BRANCH_CREATE.search(command)
    if created and workflow.branch_pattern:
        branch = created.group(1).strip("'\"")
        if re.fullmatch(workflow.branch_pattern, branch) is None:
            return _deny(
                f"Branch {branch!r} does not match project pattern {workflow.branch_pattern!r}."
            )
        if workflow.base_branch and not _starts_from_base(command, project, workflow.base_branch):
            return _deny(
                f"Create the branch from {workflow.base_branch!r}; current or explicit start point differs."
            )
    if _COMMIT_OR_PUSH.search(command):
        if workflow.branch_pattern:
            branch = _git(project, "branch", "--show-current")
            if not branch or re.fullmatch(workflow.branch_pattern, branch) is None:
                return _deny(
                    f"Current branch {branch or '(detached)'} does not match {workflow.branch_pattern!r}."
                )
        if workflow.changelog_file and re.search(r"\bgit\s+commit\b", command, re.I):
            staged = set(_git(project, "diff", "--cached", "--name-only").splitlines())
            if workflow.changelog_file not in staged:
                return _deny(
                    f"Stage {workflow.changelog_file!r} before committing this project task."
                )
    return None


def _debug_edit_decision(payload: dict, project: Path) -> dict | None:
    if payload.get("tool_name") not in {"Edit", "Write", "MultiEdit"}:
        return None
    awino_dir = project_state_dir(project)
    state_root = awino_dir / "state" if (awino_dir / "plugin.json").is_file() else awino_dir
    ledger = Ledger(state_root)
    current = ledger.inspect_current()
    if current.status != "active" or current.run is None:
        return None
    if current.run.task_class != str(TaskClass.BUGFIX):
        return None
    if ledger.latest_artifact(current.run.run_id, "debug.authorization") is not None:
        return None
    tool_input = payload.get("tool_input") or {}
    paths = [tool_input.get("file_path")]
    paths.extend(
        edit.get("file_path") for edit in tool_input.get("edits", []) if isinstance(edit, dict)
    )
    if not any(_is_production_path(project, path) for path in paths if path):
        return None
    return _deny(
        "Bugfix production edits are locked. Record reproduction evidence and a hypothesis, "
        "then run 'awino debug authorize-fix --by <reviewer>'."
    )


def _is_production_path(project: Path, value: object) -> bool:
    path = Path(str(value))
    try:
        relative = (
            (path if path.is_absolute() else project / path)
            .resolve()
            .relative_to(project.resolve())
        )
    except (OSError, ValueError):
        return False
    return bool(relative.parts) and relative.parts[0].lower() not in {
        "test",
        "tests",
        "spec",
        "specs",
        ".awino",
        "thoughts",
    }


def _starts_from_base(command: str, project: Path, base: str) -> bool:
    tokens = command.replace("'", "").replace('"', "").split()
    if base in tokens:
        return True
    return _git(project, "branch", "--show-current") == base


def _git(project: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=project, capture_output=True, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _deny(reason: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def prompt_context(text: str) -> dict:
    return {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": text,
        }
    }


def emit(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":"))
