---
name: awino-decide
description: Help the human make a decision they can live with. Use when they are torn between options, ask should I or should we, weigh pros and cons, or face a step that is hard to undo. A short conversation using first principles, inversion, second-order effects; ends with one recommendation, its smallest test, a date to look back. Not for quick factual questions.
---

# A.W.I.N.O. Decide

The human leaves with one call, the reason for it, and a way to find out if it
was wrong. Not a list of considerations.

## Match the effort to the stakes

- **Easy to undo:** give your call and the main reason in two or three sentences. Stop there.
- **Hard to undo, or costly:** do the steps below, in chat, in plain words. One
  short paragraph each. Name the thinking only if they ask.

## Steps

1. **What is the real choice?** Say it back in one line. If the options hide a
   better question, or doing nothing is a real option, say so now. For "build or
   replace", fixing or extending what exists is always one of the options.
2. **What do we actually know?** Facts on one side, assumptions on the other. Name
   the one assumption the whole thing rests on.
3. **What would guarantee this fails?** Turn it upside down: list what would make it
   go wrong for certain, then check which of those is already true.
4. **And then what?** If it works, what happens next, who reacts, and what does that
   cause? Look for the good first result with the bad second one.
5. **Make the call.** One recommendation, the main reason, and what would change
   your mind. If you need one fact from them first, ask that one question instead.
6. **Smallest test.** The cheapest thing they can do this week that would show the
   call is wrong.

They decide, not you. If they choose differently, help them do it well.

## Save it so it teaches

When they have decided and it matters, save it in their words:

```bash
awino checkback add "<what they decided>" --expect "<what they should see>" --in 2w
```

A.W.I.N.O. brings it up on the day. `awino checkback list` shows how often their
calls came out as expected. If the command does not work, say it was not saved.

For a written record of one step: `awino think first-principles`,
`awino think inversion`, `awino think second-order`, `awino think premortem`.

## Failure Modes

| Failure | What it looks like | Fix |
| --- | --- | --- |
| Fence-sitting | "It depends on your priorities" | Make the call; say what would change it |
| Heavy process | Six headings for a choice they can undo tomorrow | Two sentences |
| Agreeing | The analysis lands on what they already wanted | Do step 3 before step 5, honestly |
| Invented facts | Numbers nobody measured | Mark it as a guess, or make it the test |
| Deciding for them | Acting on the call before they accept it | Their yes comes first |

Grounding: chapters/7-patterns/6-human-in-the-loop.md,
chapters/9-mental-models/6-design-as-bottleneck.md.

## Completion

Complete when they have stated their decision, or know the one fact they need
first. For a decision that is hard to undo, `awino checkback add` printed `SAVED`,
or they said they do not want it saved.
