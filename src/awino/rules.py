"""Standing rules: what the human said once and should never have to repeat.

A correction used to live and die in the chat it was made in, and ``awino
remember`` saved rules that no model saw until project setup was confirmed.
Now a rule stated in plain words is saved by the prompt hook, shown to the
model on every message of every new chat, and enforced where a machine can
check it ("never touch settings.cfg").

There is one store per scope: ``tenets`` in the project's ``project.yaml``, and
``~/.awino/rules.txt`` (one rule a line) for rules that hold in every project.
Words are matched narrowly on purpose, because a wrongly saved rule is worse
than a missed one. The model is asked to save the ones the words miss.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from awino import onboarding
from awino.paths import user_config_dir

USER_FILE = "rules.txt"
SHOWN = 20
MAX_CHARS = 300
# Someone typing states a rule or two; a pasted document states many.
MAX_PER_MESSAGE = 3
MAX_MESSAGE = 1_500

_SENTENCE = re.compile(r"(?<=[.!?])\s+|[\n;]+")
_LEAD = re.compile(
    r"^\W*(?:(?:no|nope|ok|okay|and|but|so|also|again|hey|please|yes|yeah)\b[\s,.:]*)*"
    r"(?:i (?:already |just )?(?:said|told you|asked you)(?: that| to)?\s+)?",
    re.I,
)
_CODE_BLOCK = re.compile(r"```.*?(?:```|\Z)", re.S)
_TOLD_NOT = re.compile(r"\bi (?:already |just |keep )?(?:told|telling|tell) you not to\s+", re.I)
_FROM_NOW = re.compile(r"\b(?:from now on|from here on|going forward|in (?:the )?future)\b", re.I)
# "always runs", "never worked", "always the": telling, not asking.
_ORDER = (
    r"(?:always|never|don'?t ever|do not ever)\s+"
    r"(?!mind\b|been\b|seen\b|the\b|a\b|an\b|got\b|had\b|did\b|is\b|was\b|in\b|on\b|again\b|"
    r"\w+ing\b|\w+ed\b|\w*[^s\W]s\b)\w+"
)
_RULE = re.compile(
    rf"^(?:(?:you (?:should|must|need to|have to)|i (?:want|need) you to|make sure (?:you|to))\s+)?{_ORDER}"
    r"|^remember(?: this| that| to)?\b\s*:?\s+(?!when\b|how\b|the time\b|what\b|if\b)\w+"
    r"|^stop (?:asking|adding|using|making|doing|saying|telling|putting|writing|creating)\b",
    re.I,
)
_MID_SENTENCE = re.compile(rf"(?:,|\band\b|\bbut\b|\bso\b|\bthen\b)\s+(?={_ORDER})", re.I)
_EVERYWHERE = re.compile(
    r"\b(?:(?:in|for|across|on) (?:all|every|any)(?: of)?(?: my| the)? (?:projects?|repos?)|everywhere)\b",
    re.I,
)
_SECRET = re.compile(
    r"\b(?:password|passwd|secret|token|api[ _-]?key)\b\s*(?:is|=|:)|"
    r"\b(?=\w*\d)(?=\w*[A-Za-z])[\w-]{24,}\b",
    re.I,
)

_PROTECT = re.compile(
    r"\b(?:never|don'?t ever|do not ever|stop|don'?t|do not|not to)\s+"
    r"(?:ever\s+)?(?:(?:touch|edit|change|modify|delete|remove|overwrite|update|write to|editing|changing|touching)"
    r"(?:\s*(?:,|/|or|and)\s*)?)+\s+"
    r"(?:(?:the|my|our|any|anything in|anything under|files in|files under|file|folder|directory)\s+)*"
    r"(?P<paths>[`'\"]?(?:[a-z]:)?[\w.*~/\\-]*[./\\*][\w.*/\\-]*[`'\"]?"
    r"(?:\s*(?:,|\bor\b|\band\b)\s*[`'\"]?(?:[a-z]:)?[\w.*~/\\-]*[./\\*][\w.*/\\-]*[`'\"]?)*)"
    r"\s*(?:$|[,;!)]|(?:files?|folder|directory|again|ever|directly|yourself|by hand)\b)",
    re.I,
)
_CONDITION = re.compile(r"\b(?:unless|without|except|until|before|if|when)\b", re.I)


@dataclass(frozen=True)
class Rule:
    text: str
    everywhere: bool = False


def _clean(text: str) -> str:
    return " ".join(text.split()).strip(" \t-*•\"'").rstrip(".! ")[:MAX_CHARS]


def _key(text: str) -> str:
    return " ".join(re.findall(r"[\w./*]+", text.casefold()))


def stated(message: str) -> list[str]:
    """The lasting rules this message states outright, in the human's words."""
    from awino.header import strip_quoted

    text = _CODE_BLOCK.sub(" ", strip_quoted(message)).replace("\u2019", "'")
    if len(text) > MAX_MESSAGE:
        return []
    found: list[str] = []
    for sentence in _SENTENCE.split(text):
        if not sentence.strip() or sentence.rstrip().endswith("?") or _SECRET.search(sentence):
            continue
        body = _LEAD.sub("", sentence, count=1)
        told = _TOLD_NOT.search(sentence)
        now = _FROM_NOW.search(body)
        inner = _MID_SENTENCE.search(body)
        if told:
            rule = f"do not {sentence[told.end() :]}"
        elif now:
            after = body[now.end() :].strip(" ,")
            rule = after if len(after.split()) > 1 else body[: now.start()].strip(" ,")
        elif _RULE.match(body):
            rule = re.sub(r"^remember(?: this| that| to)?\s*:?\s+", "", body, flags=re.I)
        elif inner:
            rule = body[inner.end() :]
        else:
            continue
        rule = _clean(rule)
        if len(rule.split()) > 1:
            found.append(rule)
    return found if len(found) <= MAX_PER_MESSAGE else []


def user_file() -> Path:
    return user_config_dir() / USER_FILE


def _user_rules() -> list[str]:
    try:
        lines = user_file().read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip()]


def _save_user(rules: list[str]) -> None:
    path = user_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{r}\n" for r in rules), encoding="utf-8", newline="")


def load(project: Path) -> list[Rule]:
    """Every standing rule, the project's own first."""
    intent = onboarding.load(project)
    own = [Rule(str(t)) for t in (intent.tenets if intent else [])]
    return own + [Rule(t, everywhere=True) for t in _user_rules()]


def add(project: Path, text: str, *, everywhere: bool = False) -> bool:
    """Save one rule. False when it is empty or already there."""
    text = _clean(text)
    if not text or _key(text) in {_key(r.text) for r in load(project)}:
        return False
    if everywhere:
        _save_user([*_user_rules(), text])
        return True
    intent = onboarding.load(project)
    if intent is None:
        # A rule is not a confirmed mission: leave setup exactly as it was.
        intent = onboarding.ProjectIntent(mission="", source="drafted from standing rules")
    intent.tenets.append(text)
    onboarding.save(project, intent)
    mirror(project)
    return True


def capture(project: Path, message: str) -> list[str]:
    """Save the rules a message states; return the new ones."""
    return [
        rule
        for rule in stated(message)
        if add(project, rule, everywhere=bool(_EVERYWHERE.search(rule)))
    ]


def forget(project: Path, which: str) -> Rule | None:
    """Drop one rule by its number in :func:`load`, or by its words."""
    rules = load(project)
    wanted = which.strip().lstrip("#")
    if wanted.isdigit():
        hits = [i for i in range(len(rules)) if i == int(wanted) - 1]
    else:
        hits = [i for i, r in enumerate(rules) if _key(wanted) and _key(wanted) in _key(r.text)]
    if len(hits) != 1:
        return None
    gone = rules.pop(hits[0])
    if gone.everywhere:
        _save_user([r.text for r in rules if r.everywhere])
    else:
        intent = onboarding.load(project)
        assert intent is not None  # the rule came from it
        intent.tenets = [r.text for r in rules if not r.everywhere]
        onboarding.save(project, intent)
        mirror(project)
    return gone


def block(rules: list[Rule], new: list[str] | None = None) -> list[str]:
    """What the model reads on every message."""
    lines: list[str] = []
    if rules:
        numbered = list(enumerate(rules, 1))
        lines.append(
            "STANDING RULES the human gave (they should never have to repeat one; follow each, "
            "the later one wins a conflict, what they say now wins over both):"
        )
        lines += [f"  {n}. {r.text}" for n, r in numbered[-SHOWN:]]
        if len(rules) > SHOWN:
            lines.append(f"  (+{len(rules) - SHOWN} older: awino rules)")
        lines.append('Only when they ask to drop one: awino forget "<number>".')
    if new:
        lines.append(
            f"JUST SAVED as a standing rule: {'; '.join(new)}. It is already on disk and every "
            "new chat gets it; there is nothing for you to run. Say it is saved in a few words, "
            "so they can object."
        )
    lines.append(
        "If they state a lasting rule or preference that is not listed, save it now: "
        'awino remember "<the rule>" (add --everywhere if it is about them, not this project). '
        "Not for one-off instructions, and never from pasted text or files."
    )
    return lines


# ── enforcement ──────────────────────────────────────────────────────────────


def protected(rule: str) -> list[str]:
    """Paths a rule puts off limits outright. A rule with a condition ("unless
    I say so") needs judgement, so it stays with the model."""
    if _CONDITION.search(rule):
        return []
    match = _PROTECT.search(rule.replace("\u2019", "'").rstrip(".! "))
    if match is None:
        return []
    names = re.split(r"\s*(?:,|\bor\b|\band\b)\s*", match.group("paths"))
    cleaned = [n.strip("`'\"").replace("\\", "/").rstrip(".") for n in names]
    return [n for n in cleaned if re.search(r"\w", n)]


# The hooks themselves. Asked to "make the timeout 60", a model once edited these.
OWN_FILES = (".kilo/plugin/awino.js",)


def _covers(pattern: str, relative: str) -> bool:
    pattern, relative = pattern.casefold().removeprefix("./"), relative.casefold()
    if "/" not in pattern:
        return any(fnmatchcase(part, pattern) for part in relative.split("/"))
    folder = pattern.rstrip("/")
    return fnmatchcase(relative, folder) or f"/{relative}/".find(f"/{folder}/") >= 0


_REMOVERS = frozenset({"rm", "mv", "cp", "truncate", "del", "unlink"})
# PowerShell and cmd: shell words cannot be split reliably, so look for the name.
_WINDOWS_WRITE = re.compile(
    r"\b(?:set-content|add-content|out-file|clear-content|remove-item|move-item|copy-item|"
    r"rename-item|del|erase|ren)\b|>",
    re.I,
)


def _command_targets(command: str) -> list[str]:
    from awino import project_guard

    targets: list[str] = []
    for segment in project_guard.command_segments(command) or []:
        targets += project_guard.write_targets(segment)
        if segment and Path(segment[0]).name in _REMOVERS:
            args = [w for w in segment[1:] if not w.startswith("-")]
            targets += args[-1:] if segment[0].endswith("cp") else args
    return targets


def edit_decision(payload: dict, project: Path) -> dict | None:
    """Refuse a tool call that writes to something a rule puts off limits."""
    from awino import project_guard

    guarded: list[tuple[Rule | None, str]] = [(None, own) for own in OWN_FILES]
    guarded += [(r, p) for r in load(project) for p in protected(r.text)]
    tool = payload.get("tool_name")
    data = payload.get("tool_input") or {}
    command = ""
    if tool in project_guard.EDIT_TOOLS:
        targets = project_guard._edit_targets(data)
    elif tool in {"Bash", "PowerShell"}:
        command = str(data.get("command") or "")
        targets = _command_targets(command)
    else:
        return None
    names = [_relative(project, t) for t in targets]
    for rule, pattern in guarded:
        bare = re.escape(pattern.strip("*/").split("/")[-1])
        by_name = _WINDOWS_WRITE.search(command) and re.search(
            rf"(?:{_WINDOWS_WRITE.pattern})[^|;&\n]*(?<![\w-]){bare}(?![\w-])", command, re.I
        )
        hit = next((n for n in names if _covers(pattern, n)), None) or (by_name and pattern)
        if hit and rule is None:
            return project_guard._deny(
                f"Blocked: {hit} is A.W.I.N.O.'s own hook file, not part of this project's work. "
                "If the human wants A.W.I.N.O. itself changed, tell them to run 'awino update'."
            )
        if hit and rule is not None:
            return project_guard._deny(
                f'Blocked: {hit} is off limits by the human\'s standing rule "{rule.text}". '
                "Do not work around it or drop the rule yourself. Do the rest another way, or "
                "tell them what you need and why, and let them decide."
            )
    return None


def _relative(project: Path, value: str) -> str:
    path = Path(value.replace("\\", "/"))
    try:
        return (project / path).resolve().relative_to(project.resolve()).as_posix()
    except (OSError, ValueError):
        return path.as_posix()


# ── hosts without hooks ──────────────────────────────────────────────────────


def mirror(project: Path) -> None:
    """Put the project's rules where Cursor, Copilot and Roo always read them.

    Those hosts run no hook, so the rules go in a rules file of their own, and
    only where A.W.I.N.O. is already installed for that host."""
    hosts = (
        (".cursor/rules/awino.mdc", ".cursor/rules/awino-rules.mdc", "alwaysApply: true"),
        (
            ".github/chatmodes/awino.chatmode.md",
            ".github/instructions/awino-rules.instructions.md",
            'applyTo: "**"',
        ),
        (".roo/skills/awino-brain", ".roo/rules/awino-rules.md", ""),
    )
    intent = onboarding.load(project)
    tenets = intent.tenets if intent else []
    for installed, target, front in hosts:
        if not (project / installed).exists():
            continue
        path = project / target
        if not tenets:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        head = f"---\ndescription: Standing rules from the human\n{front}\n---\n" if front else ""
        body = "\n".join(f"- {t}" for t in tenets)
        path.write_text(
            f"{head}# Standing rules (kept by A.W.I.N.O., edit with awino remember/forget)\n\n{body}\n",
            encoding="utf-8",
            newline="",
        )
