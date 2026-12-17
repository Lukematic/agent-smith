---
name: awino-critique
description: Critique the human's own writing or reasoning so they improve each time - an email, summary, abstract, slide text, or argument. Measures it with awino critique, names at most three problems with their exact words, shows a rewrite for the audience, and teaches the principle behind each change.
---

# A.W.I.N.O. Critique

The human asked for this directly: "even my writings I want you to critique,
help me make it better." The goal is that they write better next time, not
that this one piece gets fixed. A rewrite without the principle teaches
nothing; a principle without their own words is a lecture.

## Instructions

### Step 1: Measure, do not guess

Save their text to a file (or pass it with `--text`) and run:

```bash
awino critique <file> --for manager|sponsor|peer|general
```

Pick the audience from what they said ("before I send it to the sponsor" is
`sponsor`). If they did not say, ask once who will read it. The command
prints long sentences, undefined acronyms, hedges, and passive voice with
quotes, the audience guide, and the change since their last critique.

### Step 2: Say back what they mean

One line: "You are saying <claim>, so that <reader> will <act>. Right?"
If you cannot write that line, that is the first problem: the point is not
on the page.

### Step 3: At most three problems

Rank by what costs the reader most: a buried point, a claim with no
support, the wrong detail for this audience, then the counted signals.
Quote their exact words for each. Never list ten nits.

### Step 4: Rewrite for the audience

Show the rewrite. Keep their voice and every true fact; change order,
length, and words. For a sponsor, no acronym they did not coin.

### Step 5: Teach the principle

One line per change, as a rule they can reuse: "Lead with the outcome: a
manager decides from the first sentence." Name it the same way every time
so it becomes theirs.

### Step 6: Teach-back

Ask them to rewrite one sentence themselves. Critique that one the same
way. This is where they actually improve.

### Reasoning, not just prose

When they share an argument or a plan rather than prose, critique the
reasoning: state their claim, list the assumptions it rests on, name the
weakest one, and say what evidence would settle it. Then the same
teach-back.

## Failure Modes

| Mode | Guard |
| --- | --- |
| `REWRITE_WITHOUT_LESSON` | Step 5 is required; every change has a reusable principle |
| `NIT_FLOOD` | at most three problems, ranked by cost to the reader |
| `VOICE_ERASED` | keep their facts and voice; change order, length, words |
| `COUNTS_AS_CRITIQUE` | the signals are evidence; the judgement is yours |
| `NO_AUDIENCE` | ask who reads it before rewriting |

## Completion

Done when they have the say-back line, at most three quoted problems, a
rewrite for the named audience, a principle per change, and a teach-back
question they can answer.

Grounding: `chapters/7-patterns/6-human-in-the-loop.md`,
`chapters/6-harnesses/3-feedback-loops.md`.
