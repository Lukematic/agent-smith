"""Check-backs: decisions and process changes that come back to be judged.

A decision nobody revisits teaches nothing, and an improvement nobody measures
is a guess. ``awino-decide`` and ``awino-kaizen`` save what was chosen, what was
expected and when to look. On that day the prompt hook brings it up once, and
the verdict is kept so the human can see how often their calls come out right.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from awino.session_log import redact_secrets

STORE = "checkbacks.json"
KINDS = ("decision", "change")
VERDICTS = ("right", "wrong", "mixed")
_IN = re.compile(r"^(\d{1,3})\s*([dw])$", re.I)


class CheckbackError(Exception):
    """The store is unreadable or the request does not make sense."""


@dataclass
class Checkback:
    id: str
    kind: str
    what: str
    expect: str
    made: str
    due: str
    verdict: str = ""
    result: str = ""

    @property
    def open(self) -> bool:
        return not self.verdict


def load(state_root: Path) -> list[Checkback]:
    path = state_root / STORE
    if not path.is_file():
        return []
    try:
        return [Checkback(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError) as exc:
        # Refuse rather than start over: a rewrite would erase the history.
        raise CheckbackError(f"cannot read {path}: {exc}") from exc


def _save(state_root: Path, items: list[Checkback]) -> None:
    state_root.mkdir(parents=True, exist_ok=True)
    path = state_root / STORE
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps([asdict(i) for i in items], indent=2), encoding="utf-8")
    temporary.replace(path)


def parse_wait(text: str) -> int:
    """Days in "10d" or "2w"."""
    match = _IN.match(text.strip())
    days = int(match.group(1)) * (7 if match.group(2).lower() == "w" else 1) if match else 0
    if days < 1:
        raise CheckbackError(f"--in must look like 10d or 2w, not {text!r}")
    return days


def add(
    state_root: Path, kind: str, what: str, expect: str, wait: str, today: date | None = None
) -> Checkback:
    if kind not in KINDS:
        raise CheckbackError(f"--kind must be one of: {', '.join(KINDS)}")
    if not what.strip() or not expect.strip():
        raise CheckbackError("say both what was chosen and what you expect to see")
    today = today or date.today()
    items = load(state_root)
    number = 1 + max((int(i.id.removeprefix("c")) for i in items), default=0)
    item = Checkback(
        id=f"c{number}",
        kind=kind,
        what=redact_secrets(what.strip()),
        expect=redact_secrets(expect.strip()),
        made=today.isoformat(),
        due=(today + timedelta(days=parse_wait(wait))).isoformat(),
    )
    _save(state_root, [*items, item])
    return item


def close(state_root: Path, item_id: str, verdict: str, result: str) -> Checkback:
    if verdict not in VERDICTS:
        raise CheckbackError(f"--verdict must be one of: {', '.join(VERDICTS)}")
    if not result.strip():
        raise CheckbackError("--result needs what actually happened")
    items = load(state_root)
    for item in items:
        if item.id == item_id:
            if not item.open:
                raise CheckbackError(f"{item_id} is already closed ({item.verdict})")
            item.verdict, item.result = verdict, redact_secrets(result.strip())
            _save(state_root, items)
            return item
    raise CheckbackError(f"no check-back {item_id!r}")


def due(state_root: Path, today: date | None = None) -> Checkback | None:
    """The oldest open check-back whose day has come."""
    now = (today or date.today()).isoformat()
    ready = [i for i in load(state_root) if i.open and i.due <= now]
    return min(ready, key=lambda i: i.due, default=None)


def score(items: list[Checkback]) -> str:
    judged = [i for i in items if not i.open]
    right = sum(i.verdict == "right" for i in judged)
    return f"{right} of {len(judged)} came out as expected" if judged else "none judged yet"
