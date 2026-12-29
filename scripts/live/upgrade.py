"""Rehearse `awino update` on a machine with history, not on a clean one.

Every update bug that reached a user passed on fresh setups. This seeds what a
long-lived Kilo setup really holds, runs the real update from a real older
version, and checks what is left. With --kilo it also asks the real Kilo which
agents it sees and whether the hooks reach the model. Standard library only.

    python scripts/live/upgrade.py --kilo path/to/kilo
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
AUGUST = "975b03c^"  # the last release whose status line said "budget"
STAMP = "20260824T213905985986Z"
MARK = "REHEARSAL-NEXT-VERSION"
VERSION = re.search(
    r'version = "([\d.]+)"', (REPO / "pyproject.toml").read_text(encoding="utf-8")
).group(1)
SEEN: list[str] = []  # every request Kilo made to the model
QUESTION = "how should we group these messages into topics so they do not drift over time"


def sh(*command: str, cwd: Path, env: dict | None = None, check: bool = True) -> str:
    done = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=400,
        stdin=subprocess.DEVNULL,
    )
    if check and done.returncode:
        raise SystemExit(f"{command} failed\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    return done.stdout + done.stderr


class Machine:
    """A throwaway user: home folder, an old A.W.I.N.O. clone and a project."""

    def __init__(self, folder: Path, old: str, bump: bool) -> None:
        self.folder = folder
        self.home = folder / "home"
        self.clone = folder / "clone"
        self.project = folder / "One Drive - X" / "proj"
        self.kilo_home = self.home / ".config" / "kilo"
        for path in (self.home, self.project):
            path.mkdir(parents=True)
        user = {"HOME": self.home, "USERPROFILE": self.home, "UV_LINK_MODE": "copy"}
        dropped = ("AWINO", "VIRTUAL_ENV", "CLAUDE", "PYTHONPATH")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(dropped)}
        self.env |= {k: str(v) for k, v in user.items()}
        self._publish(old, bump)
        self._seed()

    def _publish(self, old: str, bump: bool) -> None:
        """An origin whose main is this checkout, optionally one release ahead."""
        origin = self.folder / "origin.git"
        sh("git", "clone", "-q", "--bare", str(REPO), str(origin), cwd=self.folder)
        head = sh("git", "rev-parse", "HEAD", cwd=REPO).strip()
        sh("git", "update-ref", "refs/heads/main", head, cwd=origin)
        sh("git", "symbolic-ref", "HEAD", "refs/heads/main", cwd=origin)
        sh("git", "clone", "-q", str(origin), str(self.clone), cwd=self.folder)
        if bump:
            for name in ("pyproject.toml", "uv.lock", "src/awino/__init__.py"):
                path = self.clone / name
                text = path.read_text(encoding="utf-8")
                path.write_text(text.replace(f'"{VERSION}"', '"99.0.0"'), encoding="utf-8")
            persona = self.clone / "agents" / "awino.md"
            persona.write_text(persona.read_text("utf-8") + f"\n{MARK}\n", encoding="utf-8")
            who = ("-c", "user.name=ci", "-c", "user.email=ci@example.com")
            sh("git", *who, "commit", "-qam", "next", cwd=self.clone)
            sh("git", "push", "-q", "origin", "HEAD:main", cwd=self.clone)
        sh("git", "reset", "-q", "--hard", old, cwd=self.clone)

    def _seed(self) -> None:
        august = sh("git", "show", f"{AUGUST}:agents/awino.md", cwd=REPO)
        body = august.split("---", 2)[2]
        persona = f"---\ndescription: old\nmode: primary\n---{body}"
        agent = self.project / ".kilo" / "agent"
        files = {
            agent / ".awino-backups" / STAMP / "awino.md": persona,
            agent / "awino.md": persona,
            self.project / ".kilo" / "agents" / "awino.md": persona + "\nedited by hand\n",
            self.kilo_home / "agent" / "awino.md": persona,
            self.kilo_home / "agent" / ".awino-backups" / STAMP / "awino.md": persona,
            self.kilo_home / "agents" / "awino.md": persona,
            agent / "helper.md": "---\r\nname: helper\r\ndescription: x\r\n"
            "tools: Read, Grep\r\n---\r\nhi\r\n",
            self.project / "README.md": "# Messages\n\nNothing may leave this machine.\n",
        }
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="")
        sh("git", "init", "-q", ".", cwd=self.project)

    def awino(self, *args: str) -> str:
        launcher = [str(self.clone / "bin" / "awino")]
        if os.name == "nt":
            launcher = ["pwsh", "-NoProfile", "-File", str(self.clone / "bin" / "awino.ps1")]
        return sh(*launcher, *args, cwd=self.project, env=self.env, check=False)

    def problems(self, version: str) -> list[str]:
        """What a user would still notice."""
        found = []
        for root in (self.project / ".kilo", self.kilo_home):
            scanned = [p for n in ("agent", "agents") for p in (root / n).rglob("*.md")]
            for path in scanned:
                text = path.read_text(encoding="utf-8")
                if "| budget:" in text:
                    found.append(f"August persona still loadable: {path}")
                if ".awino-backups" in path.parts:
                    found.append(f"backup offered as an agent: {path}")
                if re.search(r"^tools: \w", text, re.M):
                    found.append(f"agent Kilo rejects: {path}")
            persona = root / "agent" / "awino.md"
            if not persona.is_file() or "| knowledge:" not in persona.read_text("utf-8"):
                found.append(f"no current persona: {persona}")
            if not list((root / ".awino-backups").rglob("awino.md")):
                found.append(f"old persona was not kept as a backup under {root}")
        if version not in (reported := self.awino("--version")):
            found.append(f"awino --version is not {version}: {reported.strip()[-200:]}")
        return found


class Model(BaseHTTPRequestHandler):
    """Records what the model is sent, and says ok."""

    def log_message(self, *_args) -> None: ...

    def do_POST(self) -> None:
        SEEN.append(self.rfile.read(int(self.headers["content-length"])).decode("utf-8"))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for delta, finish in (({"role": "assistant", "content": "ok"}, None), ({}, "stop")):
            choice = {"index": 0, "delta": delta, "finish_reason": finish}
            chunk = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m"}
            data = json.dumps({**chunk, "choices": [choice]})
            self.wfile.write(f"data: {data}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


def ask_kilo(kilo: str, machine: Machine) -> list[str]:
    """What the real Kilo makes of the result: its agents, and one message."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = machine.project / ".kilo" / "kilo.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    options = {"baseURL": f"http://127.0.0.1:{server.server_port}/v1", "apiKey": "none"}
    model = {"name": "m", "tool_call": True, "limit": {"context": 200000, "output": 8000}}
    data["provider"] = {
        "fake": {"npm": "@ai-sdk/openai-compatible", "options": options, "models": {"m": model}}
    }
    data["model"] = "fake/m"
    config.write_text(json.dumps(data), encoding="utf-8")
    local = {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
    # Kilo finds the project through PWD, and would use any cloud keys it sees.
    env = {k: v for k, v in machine.env.items() if not k.startswith(("AWS_", "ANTHROPIC_"))}
    env |= {**local, "PWD": str(machine.project)}
    found = []
    agents = sh(kilo, "agent", "list", cwd=machine.project, env=env, check=False)
    if not re.search(r"^awino \(primary\)", agents, re.M):
        found.append(f"Kilo does not list awino: {agents[-600:]}")
    if ".awino-backups" in agents or "is invalid" in agents:
        found.append(f"Kilo lists a backup or rejects an agent: {agents[-600:]}")
    SEEN.clear()
    out = sh(kilo, "run", QUESTION, cwd=machine.project, env=env, check=False)
    server.shutdown()
    sent = "\n".join(SEEN)
    for what, text in {
        "the current persona": "| knowledge:",
        "the prompt hook": "Begin your reply with this exact line",
        "the files to open first": "LOOK FIRST",
        "the skills": "awino-decide",
    }.items():
        if text not in sent:
            found.append(f"the model was not sent {what} ({len(sent)} chars): {out[-400:]}")
    if "| budget:" in sent:
        found.append("the model was sent the August persona")
    return found


def rehearse(old: str, bump: bool, updates: int, kilo: str | None) -> list[str]:
    folder = Path(tempfile.mkdtemp(prefix="awino-upgrade-"))
    try:
        machine = Machine(folder, old, bump)
        for _ in range(updates):
            output = machine.awino("update")
            kept = ("NOTE", "KILO", "VERSION", "REFUSED", "HEALTH", "Traceback")
            print("\n".join(line[:170] for line in output.splitlines() if line.startswith(kept)))
            print("  --")
        found = machine.problems("99.0.0" if bump else VERSION)
        if bump and "could not finish" in output:
            found.append("the new version did not finish its own update")
        if bump and MARK not in (machine.project / ".kilo/agent/awino.md").read_text("utf-8"):
            found.append("the old code installed the old persona")
        return found + (ask_kilo(kilo, machine) if kilo and not found else [])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kilo", help="Kilo CLI to check the result with")
    parser.add_argument("--only", choices=["old", "next"])
    args = parser.parse_args()
    # Older releases could not hand over on Windows, so they get a second run.
    runs = {
        "old": ("v0.12-era machine to this version", "83b37ac", False, 2),
        "next": ("this version to the next release", "HEAD", True, 1),
    }
    failed = False
    for name, (title, old, bump, updates) in runs.items():
        if args.only not in (None, name):
            continue
        print(f"== {title}")
        start = sh("git", "rev-parse", old, cwd=REPO).strip()
        found = rehearse(start, bump, updates, args.kilo)
        print("\n".join(f"PROBLEM  {p}" for p in found) or "OK")
        failed |= bool(found)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
