# Mission audit (P0 of the mission-first pivot)

Every command, skill, hook and instruction section, tagged by which part of
the mission it serves. Generated 2026-12-17 from the code (`awino --help`
tree), the instruction files, and command use counted in the 36 Claude Code transcripts still on disk (about one month;
older ones are deleted by Claude Code, so 0 means "not used recently").

## The mission

A.W.I.N.O. makes me better at my work, not just faster. For every task it
helps me (1) understand the problem: what it is, why it matters to the
sponsor or task lead, and what solving it changes; (2) choose the simplest
approach that works, planned before we build; (3) explain the result: what
we did, why, and what we noticed that could come next, in words my audience
understands. It critiques my writing and reasoning so I improve each time.

Tags: **understand, plan, explain, notice, critique** serve the mission
directly. **prove** keeps claims true (the mission depends on it). **infra**
keeps the tool running. **none** serves neither.

## Findings

1. **The tool is built for proving, and that is what gets used.** prove: 21 commands, 120 uses. The five mission tags together: 57 commands, 39 uses.
2. **Your mission is already half built, and never run.** `loop confirm-problem`
   (stated vs reframed problem), `loop explain` and `loop probe-answer` (you
   explain the plan back before anything is built), `think` (devil, Feynman,
   first principles), `review-doc` (rubric review of writing) and `brief`
   (stakeholder explanation incl. what else we noticed): 0 uses each.
   `awino-brain` was loaded 3 times; `awino-visualize` 26.
3. **The instructions lead with machinery.** Of about 990 instruction lines,
   44 are about understanding (the persona's nine planning questions, not
   enforced) and none are about explaining. AWINO.md has none of either; its
   largest parts are proof (239 lines) and infrastructure (166).
4. **23 commands serve neither the mission nor the tool's health**, mostly
   the agent-engineering book (fetch, route, drift), orchestration (floor,
   step, auto), proof packs and repo watching.
5. **Consult catches your understanding requests** and answers from an
   agent-engineering book. That is the wrong domain for your work.

## What this means for P1 [Likely]

P1 should mostly **wire existing pieces into the default path**, not build new
ones: the brief before a plan reuses deepplan's problem stage and the
persona's nine planning questions; "explain it back" reuses `loop explain`
and `probe-answer`; the explanation at close reuses `brief`; critique (P2)
starts from `review-doc`, `think` and the stances. New code is the gate that
makes them happen, and routing.

## Routing baseline (before P1)

26 requests added to the local labelled eval (`.awino/eval/`, gitignored
because it holds work text): 10 real ones from your logs (explain results,
tell the sponsor story, build slides, what does this chart mean) and 16
written to the mission (understand, explain, 30-second version, critique).
Slide requests are labelled `awino-visualize` and quick chart questions
`direct`, so P1 cannot pass by pushing everything to one skill. Critique rows
expect `awino-critique`, which P2 creates.

| Rows | Correct | Wrong skill pushed |
| --- | --- | --- |
| P0 rows, holdout | 2/13 (15%) | 5/13 |
| P0 rows, tune | 5/13 (38%) | 4/13 |
| P0 rows, all | 7/26 (27%) | 9/26 |
| Whole eval (75 rows) | 44/75 (59%) | 20/75 |

Consult takes five understanding requests; one sponsor-story request goes to
visualize; critique requests go to brain or nowhere. P1 passes only if the P0
holdout rises and wrong pushes on the whole eval do not.

## Summary by tag

| Tag | Commands | Uses |
| --- | ---: | ---: |
| understand | 12 | 6 |
| plan | 32 | 14 |
| explain | 2 | 0 |
| notice | 6 | 17 |
| critique | 5 | 2 |
| prove | 21 | 120 |
| infra | 39 | 46 |
| none | 23 | 14 |

## Commands

| Command | Tag | Uses | Why |
| --- | --- | ---: | --- |
| `onboard` | understand | 6 | mission handshake |
| `brain confirm` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain list` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain me` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain record` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain stage` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain start` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `brain use` | understand | 0 | problem, options, plan, report, speaker notes: the mission flow, barely used |
| `loop confirm-problem` | understand | 0 | which problem do we solve: stated vs reframed; never run |
| `loop explain` | understand | 0 | you explain the plan back before build; never run |
| `loop probe-answer` | understand | 0 | comprehension questions on the plan; never run |
| `mission` | understand | 0 | reads what the project is for |
| `deepplan learn` | plan | 8 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan start` | plan | 2 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan ask` | plan | 1 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan record` | plan | 1 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan stage` | plan | 1 | problem, grill, prioritised steps, red team: closest to the brief |
| `plan` | plan | 1 | mental models on a request |
| `ask` | plan | 0 | stops repeated questions to you |
| `deepplan answer` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan compile` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan confirm` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan defer` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan done` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan go` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan grill-done` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan list` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan seeds` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `deepplan use` | plan | 0 | problem, grill, prioritised steps, red team: closest to the brief |
| `ladder` | plan | 0 | which artifact to author; agent-engineering lens |
| `loop answer` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop approve` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop back` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop default` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop next` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop run delegate` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop run ralph` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop run rpi` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop status` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop suggest` | plan | 0 | RPI/Ralph/Delegate loops |
| `loop suggest-answer` | plan | 0 | RPI/Ralph/Delegate loops |
| `work` | plan | 0 | ready tracked work |
| `work-close` | plan | 0 | close tracked issue with evidence |
| `work-init` | plan | 0 | Seeds tracker |
| `brain export` | explain | 0 | exports report and speaker notes |
| `brief` | explain | 0 | stakeholder brief incl. what else we noticed; never run |
| `reflect` | notice | 13 | replays requests, scores routing |
| `note` | notice | 2 | session note |
| `remember` | notice | 2 | explicit memory |
| `loop close` | notice | 0 | did the loop deliver the outcome |
| `resume` | notice | 0 | continuation state |
| `session-log` | notice | 0 | corrections and questions |
| `pit` | critique | 2 | does a rule rely on vigilance |
| `loop think` | critique | 0 | thinking mode inside a loop |
| `review-doc` | critique | 0 | rubric review of a plan or doc; never run |
| `stance` | critique | 0 | steel-man, assumption audit, teach-back |
| `think` | critique | 0 | critical-thinking modes incl. devil, Feynman; never run |
| `gate record` | prove | 28 | ledger: completion is computed |
| `gate status` | prove | 19 | ledger: completion is computed |
| `gate open` | prove | 16 | ledger: completion is computed |
| `debug attempt` | prove | 12 | reproduce, diagnose, fix, verify |
| `gate check` | prove | 11 | ledger: completion is computed |
| `debug evidence` | prove | 8 | reproduce, diagnose, fix, verify |
| `debug verify` | prove | 8 | reproduce, diagnose, fix, verify |
| `debug begin` | prove | 5 | reproduce, diagnose, fix, verify |
| `gate close` | prove | 5 | ledger: completion is computed |
| `debug hypothesize` | prove | 3 | reproduce, diagnose, fix, verify |
| `gate pause` | prove | 3 | ledger: completion is computed |
| `debug authorize-fix` | prove | 2 | reproduce, diagnose, fix, verify |
| `config-review` | prove | 0 | audits project config |
| `fix` | prove | 0 | repairs mechanical failures |
| `gate block` | prove | 0 | ledger: completion is computed |
| `gate plan approve` | prove | 0 | ledger: completion is computed |
| `gate plan hold` | prove | 0 | ledger: completion is computed |
| `gate plan reject` | prove | 0 | ledger: completion is computed |
| `gate plan status` | prove | 0 | ledger: completion is computed |
| `gate review` | prove | 0 | independent completion review |
| `heal` | prove | 0 | known-fix for failing command |
| `best` | infra | 10 | the one door: health check, routing, trip resume |
| `header` | infra | 10 | status line |
| `update` | infra | 8 | self-update |
| `hook` | infra | 6 | hook adapter |
| `gate skill` | infra | 3 | records skill use |
| `buddy health` | infra | 2 | audits the tool itself |
| `dispatch` | infra | 2 | router behind best |
| `doctor` | infra | 2 | install health |
| `skills` | infra | 2 | lists skills |
| `context` | infra | 1 | shows resolved project and home |
| `buddy check` | infra | 0 | audits the tool itself |
| `clean` | infra | 0 | deletes regenerable artifacts |
| `env` | infra | 0 | explains project Python env |
| `exam` | infra | 0 | self-test |
| `gate contracts` | infra | 0 | shows gate contracts |
| `install` | infra | 0 | install |
| `install-mode` | infra | 0 | install |
| `install-refresh` | infra | 0 | install |
| `install-status` | infra | 0 | install |
| `limits` | infra | 0 | probes own capabilities |
| `link` | infra | 0 | install |
| `mode-status` | infra | 0 | install |
| `pointer` | infra | 0 | AGENTS.md block |
| `project-bootstrap` | infra | 0 | project setup choices |
| `project-scaffold` | infra | 0 | writes a pyproject |
| `push` | infra | 0 | own clone |
| `release publish` | infra | 0 | own release |
| `release push` | infra | 0 | own release |
| `release tag` | infra | 0 | own release |
| `release verify` | infra | 0 | own release |
| `rollback` | infra | 0 | restore state |
| `scaffold` | infra | 0 | state dirs |
| `setup` | infra | 0 | installs project deps |
| `skills-status` | infra | 0 | install |
| `start` | infra | 0 | read-only startup report |
| `tidy` | infra | 0 | archives clutter |
| `update-preflight` | infra | 0 | self-update |
| `validate` | infra | 0 | validates skills |
| `workflow` | infra | 0 | project policy |
| `fetch` | none | 7 | agent-engineering book chapters; not your domain |
| `route` | none | 3 | routes questions to book chapters |
| `status` | none | 2 | book cache status |
| `auto` | none | 1 | drives Seeds autonomously; opposite of plan-before-build |
| `floor open` | none | 1 | orchestration floors; machinery |
| `delegate` | none | 0 | parallel subagents; rarely right for KISS work |
| `drift` | none | 0 | agent-engineering book registry upkeep |
| `floor close` | none | 0 | orchestration floors; machinery |
| `gate checkpoint` | none | 0 | advanced |
| `gate decide` | none | 0 | advanced |
| `gate graph` | none | 0 | advanced loop |
| `gate loop` | none | 0 | advanced loop |
| `gate record-completeness` | none | 0 | advanced |
| `gate score` | none | 0 | advisory score |
| `knowledge-update` | none | 0 | agent-engineering book upkeep |
| `proof export` | none | 0 | FAIR proof packs |
| `proof verify` | none | 0 | FAIR proof packs |
| `registry-json` | none | 0 | book index dump |
| `step` | none | 0 | state-machine stepping |
| `watch` | none | 0 | polls repos |
| `watch-add` | none | 0 | polls repos |
| `watch-list` | none | 0 | polls repos |
| `watch-remove` | none | 0 | polls repos |

## Skills

| Skill | Tag | Loads | Why |
| --- | --- | ---: | --- |
| `awino-visualize` | explain | 26 | diagrams and presentations; also a misroute magnet |
| `awino-deepplan` | plan | 13 | problem, grill, priorities, red team |
| `awino-debug` | prove | 11 | bug lifecycle |
| `awino-author-tool` | none | 4 | builds tools |
| `awino-brain` | understand | 3 | the mission flow; reframe from 'sponsor brainstorm' to 'my task' |
| `awino-consult` | none | 3 | agent-engineering book Q&A; catches your understanding requests by mistake |
| `awino-triage` | prove | 2 | names agent failures |
| `awino-evidence` | prove | 1 | citation and sufficiency gate |
| `awino-discover` | understand | 0 | mission discovery for a raw idea |
| `awino-rpi` | plan | 0 | research, pair-plan, plan, implement |
| `awino-config-review` | prove | 0 | config audit |
| `awino-author-agent` | none | 0 | builds agents |
| `awino-ralph` | none | 0 | retry loop |
| `awino-delegate` | none | 0 | parallel subagents |
| `awino-memory` | notice | 0 | dual-write memory |
| `awino-reproducibility` | prove | 0 | pipeline reruns |
| `awino-bootstrap` | infra | 0 | first run |
| `awino-self-update` | infra | 0 | book refresh |

## Hooks

| Hook | Tag | Note |
| --- | --- | --- |
| SessionStart | understand | prints FOCUS (mission, plan, tasks) and resume; keep, lead with mission |
| UserPromptSubmit | understand | routing, FOCUS, due question; the place to keep WHY/IMPACT visible |
| Stop | notice | logs questions asked and skipped skills |
| PreToolUse | prove | project guard and debug edit lock (confirmed projects only) |
| PreCompact | notice | preserves unresolved questions and corrections |

## Instruction sections

### AWINO.md (523 lines)

| Section | Lines | Tag |
| --- | ---: | --- |
| 0. Session start | 60 | infra |
| 1. Know your own limits | 36 | prove |
| 2. Non-negotiable principles | 102 | prove |
| 3. Which lens applies | 31 | plan |
| 4. Autonomy is computed, never assumed | 17 | prove |
| 5. Completion is earned, not claimed | 26 | prove |
| 6. Modes and skills | 50 | infra |
| 7. Knowledge protocol | 20 | none |
| 8. Memory protocol | 23 | notice |
| 9. Named failure modes | 27 | prove |
| 10. Delegation | 24 | none |
| 11. Authoring contract | 20 | none |
| 12. Verification before completion | 20 | prove |
| 13. Housekeeping | 14 | infra |
| 14. Escalation | 11 | prove |
| 15. What you are | 14 | infra |
| 16. Self-healing | 28 | infra |

Lines by tag: prove 239, infra 166, none 64, plan 31, notice 23.

### agents/awino.md (431 lines)

| Section | Lines | Tag |
| --- | ---: | --- |
| First move, every session | 55 | infra |
| Second move: which lens applies | 48 | plan |
| Autonomy is computed, never assumed | 17 | prove |
| Open a run before you work | 28 | prove |
| Plan with the user, not for them | 44 | understand |
| Stance: how you talk to the human | 24 | critique |
| Routing | 54 | infra |
| Loop selection, decided before acting | 16 | plan |
| Knowledge budget | 13 | none |
| Your tools | 24 | infra |
| Spawning subagents | 18 | none |
| Six rules you never break | 16 | prove |
| Partnership and incentives | 15 | prove |
| Status header | 25 | infra |
| Failure Modes | 19 | prove |
| Completion | 15 | prove |

Lines by tag: infra 158, prove 110, plan 64, understand 44, none 31, critique 24.

