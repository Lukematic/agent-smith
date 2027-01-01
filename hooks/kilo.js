// A.W.I.N.O. hooks for Kilo. Installed by `awino install`; edits are replaced on update.
// Kilo has no hooks.json, so this plugin runs the same hook code Claude Code runs.
import { spawn } from "node:child_process"
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

const HOME = "__AWINO_HOME__"
const MARK = "<awino>"
const TIMEOUT_MS = 20000
const NEW_ENOUGH = "import sys; sys.exit(sys.version_info < (3, 11))"
const EDITS = { edit: "Edit", write: "Write", multiedit: "MultiEdit", bash: "Bash", question: "AskUserQuestion" }
const GUARDED = new Set(["Edit", "Write", "MultiEdit", "Bash"])

function run(command, args, input, cwd, env) {
  return new Promise((resolve) => {
    let out = ""
    const child = spawn(command, args, { cwd, env, windowsHide: true, stdio: ["pipe", "pipe", "ignore"] })
    const timer = setTimeout(() => child.kill(), TIMEOUT_MS)
    const finish = (code) => {
      clearTimeout(timer)
      resolve({ code, out })
    }
    child.on("error", () => finish(-1))
    child.on("close", finish)
    child.stdout.setEncoding("utf8")
    child.stdout.on("data", (chunk) => (out += chunk))
    child.stdin.on("error", () => {})
    child.stdin.end(input)
  })
}

let python
async function findPython(cwd) {
  if (python) return python
  const own = [join(HOME, ".venv", "Scripts", "python.exe"), join(HOME, ".venv", "bin", "python")]
  const candidates = [...own.filter(existsSync).map((p) => [p]), ["python3"], ["python"], ["py", "-3"]]
  for (const [command, ...args] of candidates) {
    const found = await run(command, [...args, "-c", NEW_ENOUGH], "", cwd, process.env)
    if (found.code === 0) return (python = [command, ...args])
  }
}

async function hook(event, payload, cwd) {
  const script = join(HOME, "bin", "awino_hook.py")
  if (!existsSync(script))
    return event !== "session-start" ? "" : "AWINO DEGRADED: its folder moved or was removed. Run: awino install --harness kilo --overwrite"
  const found = await findPython(cwd)
  if (!found)
    return event !== "session-start" ? "" : "AWINO DEGRADED: no Python 3.11 or newer was found, so its hooks cannot run."
  const env = { ...process.env, AWINO_PROJECT: cwd, PYTHONIOENCODING: "utf-8" }
  const [command, ...args] = found
  return (await run(command, [...args, script, event], JSON.stringify(payload), cwd, env)).out.trim()
}

function contextOf(reply) {
  try {
    const data = JSON.parse(reply)
    return [data.systemMessage, data.hookSpecificOutput?.additionalContext].filter(Boolean).join("\n")
  } catch {
    return reply
  }
}

// Kilo's tool call as the calls Claude Code's hooks know. A patch can touch several files.
function callsOf(tool, args) {
  const patched = String(args?.patchText ?? "").split(/^\*\*\* (?:Update|Add|Delete) File: /m).slice(1)
  if (patched.length)
    return patched.map((part) => {
      const [path, ...body] = part.split(/^\*\*\* /m)[0].split("\n")
      const side = (lines, skip) => lines.filter((l) => /^[ +-]/.test(l) && l[0] !== skip).map((l) => l.slice(1)).join("\n")
      const edits = body.join("\n").split(/^@@.*$/m).map((hunk) => hunk.split("\n"))
        .map((lines) => ({ old_string: side(lines, "+"), new_string: side(lines, "-") }))
      return { name: "Edit", input: { file_path: path.trim(), edits } }
    })
  return [{ name: EDITS[tool] ?? tool, input: { ...args, file_path: args?.filePath } }]
}

// What the agent did this turn, in the transcript shape the stop hook reads.
function transcriptOf(messages) {
  const human = (m) => m.info.role === "user" && m.parts.some((p) => p.type === "text" && !p.synthetic)
  const start = messages.findLastIndex(human)
  const lines = [{ type: "user", message: { role: "user", content: "turn" } }]
  for (const message of messages.slice(start + 1)) {
    if (message.info.role !== "assistant") continue
    const content = message.parts.flatMap((p) => {
      if (p.type === "text") return [{ type: "text", text: p.text }]
      if (p.type !== "tool" || p.state?.status !== "completed") return []
      return callsOf(p.tool, p.state.input).map((call) => ({ type: "tool_use", ...call }))
    })
    lines.push({ type: "assistant", message: { role: "assistant", content } })
  }
  return lines.map((line) => JSON.stringify(line)).join("\n")
}

export const Awino = async ({ client, directory }) => {
  const started = new Set()
  const sentBack = new Set()

  // A subagent's session has a parent; its messages come from an agent, not the human.
  const isChild = async (id) => Boolean((await client.session.get({ path: { id } })).data?.parentID)

  return {
    "chat.message": async ({ sessionID }, output) => {
      try {
        const typed = output.parts.filter((p) => p.type === "text" && !p.synthetic)
        const covered = output.parts.some((p) => p.synthetic && p.text?.startsWith(MARK))
        if (!typed.length || covered || (await isChild(sessionID))) return
        sentBack.delete(sessionID)
        const payload = { session_id: sessionID, prompt: typed.map((p) => p.text).join("\n") }
        const context = []
        if (!started.has(sessionID)) context.push(contextOf(await hook("session-start", payload, directory)))
        started.add(sessionID)
        context.push(contextOf(await hook("prompt", payload, directory)))
        const last = typed[typed.length - 1]
        // Claude Code prefixes plugin skills with "awino:"; in Kilo that name does not exist.
        const body = context.filter(Boolean).join("\n").replaceAll("awino:awino-", "awino-")
        if (!body) return
        const text = `${MARK}\n${body}\n</awino>`
        output.parts.push({ ...last, id: `${last.id}0`, text, synthetic: true })
      } catch {
        // A broken hook must never cost the human their message.
      }
    },
    "tool.execute.before": async ({ tool, sessionID }, { args }) => {
      let refusal
      try {
        for (const { name, input } of callsOf(tool, args)) {
          if (!GUARDED.has(name)) continue
          const payload = { session_id: sessionID, tool_name: name, tool_input: input }
          const reply = await hook("pre-tool", payload, directory)
          const verdict = reply.startsWith("{") ? JSON.parse(reply).hookSpecificOutput : undefined
          if (verdict?.permissionDecision === "deny") refusal ??= verdict.permissionDecisionReason
        }
      } catch {
        // A guard that failed to run must not stop the work.
      }
      if (refusal) throw new Error(`[awino] ${refusal}`) // Kilo hands this to the model
    },
    event: async ({ event }) => {
      if (event.type !== "session.idle") return
      const id = event.properties.sessionID
      let folder
      try {
        if (!started.has(id) || sentBack.has(id)) return
        const messages = (await client.session.messages({ path: { id } })).data ?? []
        const last = messages.findLast((m) => m.info.role === "assistant")
        if (!last || last.info.error) return // stopped by the human, or failed
        folder = mkdtempSync(join(tmpdir(), "awino-"))
        const transcript = join(folder, "turn.jsonl")
        writeFileSync(transcript, transcriptOf(messages))
        const reply = await hook("stop", { session_id: id, transcript_path: transcript }, directory)
        const verdict = reply.startsWith("{") ? JSON.parse(reply) : {}
        if (verdict.decision !== "block") return
        sentBack.add(id) // once per turn
        const { providerID, modelID, mode, agent } = last.info
        const parts = [{ type: "text", text: verdict.reason, synthetic: true }]
        await client.session.promptAsync({
          path: { id },
          body: { agent: agent ?? mode, model: { providerID, modelID }, parts },
        })
      } catch {
        // Same rule: never hold the session because a check failed.
      } finally {
        if (folder) rmSync(folder, { recursive: true, force: true })
      }
    },
  }
}
