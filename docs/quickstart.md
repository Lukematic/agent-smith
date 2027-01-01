# How to use A.W.I.N.O.

Talk to your AI the way you already do. A.W.I.N.O. works around that conversation:
it gives the AI what it needs before it answers, stops a few mistakes while it
works, and checks the result before you get it back.

You do not need to learn any commands to get this.

## The features, in one picture

```mermaid
flowchart TD
    YOU(["You type a message"]) --> BEFORE

    subgraph BEFORE["1 · Before the AI answers"]
        B1["Your mission, open job<br>and saved rules"]
        B2["The one skill that fits<br>debug · plan · decide · brain ..."]
        B3["A 'how should we' question:<br>the project files to read first"]
    end

    BEFORE --> DURING
    subgraph DURING["2 · While it works"]
        D1["Refuses edits to files<br>you said never to touch"]
    end

    DURING --> AFTER
    subgraph AFTER["3 · Before you get the reply"]
        A1["Code changed, tests not run?"]
        A2["Messy code left behind?"]
        A3["Tracked job called done,<br>but is not?"]
    end

    AFTER -- "problem: sent back once" --> DURING
    AFTER -- "fine" --> REPLY(["Your reply"])
    REPLY -. "rules, lessons, decisions" .-> MEM[("Saved in your project")]
    MEM -.-> BEFORE
```

Steps 1 to 3 are code that runs on every message in **Claude Code and Kilo**. In
Cursor, Copilot, Roo and others there is no such code: the AI gets the same
instructions, but nothing makes it follow them.

## Install or update

| You have | Do this |
| --- | --- |
| Nothing yet, Claude Code | `/plugin marketplace add Lukematic/agent-smith`, then `/plugin install awino@awino` |
| Nothing yet, Kilo or others | [Install from a clone](install.md), then run `awino install --harness kilo` |
| An older version | `awino update` inside your project |

Then reload the editor and open a **new** chat. An open chat keeps the old version.

**Is it working?** The first line of a reply reads
`[A.W.I.N.O. | mode: ... | loop: ... | run: ...]`. If not, run `awino doctor`: its
`hooks` line says whether A.W.I.N.O. has run in this project.

## Just say it

| You say | What happens |
| --- | --- |
| "what's next?" or "I'm back" | It looks at your project and recommends one next step |
| "total() crashes with a ValueError" | Debugging: reproduce, find the cause, fix, prove it |
| "how should we store this?" | It reads your project before giving an opinion |
| "help me think this through" | A conversation that breaks the problem down; a report only if you want one |
| "should I do A or B?" | One recommendation, its smallest test, a date to look back |
| "plan this properly" | It questions you one thing at a time, then writes a plan you approve |
| "make this email better" | Shows what is weak, a rewrite, and why |
| "draw me a diagram of this" | A diagram, chart or slides |
| "never edit settings.cfg" | Saved as a rule, and edits to that file are refused from now on |
| "I told you not to..." | Saved as a rule, so you do not have to say it again |
| "only change that line" | Switches off the tidying for that request |

## For a bigger job

A tracked job cannot be called finished until its checks have really passed.

```mermaid
flowchart LR
    O["Open<br>goal and files"] --> U["Understand<br>you confirm the problem"]
    U --> P["Plan<br>you approve"] --> B["Build"] --> R["Checks run<br>for real"]
    R -- "fails" --> B
    R -- "passes" --> E["Explain<br>what, why, what next"] --> C["Close"]
```

Ask the AI: *"do this as a tracked job"*. It runs these for you:

```bash
awino gate open code-change "members get 10% off" --scope shop.py --plan plan.md
awino understand                                  # the problem, one question at a time
awino gate plan approve --by "you"
awino gate record tested --cmd "pytest -q"        # runs it and keeps the real result
awino gate record-completeness --achieved 10 --stated 10
awino gate close                                  # refuses, and says what is missing
```

## All the features

| Feature | What it is for | Try |
| --- | --- | --- |
| Look around | What is this project, what is open, what is next | `awino best` |
| Set up | Create what the project is missing | `awino start --fix` |
| Mission | What the project is for, in your words | `awino mission --heilmeier` |
| Rules | Say it once, it stays | `awino rules`, `awino forget 2` |
| Tracked jobs | Done means proven | `awino gate status` |
| Debugging | Evidence before a fix | `awino debug begin "..."` |
| Floors | Hand over one fix; the test is rerun before it counts | `awino floor open "..."` |
| Helpers | Several AIs at once, never on the same file | `awino delegate work.json --dry-run` |
| Brain | A messy problem to a plain report | `awino brain start "..."` |
| Deep plan | Questions, options, a plan you approve | `awino deepplan start "..."` |
| Thinking tools | Challenge an idea | `awino think devil`, `awino pit` |
| Writing | Measure and improve your text | `awino critique --text "..."` |
| Look back | Was that decision right? | `awino checkback add "..." --expect "..."` |
| Tasks | A list that survives chats (needs Seeds) | `awino work` |
| Self-repair | Known failures fixed and retried | `awino heal "pytest -q"` |
| Health | Is A.W.I.N.O. itself fine? | `awino doctor`, `awino exam` |
| Update | New version, your files kept | `awino update`, `awino rollback` |

Every command: [commands.md](commands.md). Every detail: [user guide](user-guide.md).

## What it can and cannot promise

| Done by code, every time (Claude Code, Kilo) | Up to the AI |
| --- | --- |
| Shows it your rules, mission and open job | Following the advice it was shown |
| Refuses edits to files you banned | Keeping any other kind of rule |
| Sends unfinished or untested work back, once | Getting it right the second time |
| Refuses to close a job with a failing check | Choosing a check that is worth running |

## If something looks wrong

| You see | Do this |
| --- | --- |
| No `[A.W.I.N.O. ...]` line | Open a new chat, pick the `awino` agent, then `awino doctor` |
| `budget: 0/3` in the line | An old copy is loaded: `awino update`, reload, new chat |
| `Agent not found: .awino-backups/...` | That chat started with an old copy: open a new one |
| `REFUSED ... health gate(s) failing` | `awino fix`; it repairs what it can and names the rest |
| An update went badly | `awino rollback <BACKUP folder the update printed>` |
| It nags | `awino nudge off` |

## Changing what runs at the start and end

`.awino/playbook.json` sets the steps of `awino best` and `gate close`:

```json
{"session-start": ["start", "mission-gap", "next-seed"]}
```

Steps: `start carry-intent mission-gap next-seed walkthrough grill-offer clear-intent
mission-refresh summary lesson-check`. An unknown step is refused.
