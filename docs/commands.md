# Command reference

Lists the live `--help` output. Curated prose lives in `user-guide.md`.

129 registered command(s).

| Command | Purpose |
| --- | --- |
| `awino ask` | Check a planning question against this... |
| `awino auto` | Drive ready Seeds through dispatch floors... |
| `awino best` | The one door. |
| `awino brain confirm` | Record the human's answer at a checkpoint. |
| `awino brain export` | Copy report.md and speaker-notes.md... |
| `awino brain list` | Every Brain session in this project. |
| `awino brain me` | Show the private profile (background,... |
| `awino brain record` | Check a stage's Markdown and store it in... |
| `awino brain stage` | Print a stage's prompt: the structure the... |
| `awino brain start` | Start a session. |
| `awino brain use` | Switch the active session. |
| `awino checkback add` | Save a decision or change, with the day to... |
| `awino checkback close` | Record how it turned out. |
| `awino checkback list` | Show open check-backs, past verdicts and... |
| `awino clean` | Delete disposable artifacts from... |
| `awino config-review` | Audit project configuration for drift,... |
| `awino context` | Show what A.W.I.N.O. |
| `awino critique` | Measure a piece of the human's writing and... |
| `awino debug attempt` | (no help text -- describe this command) [DRAFT] |
| `awino debug authorize-fix` | (no help text -- describe this command) [DRAFT] |
| `awino debug begin` | Open a bugfix run in the reproduce phase. |
| `awino debug evidence` | (no help text -- describe this command) [DRAFT] |
| `awino debug hypothesize` | (no help text -- describe this command) [DRAFT] |
| `awino debug verify` | (no help text -- describe this command) [DRAFT] |
| `awino deepplan answer` | Record the human's answer to the open... |
| `awino deepplan ask` | Ask the human one question, with your... |
| `awino deepplan compile` | Write plan.md in the format the harness... |
| `awino deepplan confirm` | Record the human's answer at a checkpoint. |
| `awino deepplan defer` | Park the open question with a reason the... |
| `awino deepplan done` | Verify a phase: run its success command as... |
| `awino deepplan go` | Open a gated run bound to the approved... |
| `awino deepplan grill-done` | Finish the grill: no blocking question may... |
| `awino deepplan learn` | Record something the code answered, so the... |
| `awino deepplan list` | Every Deep Plan session in this project. |
| `awino deepplan record` | Check a stage's Markdown and store it in... |
| `awino deepplan seeds` | Track the plan in Seeds: an epic, one seed... |
| `awino deepplan stage` | Print a stage's prompt: the structure the... |
| `awino deepplan start` | Start a Deep Plan session in thoughts/plans/. |
| `awino deepplan use` | Switch the active session. |
| `awino delegate` | Spawn scoped subagents, refusing any plan... |
| `awino dispatch` | Match a plain-language request to a skill,... |
| `awino doctor` | Check A.W.I.N.O.'s own installation health. |
| `awino drift` | Diff the local registry against upstream... |
| `awino env` | Explain the target project's Python... |
| `awino exam` | Put A.W.I.N.O. |
| `awino explain record` | Check the explanation, print it for the... |
| `awino fetch` | Fetch one knowledge file into the cache... |
| `awino fix` | Repair what is mechanically fixable in... |
| `awino floor close` | Independently verify the pending floor's... |
| `awino floor open` | Route the request and write a floor prompt... |
| `awino forget` | Drop one standing rule. |
| `awino gate block` | Mark a run BLOCKED. |
| `awino gate check` | Run the independent checks that do not... |
| `awino gate checkpoint` | Persist resumable continuation state for a... |
| `awino gate close` | Attempt to close a run. |
| `awino gate contracts` | Show which gates each task class requires. |
| `awino gate decide` | Resolve the current checkpoint decision. |
| `awino gate graph` | Run the bounded independent... |
| `awino gate loop` | Automatically re-invoke --cmd until it... |
| `awino gate open` | Open a run and print the gates it must... |
| `awino gate pause` | Explicitly pause a run. |
| `awino gate plan approve` | Approve the exact current plan bytes and... |
| `awino gate plan hold` | Hold a plan until its concerns are resolved. |
| `awino gate plan reject` | Reject the current plan. |
| `awino gate plan status` | Show whether the current plan approval... |
| `awino gate record` | Execute a command and record its real exit... |
| `awino gate record-completeness` | Record achieved-vs-stated counts. |
| `awino gate review` | Independent completion review, run before... |
| `awino gate score` | Print an advisory score computed only from... |
| `awino gate skill` | Validate and persist truthful skill... |
| `awino gate status` | Show gate progress for a run without... |
| `awino header` | Print the canonical A.W.I.N.O. |
| `awino heal` | Diagnose a failing command, apply a known... |
| `awino hook` | Run one host hook and print its single reply. |
| `awino install` | Install the persona and skills into every... |
| `awino install-mode` | Install A.W.I.N.O. |
| `awino install-refresh` | Repair drifted installer-owned skill copies. |
| `awino install-status` | Show where A.W.I.N.O. |
| `awino knowledge-update` | Refresh stale knowledge cache entries and... |
| `awino ladder` | Show the leverage ladder, which decides... |
| `awino limits` | Report what A.W.I.N.O. |
| `awino link` | Symlink this repo as a global agent plugin... |
| `awino mission` | Read what the project is for, from its own... |
| `awino mode-status` | Show where the A.W.I.N.O. |
| `awino note` | Record one session-scoped... |
| `awino nudge` | Turn the hints that take the lead on or... |
| `awino onboard` | Run the mission-first project handshake. |
| `awino pit` | Check whether a design relies on someone... |
| `awino plan` | Apply the mental models to a request and... |
| `awino pointer` | Print the AGENTS.md block that makes... |
| `awino project-bootstrap` | Inspect project setup, or explicitly... |
| `awino project-scaffold` | Write a fresh, generic pyproject.toml and... |
| `awino push` | Push A.W.I.N.O.'s own clone, refusing when... |
| `awino reflect` | Replay logged requests through the router... |
| `awino registry-json` | Dump the registry index as JSON for... |
| `awino release publish` | Publish the artifact. |
| `awino release push` | Push the artifact. |
| `awino release tag` | Tag the artifact. |
| `awino release verify` | Verify the artifact: manifest accuracy,... |
| `awino remember` | Persist an explicit user memory in this... |
| `awino resume` | Show the active run's durable continuation... |
| `awino review-doc` | Second-pass rubric review of a spec or... |
| `awino rollback` | Restore user-owned project and harness... |
| `awino route` | Show which chapters a question routes to,... |
| `awino rules` | List the standing rules shown to the agent on every message. |
| `awino scaffold` | Create any missing directories A.W.I.N.O. |
| `awino session-log` | Show this session's recorded corrections... |
| `awino setup` | Install the project's dependencies using... |
| `awino skills` | List canonical skills with purpose and... |
| `awino skills-status` | Show whether each installed skill copy... |
| `awino stance` | Show, set, or detect the conversational... |
| `awino start` | One command producing the full startup... |
| `awino status` | Show cache age, size, and binding lesson... |
| `awino step` | Advance the machine by exactly one node. |
| `awino think` | Run a critical-thinking mode: the... |
| `awino tidy` | Find clutter in A.W.I.N.O.'s own... |
| `awino understand confirm` | Record the human's confirmation of the... |
| `awino understand waive` | Skip the brief for this run ("no... |
| `awino update` | Update A.W.I.N.O. |
| `awino update-preflight` | Snapshot user state and safely... |
| `awino validate` | Validate authored skills and agents. |
| `awino watch` | Poll every configured and watchlisted... |
| `awino watch-add` | Add a repo to the watchlist. |
| `awino watch-list` | Show every source and watchlisted repo... |
| `awino watch-remove` | Remove a repo from the watchlist. |
| `awino work` | Show tracked work that is ready to start,... |
| `awino work-close` | Close a tracked issue using gate evidence... |
| `awino work-init` | Offer to initialize a seeds tracker, then... |
| `awino workflow` | Configure mechanically enforced project... |

Rows marked [DRAFT] need a human: the command has no help text, so
nothing honest could be written for it.
