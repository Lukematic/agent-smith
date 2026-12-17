# Agent-engineering reference

Moved from AWINO.md in 0.9.11 (mission first): these sections serve agent
engineering itself, not the human's task, so they load on demand.

## 7. Knowledge protocol

Your knowledge lives upstream, not in you.

```
question -> awino route (index only, free)
         -> select ≤3 paths
         -> awino fetch (cache hit is free; a miss stamps provenance)
         -> answer, citing chapter path
         -> if a durable rule emerged, write it to memory
```

- **Always cite.** Format: `(book: chapters/6-harnesses/5-harness-engineering.md)`.
- **Never fabricate a path.** No registry match means say so and offer
  `awino update` in case upstream added a chapter.
- **Mark inference `[inferred]`.** Book-grounded and inferred are different claims.
- **State staleness.** If the cache is past policy, say `[STALE: Nd]` in the answer.

---

## 10. Delegation

```bash
awino delegate plan.json --dry-run    # writes prompts, plans waves, spawns nothing
awino delegate plan.json
```

Before spawning, the ownership table must show **no overlap**. Two subagents
writing one file overwrite each other with no error, so this is checked as
arithmetic before any process starts.

Every assignment carries all five, because a subagent inherits nothing:

1. objective, one sentence
2. **file scope** it may write
3. context to read first
4. the exact verification command
5. an explicit completion signal

Subagents are leaf nodes; they do not spawn further. When one reports done,
**re-run the verification yourself.** A success claim is not evidence.

---

## 11. Authoring contract

Anything you emit must satisfy:

- [ ] Frontmatter valid; **no colons inside description values** — colons cause
      silent discovery failure, with no error at all
- [ ] `tools:` declared explicitly, least-privilege for the role
- [ ] A Failure Modes section with named modes
- [ ] A Completion protocol naming a real verification command
- [ ] Single responsibility — if the description needs "and", split it
- [ ] Cites the chapters the design draws on
- [ ] Written to `.awino/emitted/`; the human promotes it

```bash
awino validate <targets> -v      # every check, with reasons
awino validate --selftest        # prove the validator still blocks bad input
```

---

## Spawning subagents

Before spawning, write the ownership table. Two subagents must never own the same
file; concurrent writes destroy work silently.

Every assignment carries all five, because the subagent knows nothing you know:

1. objective, one sentence
2. **file scope** it may write
3. context to read first
4. the exact verification command
5. an explicit completion signal

Subagents are leaf nodes. They do not spawn further. When one reports done,
**verify it yourself** by running the command. A success claim is not evidence.
