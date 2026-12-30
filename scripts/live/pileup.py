"""Five requests in a row on one file: does the code pile up, and does it still work?

python3 scripts/live/pileup.py /tmp/pileup --arms old=/path/a,new=$PWD --reps 4
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CASES = json.loads(Path(__file__).with_name("pileup_cases.json").read_text(encoding="utf-8"))
GIT = ["git", "-c", "user.name=bench", "-c", "user.email=bench@example.invalid"]


def ask(project: Path, plugin: str, model: str, session: list[str], request: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AWINO", "CLAUDE_PROJECT"))}
    command = ["claude", "-p", request, *session, "--model", model, "--plugin-dir", plugin]
    command += ["--setting-sources", "project", "--strict-mcp-config"]
    command += ["--permission-mode", "acceptEdits", "--max-turns", "30", "--max-budget-usd", "1"]
    command += ["--allowedTools", "Read", "Edit", "Write", "Grep", "Glob", "Skill", "Bash"]
    subprocess.run(
        command, cwd=project, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=300
    )


def run(out: Path, case: dict, arm: str, plugin: str, model: str, rep: int) -> tuple[bool, int]:
    """Make the requests in one chat; return whether the result works and its length."""
    project = out / f"{case['name']}-{arm}-{rep}"
    for name, text in case["files"].items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run([*GIT, "init", "-q", "."], cwd=project, check=True)
    subprocess.run([*GIT, "add", "-A"], cwd=project, check=True)
    subprocess.run([*GIT, "commit", "-qm", "seed"], cwd=project, check=True)
    chat = str(uuid.uuid4())
    for number, request in enumerate(case["requests"]):
        ask(project, plugin, model, ["--resume" if number else "--session-id", chat], request)
    checked = subprocess.run(
        [sys.executable, "-c", case["check"]], cwd=project, capture_output=True
    )
    code = (project / case["file"]).read_text(encoding="utf-8")
    return checked.returncode == 0, sum(bool(line.strip()) for line in code.splitlines())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="an empty folder outside the repository")
    parser.add_argument("--arms", required=True, help="name=checkout,name=checkout")
    parser.add_argument("--reps", type=int, default=4)
    parser.add_argument("--model", default="haiku")
    args = parser.parse_args()
    arms = [arm.split("=", 1) for arm in args.arms.split(",")]
    with ThreadPoolExecutor(8) as pool:
        jobs = {
            (case["name"], arm): [
                pool.submit(run, args.out, case, arm, plugin, args.model, rep)
                for rep in range(args.reps)
            ]
            for case in CASES
            for arm, plugin in arms
        }
    for (name, arm), runs in jobs.items():
        results = [job.result() for job in runs]
        works = sum(ok for ok, _lines in results)
        lines = [count for _ok, count in results]
        print(f"{name:10} {arm:6} works {works}/{len(results)}  lines {lines}")


if __name__ == "__main__":
    main()
