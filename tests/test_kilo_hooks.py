"""Kilo gets real hooks, a persona it can start, and agents it accepts (0.13.0).

Every case here was first seen in the real Kilo CLI (7.11.3): the persona's
``model: inherit`` failed every chat with "Model not found: inherit/.", agents
with ``tools: Read, Grep`` were dropped, and skills were named with a prefix
that only exists in Claude Code."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from awino import harness
from awino.harness import Harness

ROOT = Path(__file__).resolve().parents[1]
CLAUDE_STYLE = (
    "---\nname: scout\ndescription: Looks\ntools: Read, Grep, Glob\nmodel: sonnet\n---\nBody\n"
)


def _fields(text: str) -> dict:
    return yaml.safe_load(text.split("---")[1])


def test_the_persona_names_only_things_kilo_has() -> None:
    text = harness._persona_for(Harness.KILO, ROOT / "agents" / "awino.md")
    assert "model" not in _fields(text)
    assert "awino:awino-" not in text and "`awino-debug`" in text
    assert "CLAUDE_PLUGIN_ROOT" not in text


def test_an_agent_in_claudes_format_is_converted() -> None:
    fixed = harness.kilo_agent_text(CLAUDE_STYLE)
    assert fixed is not None
    fields = _fields(fixed)
    assert fields["tools"] == {"*": False, "read": True, "grep": True, "glob": True}
    assert "model" not in fields
    assert fields["description"] == "Looks" and fixed.endswith("---\nBody\n")
    assert harness.kilo_agent_text(fixed) is None  # already right: left alone


@pytest.mark.parametrize(
    "text",
    [
        "no frontmatter\n",
        "---\ndescription: x\nmodel: anthropic/some-model\n---\nBody\n",
        "---\ndescription: x\ntools:\n  bash: false\n---\ntools: Read\n",
    ],
)
def test_agents_kilo_accepts_are_left_alone(text: str) -> None:
    assert harness.kilo_agent_text(text) is None


def test_repair_installs_hooks_and_converts_agents_with_a_backup(tmp_path: Path) -> None:
    agent = tmp_path / ".kilo" / "agent" / "scout.md"
    agent.parent.mkdir(parents=True)
    agent.write_text(CLAUDE_STYLE, encoding="utf-8", newline="\r\n")  # as saved on Windows
    assert any("without hooks" in p for p in harness.kilo_project_drift(ROOT, tmp_path))

    actions = harness.repair_kilo_project(ROOT, tmp_path)

    assert [a.outcome for a in actions if a.path == agent] == ["CONVERTED"]
    # Kilo scans agent/ dot folders and all: a backup there repeats the error.
    assert not (agent.parent / ".awino-backups").exists()
    backups = list((tmp_path / ".kilo" / ".awino-backups" / "agent").glob("*/scout.md"))
    assert str(backups[0]) in next(a.detail for a in actions if a.path == agent)
    assert len(backups) == 1 and "tools: Read, Grep, Glob" in backups[0].read_text(encoding="utf-8")
    plugin = (tmp_path / ".kilo" / "plugin" / "awino.js").read_text(encoding="utf-8")
    assert "__AWINO_HOME__" not in plugin and ROOT.as_posix() in plugin
    assert harness.kilo_project_drift(ROOT, tmp_path) == []


def test_backups_left_by_an_earlier_version_are_moved_out(tmp_path: Path) -> None:
    old = tmp_path / ".kilo" / "agent" / ".awino-backups" / "20261228T1" / "scout.md"
    old.parent.mkdir(parents=True)
    old.write_text(CLAUDE_STYLE, encoding="utf-8")
    harness.repair_kilo_project(ROOT, tmp_path)
    assert not old.exists()
    moved = tmp_path / ".kilo" / ".awino-backups" / "agent" / "20261228T1" / "scout.md"
    assert moved.read_text(encoding="utf-8") == CLAUDE_STYLE


def test_a_kilo_project_gets_copies_because_it_refuses_links(tmp_path: Path) -> None:
    """Real Kilo: "blocked file reference outside project config scope"."""
    target = harness.Target(Harness.KILO, tmp_path / ".kilo", "project")
    skill = target.skills_root / "awino-debug"
    skill.parent.mkdir(parents=True)
    try:
        skill.symlink_to(ROOT / "skills" / "awino-debug", target_is_directory=True)
    except OSError:
        pytest.skip("this machine cannot make links")
    assert any("links" in p for p in harness.kilo_project_drift(ROOT, tmp_path))

    harness.refresh_skills(ROOT, target)  # what `awino update` runs

    assert not skill.is_symlink() and (skill / "SKILL.md").is_file()
    assert (ROOT / "skills" / "awino-debug" / "SKILL.md").is_file()  # the source is untouched
    outcomes = {a.outcome for a in harness.install(ROOT, target) if a.path.parent == skill.parent}
    assert outcomes == {"SKIPPED"}
    assert not any(p.is_symlink() for p in target.skills_root.iterdir())


def test_update_refreshes_a_user_wide_setup_but_never_creates_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert harness.refresh_kilo_global(ROOT) == []
    assert not (tmp_path / ".config").exists()
    harness.install(ROOT, harness.Target(Harness.KILO, Harness.KILO.global_root, "global"))
    (Harness.KILO.global_root / "plugin" / "awino.js").write_text("old", encoding="utf-8")
    harness.refresh_kilo_global(ROOT)
    plugin = Harness.KILO.global_root / "plugin" / "awino.js"
    assert "chat.message" in plugin.read_text(encoding="utf-8")


DRIVER = """
import { Awino } from "./awino.mjs"
const project = process.argv[2]
const edit = { type: "tool", tool: "write", state: { status: "completed", input: { filePath: "a.py" } } }
const messages = [
  { info: { role: "user" }, parts: [{ type: "text", text: "add a retry" }] },
  { info: { role: "assistant", agent: "awino", providerID: "p", modelID: "m" }, parts: [edit, { type: "text", text: "Done." }] },
]
const sent = []
const client = { session: {
  get: async ({ path }) => ({ data: path.id === "child" ? { parentID: "s" } : {} }),
  messages: async () => ({ data: messages }),
  promptAsync: async (request) => sent.push(request),
} }
const hooks = await Awino({ client, directory: project })
const say = async (sessionID, text) => {
  const output = { parts: [{ id: "prt_1", type: "text", text }] }
  await hooks["chat.message"]({ sessionID }, output)
  return output.parts.slice(1).map((p) => p.text)
}
const idle = () => hooks.event({ event: { type: "session.idle", properties: { sessionID: "s" } } })
const child = await say("child", "look around")
const first = await say("s", "whats next \\u201chere\\u201d")
await idle()
await idle()
const once = sent.length
await say("s", "and again")
messages[1].info.error = { name: "MessageAbortedError" }
await idle()
const guard = async (tool, args) => {
  try {
    await hooks["tool.execute.before"]({ tool, sessionID: "child", callID: "c" }, { args })
    return "ok"
  } catch (error) {
    return error.message
  }
}
await say("s", "never touch settings.cfg")
const patch = "*** Begin Patch\\n*** Update File: app.py\\n*** Update File: settings.cfg\\n*** End Patch"
const guarded = [
  await guard("edit", { filePath: "app.py" }),
  await guard("read", { filePath: "settings.cfg" }),
  await guard("edit", { filePath: "settings.cfg" }),
  await guard("bash", { command: "rm settings.cfg" }),
  await guard("apply_patch", { patchText: patch }),
]
console.log(JSON.stringify({ guarded, child, first, once, stopped: sent.length, sent: sent[0] }))
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the plugin")
def test_the_plugin_runs_the_same_hooks(tmp_path: Path) -> None:
    project = tmp_path / "my project"  # a space, as in OneDrive folders
    (project / ".git").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "TODO.md").write_text("- [ ] fix the login\n", encoding="utf-8")
    plugin = harness._kilo_plugin(ROOT)
    assert plugin is not None
    (tmp_path / "awino.mjs").write_text(plugin, encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(DRIVER, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWINO")}
    env |= {"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
    result = subprocess.run(
        ["node", str(tmp_path / "driver.mjs"), str(project)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    seen = json.loads(result.stdout)
    assert seen["guarded"][:2] == ["ok", "ok"]
    assert all('"never touch settings.cfg"' in reply for reply in seen["guarded"][2:])
    assert seen["child"] == []  # a subagent's instructions are not the human talking
    (context,) = seen["first"]
    assert context.startswith("<awino>") and "[A.W.I.N.O. |" in context
    assert "fix the login" in context and "awino:awino-" not in context
    assert seen["once"] == 1  # sent back once, not in a loop
    assert "did not run the project's tests" in seen["sent"]["body"]["parts"][0]["text"]
    assert seen["sent"]["body"]["model"] == {"providerID": "p", "modelID": "m"}
    assert seen["stopped"] == 1  # the human pressed stop: leave it stopped


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run the plugin")
def test_a_patch_reaches_the_code_check_as_whole_blocks(tmp_path: Path) -> None:
    source = (ROOT / "hooks" / "kilo.js").read_text(encoding="utf-8")
    calls = source[source.index("const EDITS") : source.index("const GUARDED")]
    calls += source[
        source.index("function callsOf") : source.index("// What the agent did this turn")
    ]
    patch = "*** Begin Patch\n*** Update File: a.py\n@@\n one\n-old\n+new\n end\n*** End Patch"
    script = tmp_path / "patch.mjs"
    script.write_text(
        f"{calls}\nconsole.log(JSON.stringify(callsOf('apply_patch', {{patchText: {json.dumps(patch)}}})))",
        encoding="utf-8",
    )
    done = subprocess.run(["node", str(script)], capture_output=True, text=True, check=True)
    [call] = json.loads(done.stdout)
    assert call["input"]["file_path"] == "a.py"
    assert {"old_string": "one\nold\nend", "new_string": "one\nnew\nend"} in call["input"]["edits"]
