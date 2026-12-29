"""Tool-call guard decisions. Stdlib only: this runs inside every PreToolUse hook.

``intent`` is anything with the attributes of ``onboarding.ProjectIntent``
(mission, goals, tenets, expectations, workflow.*), or None when the project has
no human-confirmed rules.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

from awino.enforce import Ledger, TaskClass

EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
_SEPARATOR_CHARS = frozenset(";&|()\n")
_HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
_BRANCH_NON_CREATING = frozenset(
    {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-l", "--list"}
    | {"-a", "--all", "-r", "--remotes", "-v", "-vv", "--show-current", "--edit-description"}
    | {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}
    | {"-u", "--set-upstream-to", "--unset-upstream"}
)
_BRANCH_VALUE_OPTIONS = frozenset({"--sort", "--format", "--color", "-t", "--track"})
_PREFIX_COMMANDS = frozenset({"sudo", "time", "command", "nice", "nohup", "exec", "builtin"})
_REDIRECTS = frozenset({">", ">>", ">|", "&>", "&>>"})
_SHELLS = frozenset({"sh", "bash", "zsh", "dash"})
_GIT_GLOBAL_WITH_VALUE = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
)
_SOURCE_SUFFIXES = frozenset(
    {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".c", ".h"}
    | {".cc", ".cpp", ".hpp", ".cs", ".rb", ".php", ".swift", ".scala", ".sh", ".sql", ".ipynb"}
)
_NON_PRODUCTION_ROOTS = frozenset({"test", "tests", "spec", "specs", ".awino", "thoughts"})


def project_context(intent: Any, *, tenets: bool = True) -> str:
    lines = ["A.W.I.N.O. project memory (human-confirmed):", f"Mission: {intent.mission}"]
    if intent.goals:
        lines.append("Goals: " + "; ".join(intent.goals))
    if tenets and intent.tenets:  # the hooks print them as standing rules instead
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


def pre_tool_decision(intent: Any | None, payload: dict, project: Path, state: Path) -> dict | None:
    """A PreToolUse deny envelope, or None to let the call through.

    ``state`` is the project's ledger root (``Workspace.state_root``). The
    bugfix edit lock applies to every project. Branch and commit rules come
    from the human-confirmed workflow, so they need ``intent``.
    """
    tool = payload.get("tool_name")
    tool_input = payload.get("tool_input") or {}
    if tool in EDIT_TOOLS:
        return _debug_edit_decision(_edit_targets(tool_input), project, state)
    if tool != "Bash":
        return None
    segments = command_segments(str(tool_input.get("command") or ""))
    if segments is None:  # unparseable: never deny what we cannot read
        return None
    written = [target for segment in segments for target in write_targets(segment)]
    locked = _debug_edit_decision(written, project, state)
    if locked is not None:
        return locked
    if intent is None:
        return None
    for segment in segments:
        decision = _git_decision(segment, intent.workflow, project)
        if decision is not None:
            return decision
    return None


# ── bash parsing ─────────────────────────────────────────────────────────────


def command_segments(command: str) -> list[list[str]] | None:
    """Split a shell command into simple commands, unwrapping ``sh -c``.

    Heredoc bodies are data, not commands, so they are dropped first; quoted
    newlines (``git commit -m "$(cat <<'EOF' ...)"``) stay inside their word.
    Returns None when the command cannot be tokenised.
    """
    text = _drop_comments(_drop_heredoc_bodies(command))
    lexer = shlex.shlex(text, posix=True, punctuation_chars="();<>|&\n")
    lexer.commenters = ""  # shlex would swallow the newline, joining two commands
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    segments: list[list[str]] = []
    current: list[str] = []
    for token in tokens:
        if set(token) <= _SEPARATOR_CHARS:
            if current:
                segments.append(current)
            current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    unwrapped: list[list[str]] = []
    for segment in segments:
        words = _strip_env(segment)
        if len(words) >= 3 and Path(words[0]).name in _SHELLS and words[1] == "-c":
            inner = command_segments(words[2])
            if inner is None:
                return None
            unwrapped.extend(inner)
        else:
            unwrapped.append(segment)
    return unwrapped


def _drop_comments(command: str) -> str:
    """Remove ``# ...`` up to, not including, the newline that ends the command."""
    kept: list[str] = []
    quote = ""
    index = 0
    while index < len(command):
        char = command[index]
        if quote:
            if char == "\\" and quote == '"':
                kept.append(char)
                index += 1
                char = command[index : index + 1]
            elif char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and (not kept or kept[-1] in " \t\n;&|("):
            end = command.find("\n", index)
            if end < 0:
                break
            index = end
            char = "\n"
        kept.append(char)
        index += 1
    return "".join(kept)


def _drop_heredoc_bodies(command: str) -> str:
    kept: list[str] = []
    pending: list[tuple[str, bool]] = []
    for line in command.split("\n"):
        if pending:
            delimiter, strip_tabs = pending[0]
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                pending.pop(0)
            continue
        kept.append(line)
        pending.extend((m.group(3), m.group(1) == "-") for m in _HEREDOC.finditer(line))
    return "\n".join(kept)


def write_targets(segment: list[str]) -> list[str]:
    """Paths a simple command writes to: redirections, tee, sed -i."""
    targets: list[str] = []
    words: list[str] = []
    skip = False
    for index, token in enumerate(segment):
        if skip:
            skip = False
            continue
        if token in _REDIRECTS:
            if index + 1 < len(segment):
                targets.append(segment[index + 1])
            skip = True
            continue
        if token in {">&", "<", "<<", "<<<", "<&"}:
            skip = True
            continue
        words.append(token)
    # A file-descriptor prefix such as the "2" in "2>" is lexed as its own word.
    words = [w for i, w in enumerate(words) if not (w.isdigit() and i == len(words) - 1)]
    words = _strip_env(words)
    if not words:
        return targets
    name = Path(words[0]).name
    if name == "tee":
        targets.extend(w for w in words[1:] if not w.startswith("-"))
    elif name == "sed" and any(w == "--in-place" or w.startswith("-i") for w in words[1:]):
        positional: list[str] = []
        has_script_flag = False
        args = iter(words[1:])
        for word in args:
            if word in {"-e", "--expression", "-f", "--file"}:
                has_script_flag = True
                next(args, None)
            elif not word.startswith("-"):
                positional.append(word)
        targets.extend(positional if has_script_flag else positional[1:])
    return targets


def _strip_env(words: list[str]) -> list[str]:
    """Drop leading ``VAR=x`` assignments and wrappers such as env, sudo, time."""
    index = 0
    while index < len(words):
        word = words[index]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", word) or word in _PREFIX_COMMANDS:
            index += 1
        elif word == "env":
            index += 1
            while index < len(words) and ("=" in words[index] or words[index].startswith("-")):
                index += 1
        else:
            break
    return words[index:]


# ── git rules ────────────────────────────────────────────────────────────────


def git_command(segment: list[str]) -> tuple[str, list[str]] | None:
    """(subcommand, args) for a git invocation, global options stripped."""
    words = _strip_env(segment)
    if not words or Path(words[0]).name != "git":
        return None
    index = 1
    while index < len(words) and words[index].startswith("-"):
        option = words[index]
        index += 2 if option in _GIT_GLOBAL_WITH_VALUE else 1
    if index >= len(words):
        return None
    return words[index], words[index + 1 :]


def created_branch(subcommand: str, args: list[str]) -> tuple[str, str | None] | None:
    """(new branch, start point) when the git command creates a branch."""
    flags = {
        "switch": ("-c", "-C", "--create", "--force-create", "--orphan"),
        "checkout": ("-b", "-B", "--orphan"),
    }.get(subcommand)
    if subcommand == "worktree":
        if args[:1] != ["add"]:
            return None
        flags, args = ("-b", "-B"), args[1:]
    if flags is not None:
        for index, arg in enumerate(args):
            if arg in flags:
                if index + 1 >= len(args):
                    return None
                rest = [a for a in args[index + 2 :] if not a.startswith("-")]
                start = rest[0] if rest and subcommand != "worktree" else None
                return args[index + 1], start
            for flag in flags:
                if flag.startswith("--") and arg.startswith(flag + "="):
                    return arg.split("=", 1)[1], None
                if not flag.startswith("--") and arg.startswith(flag) and len(arg) > len(flag):
                    return arg[len(flag) :], None
        return None
    if subcommand != "branch":
        return None
    positional: list[str] = []
    args_iter = iter(args)
    for arg in args_iter:
        if arg in _BRANCH_NON_CREATING or arg.startswith("--set-upstream-to="):
            return None
        if arg in _BRANCH_VALUE_OPTIONS:
            next(args_iter, None)
        elif not arg.startswith("-"):
            positional.append(arg)
    if positional:
        return positional[0], positional[1] if len(positional) > 1 else None
    return None


def _git_decision(segment: list[str], workflow: Any, project: Path) -> dict | None:
    parsed = git_command(segment)
    if parsed is None:
        return None
    subcommand, args = parsed
    created = created_branch(subcommand, args)
    if created and workflow.branch_pattern:
        branch, start = created
        if re.fullmatch(workflow.branch_pattern, branch) is None:
            return _deny(
                f"Branch {branch!r} does not match project pattern {workflow.branch_pattern!r}."
            )
        base = workflow.base_branch
        if base:
            origin = start or _git(project, "branch", "--show-current")
            if origin not in {base, f"origin/{base}"}:
                return _deny(
                    f"Create the branch from {workflow.base_branch!r}; "
                    "current or explicit start point differs."
                )
    if subcommand in {"commit", "push"}:
        if workflow.branch_pattern:
            branch = _git(project, "branch", "--show-current")
            if not branch or re.fullmatch(workflow.branch_pattern, branch) is None:
                return _deny(
                    f"Current branch {branch or '(detached)'} does not match "
                    f"{workflow.branch_pattern!r}."
                )
        if workflow.changelog_file and subcommand == "commit":
            staged = set(_git(project, "diff", "--cached", "--name-only").splitlines())
            if workflow.changelog_file not in staged:
                return _deny(
                    f"Stage {workflow.changelog_file!r} before committing this project task."
                )
    return None


# ── bugfix edit lock ─────────────────────────────────────────────────────────


def _edit_targets(tool_input: dict) -> list[str]:
    paths = [tool_input.get("file_path"), tool_input.get("notebook_path")]
    paths.extend(
        edit.get("file_path") for edit in tool_input.get("edits", []) if isinstance(edit, dict)
    )
    return [str(path) for path in paths if path]


def _debug_edit_decision(paths: list[str], project: Path, state_root: Path) -> dict | None:
    candidates = [rel for rel in (_project_relative(project, p) for p in paths) if rel]
    if not candidates:
        return None
    ledger = Ledger(state_root)
    current = ledger.inspect_current()
    if current.status != "active" or current.run is None:
        return None
    if current.run.task_class != str(TaskClass.BUGFIX):
        return None
    if ledger.latest_artifact(current.run.run_id, "debug.authorization") is not None:
        return None
    if not _production(project, candidates):
        return None
    return _deny(
        "Bugfix production edits are locked. Record reproduction evidence and a hypothesis, "
        "then run 'awino debug authorize-fix --by <reviewer>'."
    )


def _project_relative(project: Path, value: str) -> Path | None:
    """The path relative to the project, or None outside it or under tests/docs/state."""
    path = Path(value)
    try:
        relative = (
            (path if path.is_absolute() else project / path)
            .resolve()
            .relative_to(project.resolve())
        )
    except (OSError, ValueError):
        return None
    if not relative.parts or relative.parts[0].lower() in _NON_PRODUCTION_ROOTS:
        return None
    return relative


def _production(project: Path, candidates: list[Path]) -> bool:
    """Source code or a tracked file; a new repro.log or scratch output is not."""
    if any(path.suffix.lower() in _SOURCE_SUFFIXES for path in candidates):
        return True
    tracked = _git(project, "ls-files", "--", *(path.as_posix() for path in candidates))
    return bool(tracked)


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
