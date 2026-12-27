from __future__ import annotations

import subprocess
from pathlib import Path

from awino.enforce import Ledger, TaskClass
from awino.onboarding import ProjectIntent, WorkflowPolicy
from awino.project_guard import pre_tool_decision, project_context
from awino.session_state import bind_run, start


def intent() -> ProjectIntent:
    return ProjectIntent(
        mission="Ship traceable fixes.",
        goals=["close the linked issue"],
        tenets=["No issue, no branch"],
        expectations=["update release notes"],
        source="confirmed",
        workflow=WorkflowPolicy(
            one_task_per_session=True,
            planning_interview="adaptive-grill",
            issue_required=True,
            issue_pattern=r"TREAD-\d+",
            base_branch="develop",
            branch_pattern=r"(?:bugfix|feature)/TREAD-\d+-[a-z0-9-]+",
            changelog_file="CHANGELOG.md",
        ),
    )


def git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-b", "develop"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.invalid"], cwd=tmp_path, check=True
    )
    (tmp_path / "CHANGELOG.md").write_text("# Changes\n", encoding="utf-8")
    subprocess.run(["git", "add", "CHANGELOG.md"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=tmp_path, check=True, capture_output=True
    )
    return tmp_path


def payload(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def edit_payload(tool: str, path: Path) -> dict:
    return {"tool_name": tool, "tool_input": {"file_path": str(path)}}


def test_context_injects_confirmed_project_memory() -> None:
    text = project_context(intent())
    assert "No issue, no branch" in text
    assert "one task only" in text
    assert "adaptive-grill" in text


def test_branch_guard_blocks_wrong_name(tmp_path: Path) -> None:
    project = git_repo(tmp_path)
    command = payload("git switch -c quick-fix")
    result = pre_tool_decision(intent(), command, project, project / ".awino")
    assert result is not None
    assert "does not match" in result["hookSpecificOutput"]["permissionDecisionReason"]


def test_branch_guard_allows_matching_name_from_base(tmp_path: Path) -> None:
    project = git_repo(tmp_path)
    result = pre_tool_decision(
        intent(),
        payload("git switch -c bugfix/TREAD-1512-county-fix develop"),
        project,
        project / ".awino",
    )
    assert result is None


def test_commit_guard_requires_changelog(tmp_path: Path) -> None:
    project = git_repo(tmp_path)
    subprocess.run(
        ["git", "switch", "-c", "bugfix/TREAD-1512-county-fix"],
        cwd=project,
        check=True,
        capture_output=True,
    )
    (project / "code.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "code.py"], cwd=project, check=True)
    command = payload('git commit -m "fix"')
    result = pre_tool_decision(intent(), command, project, project / ".awino")
    assert result is not None
    assert "CHANGELOG.md" in result["hookSpecificOutput"]["permissionDecisionReason"]


def test_one_task_per_session_rejects_second_run(tmp_path: Path) -> None:
    start(tmp_path, "session-1")
    bind_run(tmp_path, "run-1", enforce_one_task=True)
    try:
        bind_run(tmp_path, "run-2", enforce_one_task=True)
    except RuntimeError as exc:
        assert "start a new Claude Code session" in str(exc)
    else:
        raise AssertionError("second task was accepted in one session")


def test_bugfix_guard_denies_ordinary_production_edits_until_authorized(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / ".awino")
    run = ledger.open(TaskClass.BUGFIX, "fix", file_scope=["src/app.py"])
    production = tmp_path / "src" / "app.py"

    for tool in ("Edit", "Write", "MultiEdit"):
        result = pre_tool_decision(
            intent(), edit_payload(tool, production), tmp_path, tmp_path / ".awino"
        )
        assert result is not None
        assert (
            "awino debug authorize-fix" in result["hookSpecificOutput"]["permissionDecisionReason"]
        )

    ledger.append_artifact(run.run_id, "debug.authorization", "reviewer", {"authorized": True})
    assert (
        pre_tool_decision(intent(), edit_payload("Edit", production), tmp_path, tmp_path / ".awino")
        is None
    )


def test_bugfix_guard_allows_test_evidence_edits_before_authorization(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / ".awino")
    ledger.open(TaskClass.BUGFIX, "fix", file_scope=["src/app.py"])

    assert (
        pre_tool_decision(
            intent(),
            edit_payload("Write", tmp_path / "tests" / "test_app.py"),
            tmp_path,
            tmp_path / ".awino",
        )
        is None
    )
