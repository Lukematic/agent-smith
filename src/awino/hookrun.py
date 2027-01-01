"""Hook adapters, importable without the CLI package (0.9.10).

Hooks fire on every prompt, reply and tool call. Importing ``awino.cli``
loads every command module (~0.5 s), so the launcher runs them through
``bin/awino_hook.py`` instead. That script and ``awino hook <event>`` both go
through ``awino.hookguard.fire``, so the two entry points cannot drift.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from awino import (
    onboarding,
    project_guard,
    session_log,
    session_state,
    stance,
)
from awino.hookguard import context_reply
from awino.paths import AwinoPaths, Workspace
from awino.skill_catalog import SkillCatalog


def _echo(message: str) -> None:
    sys.stdout.write(message + "\n")


def _catalog(workspace: Workspace) -> SkillCatalog:
    """The same catalog ``awino.cli._skill_catalog`` builds."""
    return SkillCatalog(
        workspace.project.root / ".kilo" / "skills",
        Path.home() / ".config" / "kilo" / "skills",
        workspace.home.skills,
    )


def run(event: str) -> int:
    """Run one hook event inside the recursion guard; return the exit code.

    A hook that triggers its own event, directly or through a child process
    the host fires another hook for, is refused instead of recursing.
    """
    from awino.hook_recursion import HookRecursionRefused, describe_refusal, guarded

    try:
        with guarded(event):
            return _run(event)
    except HookRecursionRefused as exc:
        _echo(f"[awino] refusing recursive hook: {describe_refusal(exc)}")
        return 3


def _payload() -> dict:
    """The host's JSON, always UTF-8: a Windows pipe defaults to cp1252, where
    one curly quote used to raise and the whole prompt silently vanished.
    Unreadable JSON raises, so the hook reports itself degraded."""
    if sys.stdin.isatty():
        return {}
    raw = getattr(sys.stdin, "buffer", None)
    text = raw.read().decode("utf-8-sig", "replace") if raw is not None else sys.stdin.read()
    data = json.loads(text) if text.strip() else {}
    return data if isinstance(data, dict) else {}


def _run(event: str) -> int:
    """The hook body, run once per trigger inside the recursion guard."""
    payload = _payload()
    workspace = Workspace.discover()
    project = workspace.project.root
    intent = onboarding.load(project)
    session_id = str(payload.get("session_id") or "unknown")
    if event == "session-start":
        if intent and intent.source == "confirmed":
            session_state.start(workspace.state_root, session_id)
            _echo(project_guard.project_context(intent, tenets=False))
        else:
            lines = [
                "PROJECT_SETUP_REQUIRED",
                "This project has no human-confirmed .awino/project.yaml.",
                "Small direct requests (a fix, a question, a brainstorm) go ahead now; do not",
                "make the human answer setup questions first. On the first planning turn the",
                "prompt hook prints QUESTION DUE (mission): ask exactly that one question and",
                "persist the answer with the exact 'awino onboard --set key=value' command.",
                "Until then work out what the project is for by reading it, and never answer a",
                "request with a setup question.",
                "Do not invent or silently confirm project goals.",
            ]
            # SessionStart stdout is added to the model's context as plain text.
            # A JSON envelope here named the wrong event (UserPromptSubmit) and was
            # mixed with plain lines, so the model saw raw JSON.
            _echo("\n".join(lines))
        from awino import header as header_mod

        _echo(
            "Begin your first reply with this exact line: "
            + header_mod.render(workspace.state_root, workspace.project.root)
        )
        _echo("\n".join(_rules(project)))
        _freshness()
        _self_checks(workspace)
        block = _resume_block(workspace, session_id)
        if block:
            _echo("RESUME\n" + block)
        return 0
    if event == "pre-compact":
        # Retired in 0.10: its output never reaches the model. SessionStart
        # fires again after a compaction and re-injects the RESUME block.
        return 0
    if event == "prompt":
        # Claude Code expects exactly ONE JSON object on stdout; several
        # concatenated objects are invalid and the injection may be dropped.
        parts: list[str] = []
        prompt_text = str(payload.get("prompt") or "").strip()
        from awino import header as header_mod

        # A background task finishing is submitted as a prompt, but nobody
        # typed it: route nothing, log no user turn, ask nothing (0.9.9).
        if header_mod.is_host_event(prompt_text):
            prompt_text = ""

        facts = header_mod.facts(
            workspace.state_root,
            workspace.project.root,
            prompt=prompt_text,
            catalog=_catalog(workspace) if prompt_text else None,
        )
        parts.extend(header_mod.guidance(facts))
        parts.extend(_rules(project, prompt_text))
        from awino import coding, look, stop_guard

        if prompt_text and (line := coding.guidance(prompt_text)):
            parts.append(line)
        to_open: list[str] = []
        opened = look.looked_earlier(workspace.state_root, session_id)
        if prompt_text and not opened and look.is_design_question(prompt_text):
            to_open = look.worth_opening(project, prompt_text)
            if to_open:
                parts.append(look.instruction(to_open))
        routed = [facts.skill] if facts.skill else list(facts.alternatives)
        if session_id == "unknown":
            known = session_state.load(workspace.state_root)
            session_id = known.session_id if known else "unknown"
        # Mission, plan and tasks in front of every reply, and the one
        # question this turn should end with.
        from awino import focus as focus_mod

        quiz = None
        try:
            current = focus_mod.gather(workspace.state_root, workspace.project.root)
            parts.extend(focus_mod.block(current))
            if prompt_text:
                fstate = focus_mod.load_state(workspace.state_root, session_id)
                quiz = focus_mod.due(prompt_text, facts.mode, current, fstate)
                hint = _hint(workspace.state_root, session_id, prompt_text, facts.skill, quiz)
                if hint is not None:
                    parts.append(f"TAKE THE LEAD: {hint.instruction}")
                    quiz = None  # one agenda per turn
                focus_mod.save_state(workspace.state_root, focus_mod.note_prompt(fstate, quiz))
                if quiz is not None:
                    parts.append(f"QUESTION DUE ({quiz.trigger}): {quiz.instruction}")
                if focus_mod.is_correction(prompt_text):
                    session_log.append(workspace.state_root, session_id, "correction", prompt_text)
        except Exception:
            quiz = None
        stop_guard.record(
            workspace.state_root,
            session_id,
            routed,
            facts.mode,
            quiz=quiz.as_dict() if quiz else None,
            look=to_open,
        )
        if intent and intent.source == "confirmed":
            parts.append(project_guard.project_context(intent, tenets=False))
        if prompt_text:
            # Routing + stance, injected as context so the persona sees what
            # dispatch would do and which posture the words call for. Advisory
            # only: the hook never spawns - budget confirmation is mandatory
            # and a hook has nobody to confirm it.
            # The header guidance above is the one routing signal; the
            # lexical dispatch lines that used to follow it contradicted it.
            detected = stance.detect(prompt_text)
            current = stance.load_default(workspace.project.root)
            lines = []
            if detected is not None and detected.name != current:
                lines.append(f"[awino] STANCE -> {detected.name} ({detected.trigger_description})")
            from awino import deepplan

            lines.extend(
                f"[awino] {line}"
                for line in deepplan.where(workspace.state_root, workspace.project.root)
            )
            parts.extend(lines)
            if session_id == "unknown":
                session = session_state.load(workspace.state_root)
                session_id = session.session_id if session else "unknown"
            # UserPromptSubmit only sees what the human typed, never what the
            # agent asked - so this cannot detect "the agent repeated its own
            # question." What it can detect, directly and mechanically, is
            # the costlier symptom the user actually reported: having to
            # restate something because the agent did not retain it.
            repeat = session_log.find_duplicate_question(
                workspace.state_root, session_id, prompt_text
            )
            session_log.append(workspace.state_root, session_id, "user_turn", prompt_text)
            if repeat is not None:
                parts.append(
                    f"[awino] this looks similar to what you said at turn "
                    f"{repeat.turn}: {repeat.text[:120]!r}. If the agent is asking "
                    "you to repeat an instruction it should already have, that is "
                    "the exact failure this note exists to surface."
                )
        _echo(context_reply("\n".join(parts)))
        return 0
    if event == "stop":
        # A routed skill must be loaded before the turn ends. Blocks at most
        # once per turn (stop_hook_active) and fails open on any surprise.
        from awino import coding, look, stop_guard
        from awino import focus as focus_mod

        routed = stop_guard.load(workspace.state_root)
        blocks: list[dict] | None = None
        try:
            transcript = payload.get("transcript_path")
            blocks = stop_guard.turn_blocks(Path(transcript)) if transcript else None
        except Exception:
            blocks = None
        if blocks is None:
            return 0
        if look.looked(blocks):
            look.note_looked(workspace.state_root, session_id)
        # Sensor: a question the agent put to the human is recorded and
        # restarts the quiz cadence, whether or not anything is blocked.
        asked = stop_guard.question_asked(blocks)
        if asked:
            session_log.append(workspace.state_root, session_id, "agent_question", asked)
            fstate = focus_mod.load_state(workspace.state_root, session_id)
            focus_mod.save_state(workspace.state_root, focus_mod.note_question(fstate))
        # Advisory since 0.9.9: a skipped routed skill is logged for
        # `awino reflect`, not blocked.
        if not payload.get("stop_hook_active"):
            missed = stop_guard.skill_missed(routed, blocks)
            if missed:
                session_log.append(workspace.state_root, session_id, "skill_skipped", missed)
        # The prompt hook decided the due question at the start of the turn.
        # A brief the human confirmed during the turn no longer needs asking.
        quiz = (routed or {}).get("quiz")
        if (
            isinstance(quiz, dict)
            and quiz.get("trigger") == "understand"
            and not focus_mod.brief_pending(workspace.state_root)
        ):
            routed = {**routed, "quiz": None}
        try:
            tidy = coding.messy(payload, blocks, workspace.state_root, project)
        except Exception:
            tidy = None  # a check that broke never costs the turn
        # Proof first: a due question must not use up the one block per turn.
        verdict = (
            stop_guard.unfinished(payload, workspace.state_root, blocks)
            or stop_guard.unchecked(payload, blocks, project, tidy=tidy)
            or look.unread(payload, routed, blocks)
            or stop_guard.decide(payload, routed, blocks)
        )
        if verdict:
            _echo(json.dumps(verdict))
        return 0
    if event == "pre-tool":
        # The bugfix edit lock applies everywhere; branch and commit rules only
        # come from a project file the human confirmed.
        from awino import rules as standing

        confirmed = intent if intent and intent.source == "confirmed" else None
        decision = standing.edit_decision(payload, project) or project_guard.pre_tool_decision(
            confirmed, payload, project, workspace.state_root
        )
        if decision:
            _echo(json.dumps(decision, separators=(",", ":")))
        return 0
    _echo(f"unknown hook event {event!r}")
    return 2


def _rules(project: Path, prompt: str = "") -> list[str]:
    """Standing rules for the model, saving any this message states. A rule
    that could not be read or saved is said out loud, never dropped quietly."""
    from awino import rules

    try:
        new = rules.capture(project, prompt) if prompt else []
        return rules.block(rules.load(project), new)
    except Exception as exc:
        return [f"STANDING RULES UNAVAILABLE: {exc}. Tell the human once."]


def _hint(state_root, session_id: str, prompt: str, skill: str | None, quiz):
    """The nudge for this turn, if any. A broken hint never costs the reply."""
    from awino import nudge

    try:
        return nudge.pick(
            prompt,
            skill=skill,
            quiz=quiz.trigger if quiz else None,
            state_root=state_root,
            session_id=session_id,
        )
    except Exception as exc:
        return nudge.Nudge("error", f"skip the hint; hints failed ({exc}). Tell the human once.")


def _self_checks(workspace) -> None:
    """Session-start nudges that must not depend on the model running a command.

    Update: announce-only, honours ``awino update --auto`` (off by default) and
    its once-a-day limit, time-boxed. Reflection: local files only. Neither may
    break session start, so every failure is swallowed.
    """
    import contextlib

    from awino import focus as focus_mod
    from awino import reflect, updater

    # FOCUS at session start too: the mission is the first thing the agent sees.
    with contextlib.suppress(Exception):
        current = focus_mod.gather(workspace.state_root, workspace.project.root)
        _echo("\n".join(focus_mod.block(current)))
    try:
        line = updater.auto_check(workspace.home.root)
        if line:
            _echo(line)
    except Exception:
        pass
    try:
        nudge = reflect.due(workspace.state_root)
        if nudge:
            _echo(nudge)
    except Exception:
        pass


def _freshness() -> None:
    from awino.knowledge import KnowledgeStore

    paths = AwinoPaths.discover()
    store = KnowledgeStore(paths)
    age = store.manifest.newest_age_days
    lessons = 0
    if paths.lessons.is_file():
        lessons = len(
            re.findall(
                r"^- \[\d{4}-\d{2}-\d{2}\]", paths.lessons.read_text(encoding="utf-8"), re.MULTILINE
            )
        )
    if age is None:
        _echo(f"[awino] cache cold, fetch on demand | lessons: {lessons}")
        return
    verdict = "STALE, run 'just update'" if age >= store.stale_days else "fresh"
    _echo(
        f"[awino] knowledge {age}d old ({verdict}) | cached: {len(store.manifest.entries)} | lessons: {lessons}"
    )


def _resume_block(workspace, session_id: str) -> str:
    """Everything a fresh context must not lose: unresolved agent questions,
    user corrections, the last few user turns, and the carried intent.

    Data on disk that nobody re-reads is not memory. This is echoed into
    context automatically at session-start (which is also what fires after a
    compaction) so recovery does not depend on the model remembering to look.
    """
    from awino import playbook

    lines: list[str] = []
    state = workspace.state_root
    try:
        for ask in session_log.unresolved_questions(state, session_id)[-5:]:
            lines.append(f"UNRESOLVED  turn {ask.turn}: {ask.text[:160]}")
        for ask in session_log.corrections(state, session_id)[-5:]:
            lines.append(f"CORRECTION  turn {ask.turn}: {ask.text[:160]}")
        path = session_log.log_path(state, session_id)
        if path.is_file():
            turns = [a for a in session_log._read_all(path) if a.kind == "user_turn"][-3:]
            for ask in turns:
                lines.append(f"USER  turn {ask.turn}: {ask.text[:160]}")
    except Exception as exc:  # resume must never crash startup
        lines.append(f"NOTE  could not read session log: {exc}")
    from awino import machine as _machine

    trip = _machine.load(state)
    if trip.node is not _machine.Node.IDLE:
        lines.append(
            f"TRIP  node={trip.node.value} loop={trip.loop} floor={trip.floor} - continue with: awino best"
        )
    carried = playbook.load_intent(state)
    if carried:
        lines.append(f"CARRYING  floor={carried['floor']}  request={carried['request'][:120]}")
    from awino import deepplan

    lines.extend(deepplan.where(state, workspace.project.root))
    return "\n".join(lines)
