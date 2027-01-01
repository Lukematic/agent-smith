"""Run every awino command for real, the way a person would, and check what it says.

Each group is one story in its own throwaway project, home and copy of
A.W.I.N.O., so nothing of yours is touched. The groups run at the same time and
take about half a minute. A command missing from every story fails the run.

    uv run python scripts/live/features.py            # all of it
    uv run python scripts/live/features.py job -v     # one story, with its output
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO)]

from tests import test_brain, test_deepplan, test_mission_first  # noqa: E402

from awino import mission_brief  # noqa: E402
from awino.cli import registered_command_names  # noqa: E402

COMMANDS = sorted(registered_command_names(), key=len, reverse=True)
TEST = "python -m pytest -q"
SHOP = "def total(items):\n    return sum(i['qty'] * i['price'] for i in items)\n"
CHANGED = (
    "def total(items, member=False):\n"
    "    amount = sum(i['qty'] * i['price'] for i in items)\n"
    "    return amount * 0.9 if member else amount\n"
)
FILES = {
    "README.md": "# Shop\n\nPrices small orders for a market stall.\n",
    ".gitignore": "__pycache__/\n.venv/\n.awino/\n*_cache/\n",
    "shop.py": SHOP,
    "tests/test_shop.py": (
        "import shop\n\n\ndef test_total():\n    assert shop.total([{'qty': 2, 'price': 3}]) == 6\n"
    ),
    "pyproject.toml": (
        '[project]\nname = "shop"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n\n'
        '[dependency-groups]\ndev = ["pytest", "ruff"]\n\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npythonpath = ["."]\n'
    ),
    "plan.md": (
        "# Plan\n\n## Goal\nMembers get 10% off.\n\n## Steps\n1. Change shop.py\n\n"
        f"## Verification\n{TEST}\n"
    ),
}


class Story:
    """One throwaway machine: a home, a project and a copy of A.W.I.N.O."""

    def __init__(self, name: str, root: Path) -> None:
        self.name, self.root = name, root / name
        self.home, self.shop = self.root / "home", self.root / "shop"
        self.awino = self.root / "awino"
        self.seen: set[str] = set()
        self.problems: list[str] = []
        self.log: list[str] = []
        self.home.mkdir(parents=True)
        shutil.copytree(
            REPO,
            self.awino,
            ignore=shutil.ignore_patterns(".venv", ".git", "__pycache__", "cache", "backups"),
        )
        subprocess.run(["uv", "sync", "-q", "--frozen"], cwd=self.awino, check=True)
        for path, text in FILES.items():
            self.write(path, text)
        self.git("init", "-q")
        self.commit("start")

    def git(self, *args: str, cwd: Path | None = None) -> None:
        who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
        subprocess.run(["git", *who, *args], cwd=cwd or self.shop, check=True, capture_output=True)

    def commit(self, message: str, cwd: Path | None = None) -> None:
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-qm", message, cwd=cwd)

    def write(self, path: str, text: str) -> str:
        target = self.shop / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return path

    def run_folder(self) -> Path:
        runs = self.shop / ".awino" / "run"
        return runs / (runs / "CURRENT").read_text(encoding="utf-8").strip()

    def awino_(self, *args: str, says: str = "", code: int | None = 0, stdin: object = None) -> str:
        """Run one command. It must exit with ``code`` (None: any) and print ``says``."""
        line = " ".join(args)
        self.seen.add(next((c for c in COMMANDS if f"{line} ".startswith(f"{c} ")), args[0]))
        inherited = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("AWINO", "CLAUDE", "XDG"))
        }
        done = subprocess.run(
            [sys.executable, "-m", "awino.cli", *args],
            cwd=self.shop,
            input=json.dumps(stdin) if stdin is not None else None,
            env={
                **inherited,
                "HOME": str(self.home),
                "USERPROFILE": str(self.home),
                "APPDATA": str(self.home / "AppData" / "Roaming"),
                "AWINO_HOME": str(self.awino),
                "AWINO_PROJECT": str(self.shop),
                "PYTHONPATH": str(self.awino / "src"),
                "PYTHONIOENCODING": "utf-8",
                "COLUMNS": "200",
            },
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
            stdin=subprocess.DEVNULL if stdin is None else None,
        )
        out = done.stdout + done.stderr
        self.log.append(f"$ awino {line}  -> {done.returncode}\n{out.rstrip()}")
        wanted = says.lower() in out.lower()
        if code not in (None, done.returncode) or not wanted or "Traceback" in out:
            expected = f"exit {code}" + (f" and {says!r}" if says else "")
            self.problems.append(
                f"awino {line}\n    wanted {expected}, got exit {done.returncode}:\n    "
                + "\n    ".join(out.strip().splitlines()[-12:])
            )
        return out

    def hook(self, event: str, says: str = "", code: int = 0, **payload: object) -> str:
        sent = {"session_id": "s1", "cwd": str(self.shop), **payload}
        return self.awino_("hook", event, says=says, code=code, stdin=sent)

    def edit(self, path: str) -> dict:
        given = {"file_path": str(self.shop / path), "old_string": "a", "new_string": "b"}
        return {"tool_name": "Edit", "tool_input": given}


def first_day(s: Story) -> None:
    """Look around, set up, say what the project is for."""
    a = s.awino_
    a("context", says="project")
    a("env")
    a("status", says="chapters indexed")
    a("start", says="Toolchain")
    a("start", "--fix", says="Active run: none")
    a("scaffold")
    a("setup", "--dry-run")
    a("project-bootstrap")
    a("limits")
    a("workflow", says="NO_PROJECT_INTENT", code=2)
    a("onboard", says="mission")
    a("onboard", "--set", "nonsense=x", says="one of mission", code=2)
    answers = {
        "mission": "Price orders without mistakes",
        "primary_user": "Ann, who prices by hand",
        "goals": "total an order; apply a discount",
        "tenets": "never lose an order",
        "expectations": "works offline",
        "success_metric": "no wrong totals in a week",
    }
    a("onboard", *(part for k, v in answers.items() for part in ("--set", f"{k}={v}")), "--confirm")
    a("workflow")
    a("mission", "--heilmeier", says="ANSWERED  1/8")
    a("mission", "--set", "today=by hand", says="ANSWERED  2/8")
    a("mission", says="Price orders without mistakes")


def every_message(s: Story) -> None:
    """The hooks, the saved rules, and the small helpers."""
    a = s.awino_
    a("start", "--fix")
    s.hook("session-start", says="A.W.I.N.O.")
    s.hook("prompt", says="awino-debug", prompt="pytest is failing with a ValueError")
    a("header", "--prompt", "fix the total function", says="[A.W.I.N.O.")
    a("remember", "never edit spec.md")
    a("rules", says="spec.md")
    s.write("spec.md", "# Spec\n")
    s.hook("pre-tool", says="spec.md", **s.edit("spec.md"))
    s.hook("pre-tool", **s.edit("shop.py"))
    a("forget", "1", says="spec.md")
    a("note", "the stall is open on Sundays")
    a("nudge", "off")
    a("nudge", "on")
    a("stance", "--set", "steel-man")
    a("stance", says="steel-man")
    a("think", "devil")
    a("ladder")
    a("plan", "add a member discount")
    a("pit", "--easy", "skip the tests", "--correct", "run them", says="MISALIGNED", code=1)
    a("pit", "--easy", "run them", "--correct", "run them")
    a("critique", "--text", "We leverage synergies in order to deliver.", "--for", "manager")
    a("route", "how should context be managed", says="chapters/")
    a("ask", "what is a harness", says="CLEAR_TO_ASK")
    saved = a("checkback", "add", "price by hand", "--expect", "fewer mistakes", "--in", "14d")
    a("checkback", "list", says="price by hand")
    a("checkback", "close", saved.split()[1], "--verdict", "right", "--result", "fewer")
    a("heal", TEST)
    a("config-review")
    a("reflect")
    a("best", says="Active run: none")
    a("best", "pytest is failing with a ValueError", says="awino-debug")
    a("step")
    a("step", "--reset")
    a("best", "--end")
    a("exam", says="15/15")


def job(s: Story) -> None:
    """A tracked piece of work from the brief to the close."""
    a = s.awino_
    a("start", "--fix")
    a("resume", says="NO_RUN", code=2)
    a("review-doc", "plan.md", "--rubric", "plan", says="APPROVED")
    goal = ("gate", "open", "code-change", "give members 10% off in shop.py", "--scope", "shop.py")
    a(*goal, says="PLAN_REQUIRED", code=2)
    a(*goal, "--plan", "plan.md", says="RUN ")
    a("gate", "status", says="code-change")
    a("understand", says="Problem")
    brief = mission_brief.brief_path(s.run_folder())
    brief.write_text(test_mission_first._doc(test_mission_first.BRIEF), encoding="utf-8")
    a("understand", "confirm", "--by", "Ann", "--quote", "yes, that is it")
    a("gate", "plan", "hold", "--by", "Ann", "--reason", "wait")
    a("gate", "plan", "reject", "--by", "Ann", "--reason", "smaller please")
    a("gate", "plan", "approve", "--by", "Ann", "--reason", "fine")
    a("gate", "plan", "status", says="approve")
    a("gate", "skill", "awino-rpi")
    a("gate", "checkpoint", "--phase", "build", "--summary", "half way", "--next", "test",
      "--pending", "round up?", "--option", "yes", "--option", "no")  # fmt: skip
    a("gate", "block", says="no failing executed gate", code=1)
    a("gate", "decide", "yes", "--by", "Ann")
    a("resume", says="test")
    s.write("shop.py", CHANGED)
    a("gate", "loop", "tested", "--cmd", TEST, "--max-iterations", "2", says="PASS")
    a("gate", "record", "tested", "--cmd", TEST, says="PASS")
    a("gate", "record-completeness", "--achieved", "3", "--stated", "10", says="3/10", code=1)
    a("gate", "close", says="3/10", code=1)
    a("gate", "record-completeness", "--achieved", "10", "--stated", "10", says="10/10")
    a("gate", "review", "--verdict", "approved", "--by", "Bo", "--diff-base", "HEAD")
    a("gate", "check", "--diff-base", "HEAD")
    a("gate", "close", says="explained", code=1)
    a("explain", says="WHY")
    explained = mission_brief.explanation_path(s.run_folder())
    explained.write_text(test_mission_first._doc(test_mission_first.EXPLANATION), encoding="utf-8")
    a("explain", "record", "--by", "agent", says="What we noticed")
    a("gate", "score")
    a("gate", "close", says="walkthrough written")


def bug_and_helpers(s: Story) -> None:
    """A bug from first look to fix, then work handed to other agents."""
    a = s.awino_
    a("start", "--fix")
    a("debug", "begin", "total is wrong for members", "--scope", "shop.py")
    a("debug", "evidence", "reproduction", "pytest fails with 5 instead of 6")
    a("debug", "hypothesize", "the discount is applied twice")
    a("debug", "authorize-fix", "--by", "Ann")
    a("debug", "attempt", "apply it once", "tests pass", "--succeeded")
    a("debug", "verify", "--cmd", TEST, says="PASS")
    a("gate", "pause", "--by", "Ann", "--reason", "later")
    a("gate", "open", "bugfix", "total is wrong", "--scope", "shop.py")
    a("understand", "waive", "--by", "Ann", "--reason", "one line", code=1)
    a("floor", "open", "fix total in shop.py", "--scope", "shop.py", "--verify", TEST)
    s.write("shop.py", CHANGED)
    a("floor", "close", says="COMPLETE")
    worker = {
        "id": "one",
        "role": "builder",
        "objective": "add a docstring",
        "scope": ["shop.py"],
        "context": [],
        "verify": TEST,
        "depends_on": [],
    }
    a("delegate", s.write("work.json", json.dumps({"assignments": [worker]})), "--dry-run")


def think_it_through(s: Story) -> None:
    """Brain: from a messy problem to a report."""
    a = s.awino_
    a("start", "--fix")
    a("brain", "me", "--init")
    (s.home / ".awino/brain/me.md").write_text(test_brain.PROFILE, encoding="utf-8")
    a("brain", "me", says="Strengths")
    s.write("brief.md", "The city wants to know which pipes break next.\n")
    a("brain", "start", "Which pipes break next", "--brief", "brief.md")
    a("brain", "list", says="pipes")
    a("brain", "stage", "problem", says="one sentence")
    for stage, text in test_brain.DOCS.items():
        a("brain", "record", stage, "--file", s.write(f"{stage}.md", text))
        if stage in ("problem", "options"):
            a("brain", "confirm", stage, "--note", "yes, that is right")
    a("brain", "export", str(s.root / "out"))


def plan_deeply(s: Story) -> None:
    """Deepplan: the interview, the plan, the tracker, the approval."""
    a = s.awino_
    a("start", "--fix")
    s.write("notes/app.py", test_deepplan.APP)
    s.write("notes/store.py", test_deepplan.STORE)
    s.write("tests/test_app.py", "def test_nothing():\n    pass\n")
    s.commit("notes")
    a("deepplan", "start", "Per-user notes", "--brief", s.write("brief.md", "Notes per user.\n"))
    a("deepplan", "stage", "frame", says="##")

    def record(stage: str, text: str) -> None:
        a("deepplan", "record", stage, "--file", s.write(f"{stage}.md", text))

    def ask(question: str, answer: str, *flags: str) -> None:
        a("deepplan", "ask", question, "--recommend", answer, "--why", "simplest", *flags)

    record("frame", test_deepplan.FRAME)
    ask("Who reads the notes?", "only the owner")
    a("deepplan", "answer", "--accept")
    ask("What if two people share a name?", "use ids", "--challenge")
    a("deepplan", "answer", "use ids")
    ask("Keep history?", "no", "--not-blocking")
    a("deepplan", "defer", "--reason", "later")
    a("deepplan", "learn", "notes are kept in a list", "--evidence", "notes/app.py:5")
    ask("Delete too?", "yes")
    a("deepplan", "answer", "yes")
    a("deepplan", "grill-done", "--enough", "that covers it")
    record("directions", test_deepplan.DIRECTIONS)
    a("deepplan", "confirm", "directions", "--note", "go with the first")
    for stage in ("recon", "slices", "redteam"):
        record(stage, getattr(test_deepplan, stage.upper()))
    a("deepplan", "compile")
    a("deepplan", "list", says="per-user-notes")
    if shutil.which("sd"):
        a("work-init", "--confirm")
        a("deepplan", "seeds", says="step")
        listed = a("work")
        a("deepplan", "go", "--by", "Ann", "--note", "yes, go")
        a("deepplan", "done", "1", says="FAIL", code=1)
        found = re.search(r"\bshop-\w+", listed)
        a("work-close", found[0] if found else "?", says="gates unmet", code=1)
        return
    missing = "sd is not on PATH"
    a("work-init", "--no-input", says=missing, code=1)
    a("work", says=missing)
    a("work-close", "x-1", says=missing, code=1)
    a("deepplan", "seeds", says=missing, code=2)
    a("deepplan", "go", "--by", "Ann", "--note", "yes, go")
    a("deepplan", "done", "1", says="FAIL", code=1)  # its own test is not written yet


def install_and_update(s: Story) -> None:
    """Install into the editors, check health, back up, update, go back."""
    a = s.awino_
    a("link", "--dry-run")
    a("install", "--dry-run", "--harness", "kilo")
    a("install", "--harness", "kilo", "--project")
    a("install-status", says="kilo")
    a("install-refresh", says="already current")
    a("install-mode", "--dry-run", says="No global editor found", code=1)
    a("mode-status")
    a("skills", says="awino-debug")
    a("skills", "--route", "fix a failing test", says="awino-debug")
    a("validate")
    a("validate", "--selftest")
    a("doctor", "--fast", says="fail=0")
    a("tidy", "--dry-run")
    a("clean")
    a("fix")
    a("release", "verify", says="skill:awino-debug")
    a("drift", code=None)  # differs, agrees or is offline: never a crash
    a("fetch", "chapters/1-foundations/_index.md", says="sha=")
    a("knowledge-update", code=None)
    a("push", code=1)
    s.git("init", "-q", cwd=s.awino)
    s.commit("installed", cwd=s.awino)
    a("update", "--check", says="no upstream", code=1)
    backup = re.search(r"BACKUP\s+(\S.*)", a("update-preflight", "--no-pull", says="BACKUP"))
    a("rollback", backup[1].strip() if backup else "none")
    a("update", code=1)


STORIES = {
    story.__name__.replace("_", "-"): story
    for story in (
        first_day,
        every_message,
        job,
        bug_and_helpers,
        think_it_through,
        plan_deeply,
        install_and_update,
    )
}


def main() -> int:
    wanted = [arg for arg in sys.argv[1:] if not arg.startswith("-")] or list(STORIES)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:

        def tell(name: str) -> Story:
            story = Story(name, Path(folder))
            try:
                STORIES[name](story)
            except Exception as exc:
                story.problems.append(f"the story stopped: {exc!r}")
            return story

        with ThreadPoolExecutor(4) as pool:
            told = list(pool.map(tell, wanted))
    for story in told:
        if "-v" in sys.argv:
            print("\n\n".join(story.log))
        print(f"{'ok  ' if not story.problems else 'BAD '} {story.name}: {len(story.log)} runs")
        for problem in story.problems:
            print(f"  {problem}")
    never = sorted(set(COMMANDS) - set().union(*(story.seen for story in told)))
    if len(wanted) == len(STORIES):
        print(f"{len(COMMANDS) - len(never)}/{len(COMMANDS)} commands run")
        for name in never:
            print(f"  never run: {name}")
    else:
        never = []
    return 1 if never or any(story.problems for story in told) else 0


if __name__ == "__main__":
    raise SystemExit(main())
