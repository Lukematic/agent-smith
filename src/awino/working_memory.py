"""Working memory: the mind to the ledger's court record.

The architecture this serves: mission + success criteria = the target,
seeds = the commitments, facts/decisions = the understanding, ledger = the
proof, user model = the who.

Three pieces, all deterministic, all in project state (``.awino/``) except the
user model (``~/.awino/profile.yaml`` -- the human is not the project):

- ``Facts`` (``.awino/facts.md``): durable project facts, append-only.
  Corrections never silently overwrite: the old entry is marked superseded
  with a dated note pointing at the new one.
- ``Decisions`` (``.awino/decisions.md``): every significant decision with
  its rationale.
- ``UserModel`` (``~/.awino/profile.yaml``): how this human works -- learned,
  not assumed. Seeded from explicit answers, updated by a small named set of
  deterministic learning rules (``RULE-*`` below), never vibes. Fields the
  human set explicitly are never overwritten by a rule.

Session-end writes facts/decisions deltas. This module is the storage and the
rules; the CLI and the playbook own the hooks that call it.
"""

from __future__ import annotations

import copy
import re
from datetime import UTC, datetime
from pathlib import Path

import yaml

from awino.paths import user_config_dir

# ── shared ───────────────────────────────────────────────────────────────────


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


# ── facts ────────────────────────────────────────────────────────────────────
# facts.md is append-only markdown: human-readable, and corrections supersede
# with a dated note on the old entry pointing at the new one. Never silently
# overwritten -- the old entry stays, marked, so a reader sees the correction
# happened instead of history being rewritten.

FACTS_FILENAME = "facts.md"

_FACT_HEADER_RE = re.compile(r"^##\s+(F-\d+)\s+—\s+(\d{4}-\d{2}-\d{2})(.*?)$", re.MULTILINE)


class Fact:
    def __init__(
        self,
        id: str,
        date: str,
        text: str,
        superseded_by: str | None = None,
        supersedes: str | None = None,
    ) -> None:
        self.id = id
        self.date = date
        self.text = text
        self.superseded_by = superseded_by
        self.supersedes = supersedes


class Facts:
    """Durable project facts, appended as discovered, corrected by supersession."""

    def __init__(self, state_root: Path) -> None:
        self.state_root = state_root

    @property
    def path(self) -> Path:
        return self.state_root / FACTS_FILENAME

    def _read(self) -> str:
        if not self.path.is_file():
            return ""
        return self.path.read_text(encoding="utf-8")

    def _write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8", newline="")

    def entries(self) -> list[Fact]:
        """Parse every entry, oldest first."""
        text = self._read()
        matches = list(_FACT_HEADER_RE.finditer(text))
        out: list[Fact] = []
        for i, match in enumerate(matches):
            body = text[match.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            tail = match.group(3)
            superseded_by: str | None = None
            supersedes: str | None = None
            m = re.search(r"SUPERSEDED by (F-\d+)", tail)
            if m:
                superseded_by = m.group(1)
            m = re.search(r"\(supersedes (F-\d+)\)", tail)
            if m:
                supersedes = m.group(1)
            out.append(
                Fact(
                    id=match.group(1),
                    date=match.group(2),
                    text=body.strip(),
                    superseded_by=superseded_by,
                    supersedes=supersedes,
                )
            )
        return out

    def get(self, fact_id: str) -> Fact | None:
        for entry in self.entries():
            if entry.id == fact_id:
                return entry
        return None

    def _next_id(self) -> str:
        ids = [e.id for e in self.entries()]
        nums = [int(i.split("-")[1]) for i in ids if i.startswith("F-")]
        return f"F-{max(nums, default=0) + 1:04d}"

    def append(self, text: str) -> str:
        """Append one fact. Returns its id."""
        text = text.strip()
        if not text:
            raise ValueError("cannot record an empty fact")
        fact_id = self._next_id()
        current = self._read()
        if not current:
            current = "# Facts\n"
        if not current.endswith("\n"):
            current += "\n"
        current += f"\n## {fact_id} — {_today()}\n\n{text}\n"
        self._write(current)
        return fact_id

    def correct(self, old_id: str, new_text: str, note: str = "") -> str:
        """Supersede an old fact: the old entry is marked (never rewritten),
        and the new entry points back at it. Returns the new id."""
        old = self.get(old_id)
        if old is None:
            raise KeyError(f"no such fact {old_id!r}")
        if old.superseded_by is not None:
            raise ValueError(
                f"{old_id} was already superseded by {old.superseded_by}; "
                "correct the latest entry instead"
            )
        new_text = new_text.strip()
        if not new_text:
            raise ValueError("cannot record an empty fact")
        new_id = self._next_id()
        today = _today()
        current = self._read()
        # Mark the old header in place: a dated note pointing at the new one.
        # This is the only edit ever made to an existing entry, and it only
        # ever adds the marker -- the old text is untouched.
        old_header = f"## {old.id} — {old.date}"
        marked = f"## {old.id} — {old.date} — SUPERSEDED by {new_id} on {today}"
        if old_header not in current:
            raise KeyError(f"fact {old_id!r} header not found; file changed under us")
        current = current.replace(old_header, marked, 1)
        extra = f"\n> Correction note: {note.strip()}\n" if note.strip() else ""
        current += f"\n## {new_id} — {today} (supersedes {old.id})\n{extra}\n{new_text}\n"
        self._write(current)
        return new_id


# ── decisions ────────────────────────────────────────────────────────────────
# decisions.md: every significant decision with its rationale.

DECISIONS_FILENAME = "decisions.md"

#: Stored as the why when none was recorded -- the why is judgment, never invented.
WHY_MISSING = "(why not recorded)"

_DECISION_HEADER_RE = re.compile(r"^##\s+(D-\d+)\s+—\s+(\d{4}-\d{2}-\d{2})(.*?)$", re.MULTILINE)
_FIELD_RE = re.compile(r"^(decision|why|source|key|at):\s*(.*?)\s*$", re.MULTILINE)


class Decision:
    def __init__(
        self,
        id: str,
        date: str,
        decision: str,
        why: str,
        source: str,
        key: str | None,
        at: str,
        superseded_by: str | None = None,
    ) -> None:
        self.id = id
        self.date = date
        self.decision = decision
        self.why = why
        self.source = source
        self.key = key
        self.at = at
        self.superseded_by = superseded_by


class Decisions:
    """The project's decision log: what was decided, and why."""

    def __init__(self, state_root: Path) -> None:
        self.state_root = state_root

    @property
    def path(self) -> Path:
        return self.state_root / DECISIONS_FILENAME

    def _read(self) -> str:
        if not self.path.is_file():
            return ""
        return self.path.read_text(encoding="utf-8")

    def _write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8", newline="")

    def entries(self) -> list[Decision]:
        text = self._read()
        matches = list(_DECISION_HEADER_RE.finditer(text))
        out: list[Decision] = []
        for i, match in enumerate(matches):
            body = text[match.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            fields = {"decision": "", "why": "", "source": "", "key": "", "at": ""}
            for line in body.splitlines():
                m = _FIELD_RE.match(line)
                if m:
                    fields[m.group(1)] = m.group(2)
            tail = match.group(3)
            superseded_by: str | None = None
            m = re.search(r"SUPERSEDED by (D-\d+)", tail)
            if m:
                superseded_by = m.group(1)
            out.append(
                Decision(
                    id=match.group(1),
                    date=match.group(2),
                    decision=fields["decision"],
                    why=fields["why"],
                    source=fields["source"],
                    key=fields["key"] or None,
                    at=fields["at"],
                    superseded_by=superseded_by,
                )
            )
        return out

    def get(self, decision_id: str) -> Decision | None:
        for entry in self.entries():
            if entry.id == decision_id:
                return entry
        return None

    def by_key(self, key: str) -> Decision | None:
        """The latest non-superseded entry recorded under `key`, if any."""
        for entry in reversed(self.entries()):
            if entry.key == key and entry.superseded_by is None:
                return entry
        return None

    def _next_id(self) -> str:
        ids = [e.id for e in self.entries()]
        nums = [int(i.split("-")[1]) for i in ids if i.startswith("D-")]
        return f"D-{max(nums, default=0) + 1:04d}"

    def record(
        self,
        decision: str,
        why: str,
        source: str,
        key: str | None = None,
    ) -> str:
        """Record one decision with its rationale. Returns its id.

        When `key` names an existing live entry (e.g. a re-answered pairing
        question), the old entry is marked superseded and the new one takes
        its place -- a changed mind is auditable, not rewritten.
        """
        decision = decision.strip()
        if not decision:
            raise ValueError("cannot record an empty decision")
        why = why.strip() or WHY_MISSING
        new_id = self._next_id()
        superseded_note = ""
        if key is not None:
            previous = self.by_key(key)
            if previous is not None:
                current = self._read()
                old_header = f"## {previous.id} — {previous.date}"
                marked = (
                    f"## {previous.id} — {previous.date} — SUPERSEDED by {new_id} on {_today()}"
                )
                current = current.replace(old_header, marked, 1)
                self._write(current)
                superseded_note = f" (supersedes {previous.id})"
        current = self._read()
        if not current:
            current = "# Decisions\n"
        if not current.endswith("\n"):
            current += "\n"
        current += (
            f"\n## {new_id} — {_today()}{superseded_note}\n"
            f"decision: {decision}\n"
            f"why: {why}\n"
            f"source: {source.strip()}\n" + (f"key: {key}\n" if key else "") + f"at: {_now_iso()}\n"
        )
        self._write(current)
        return new_id


# ── user model ───────────────────────────────────────────────────────────────
# ~/.awino/profile.yaml: how this human works. Learned, not assumed -- the
# learning rules below are explicit and deterministic (a small named rule set,
# not vibes). Fields the human set explicitly (the `explicit` list) are never
# overwritten by a rule; the skipped update is recorded in `learned` so the
# rule firing is visible instead of silent.

PROFILE_FILENAME = "profile.yaml"
PROFILE_VERSION = 1

#: The named learning rules. Each maps evidence -> one field change.
RULES = (
    "RULE-CHALLENGE-WANT",  # correction welcomes a challenge -> wants_challenges=true
    "RULE-CHALLENGE-AVOID",  # correction rejects a challenge -> wants_challenges=false
    "RULE-OPTIONS-FEW",  # correction says "fewer/too many options" -> options_style=few
    "RULE-OPTIONS-MANY",  # correction asks for more options -> options_style=standard
    "RULE-STANCE-DIRECT",  # correction says "be direct" -> preferred_stance=expert
)

_CHALLENGE_WANT_RE = re.compile(r"good challenge|challenge accepted|push ?back more|be blunt", re.I)
_CHALLENGE_AVOID_RE = re.compile(r"stop challenging|don't push back|too confrontational", re.I)
_OPTIONS_FEW_RE = re.compile(r"fewer options|too many options", re.I)
_OPTIONS_MANY_RE = re.compile(r"more options|show me (the )?alternatives", re.I)
_STANCE_DIRECT_RE = re.compile(r"be (more )?direct|just tell me straight|no sugarcoat", re.I)
_PROFILE_DEFAULTS: dict = {
    "version": PROFILE_VERSION,
    # Fields the human set by hand (explicit answers). Learning rules never
    # touch these; the file is the answer surface.
    "explicit": [],
    "narration_verbosity": "normal",  # normal|terse|verbose
    "wants_challenges": None,  # None|true|false (None = unknown, not assumed)
    "options_style": "standard",  # standard|few
    "recommendation_scope": "honda-first",  # honda-first|big-first
    "preferred_stance": None,  # null|stance name, seeded from explicit answers
    "learned": [],  # audit trail: {at, rule, evidence, field, from, to}
}


class UserModel:
    """The human, learned. Reads/writes ~/.awino/profile.yaml."""

    @staticmethod
    def path() -> Path:
        return user_config_dir() / PROFILE_FILENAME

    @classmethod
    def load(cls) -> dict:
        """The profile merged over defaults. Missing or corrupt file ->
        defaults (never a crash: calibration must degrade, not refuse)."""
        profile = copy.deepcopy(_PROFILE_DEFAULTS)
        path = cls.path()
        if not path.is_file():
            return profile
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            return profile
        if not isinstance(data, dict):
            return profile
        for key in _PROFILE_DEFAULTS:
            if key in data:
                profile[key] = data[key]
        return profile

    @classmethod
    def save(cls, profile: dict) -> Path:
        path = cls.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {key: profile.get(key, default) for key, default in _PROFILE_DEFAULTS.items()}
        path.write_text(
            yaml.safe_dump(payload, sort_keys=True, allow_unicode=True),
            encoding="utf-8",
            newline="",
        )
        return path

    @staticmethod
    def _apply(profile: dict, field: str, value: object, rule: str, evidence: str) -> bool:
        """Apply one rule's update. Returns True when the profile changed."""
        if field in profile.get("explicit", []):
            profile.setdefault("learned", []).append(
                {
                    "at": _now_iso(),
                    "rule": rule,
                    "evidence": evidence[:200],
                    "field": field,
                    "from": profile.get(field),
                    "to": value,
                    "skipped": "explicit",
                }
            )
            return False
        if profile.get(field) == value:
            return False
        old = profile.get(field)
        profile[field] = value
        profile.setdefault("learned", []).append(
            {
                "at": _now_iso(),
                "rule": rule,
                "evidence": evidence[:200],
                "field": field,
                "from": old,
                "to": value,
            }
        )
        return True

    @classmethod
    def apply_corrections(cls, profile: dict, texts: list[str]) -> bool:
        """Learn from session corrections. Called by session-end."""
        changed = False
        for text in texts:
            text = text or ""
            if _CHALLENGE_WANT_RE.search(text):
                changed |= cls._apply(
                    profile, "wants_challenges", True, "RULE-CHALLENGE-WANT", text[:160]
                )
            if _CHALLENGE_AVOID_RE.search(text):
                changed |= cls._apply(
                    profile, "wants_challenges", False, "RULE-CHALLENGE-AVOID", text[:160]
                )
            if _OPTIONS_FEW_RE.search(text):
                changed |= cls._apply(
                    profile, "options_style", "few", "RULE-OPTIONS-FEW", text[:160]
                )
            if _OPTIONS_MANY_RE.search(text):
                changed |= cls._apply(
                    profile,
                    "options_style",
                    "standard",
                    "RULE-OPTIONS-MANY",
                    text[:160],
                )
            if _STANCE_DIRECT_RE.search(text):
                changed |= cls._apply(
                    profile,
                    "preferred_stance",
                    "expert",
                    "RULE-STANCE-DIRECT",
                    text[:160],
                )
        return changed

    # -- calibration: how the model is read -----------------------------------

    @staticmethod
    def narration(profile: dict) -> str:
        """Preferred narration verbosity."""
        return profile.get("narration_verbosity") or "normal"

    @staticmethod
    def recommendation_scope(profile: dict) -> str:
        """How recommendations are presented: honda-first or big-first."""
        return profile.get("recommendation_scope") or "honda-first"

    @staticmethod
    def calibration_line(profile: dict) -> str | None:
        """One compact line for stance display, or None when unlearned."""
        learned = profile.get("learned") or []
        explicit = profile.get("explicit") or []
        if not learned and not explicit and profile.get("preferred_stance") is None:
            return None
        bits = [
            f"narration={UserModel.narration(profile)}",
            f"challenges={profile.get('wants_challenges')}",
            f"options={profile.get('options_style')}",
            f"scope={UserModel.recommendation_scope(profile)}",
        ]
        if profile.get("preferred_stance"):
            bits.append(f"stance={profile['preferred_stance']}")
        bits.append(f"({len(learned)} learned)")
        return " ".join(bits)
