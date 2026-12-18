---
name: grill-me
description: "Systematic pre-kick-off interrogation. Maps the decision tree of a plan or project, asks one question at a time (recommendation first), resolves dependencies between decisions, and produces a decision memo. Use before delegating to agents, or before moving to execution, when there is ambiguity."
user-invocable: true
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Adapted from mattpocock/skills (grill-me), MIT License, Copyright (c) 2026 Matt Pocock.
     Modification notice: batches with check-ins, dependency ordering, optional partial delegation, a fixed
     decision-memo structure, an explicit output folder, the quality gate and logging to the store.
     The full MIT text is in THIRD_PARTY_NOTICES. Lineage of the skills layout: freskhu/genesis
     (Apache-2.0); see NOTICE. -->

# Grill me

## When to run

**Use when:**
- the user asks "grill me on X", "interrogate this plan", "stress-test this";
- before kicking off a new project;
- before delegating, when the brief has more than two unresolved ambiguities;
- before drafting a formal proposal or requirements document.

**Do not use when:**
- the task is operational and simple (Routes 1-2);
- the user has already decided and only wants execution;
- the work is exploratory research (delegate it directly) or domain advice that a specialist
  agent already handles with its own method.

## Input

- **Argument 1 (required):** the topic or context to interrogate.
- **Argument 2 (optional):** a context file (brief, notes).

## What this edition changes from the original

| Original | This edition |
|---|---|
| "Relentlessly" -- no limit | **Batches of 3-5 questions and a check-in.** The user can stop at any time ("enough", "you decide the rest"). No rigid cap -- calibrate to the real complexity. |
| No ordering | **Order by dependency:** decisions that unlock others go first. |
| No delegation | **Optional partial delegation:** if a question needs research (market, evidence, benchmark), delegate it before continuing. |
| Free output | **A decision memo with seven fixed sections**, written to the project's folder. If no folder is found, ask before writing. |

## Phase 1 -- Set up and log

```bash
python3 tools/store.py log-activity --actor coordinator --action grill_me_start --entity-type skill_session \
  --summary "Grill-me started: <topic>"
```

Tell the user: *"Grill-me on **<topic>**. I will map the critical decisions and ask in batches of
3-5, always with my recommendation first. You can stop at any time. Output: a decision memo.
Shall I start?"* Wait for explicit confirmation.

## Phase 2 -- Map the decision tree (internally)

1. Identify the 5-10 decisions that affect the outcome.
2. Keep the critical ones (drop the trivial and the already-decided).
3. Order by dependency: if A blocks B, A goes first.
4. Group into batches of 3-5.
5. For each decision prepare: a clear question; 2-4 concrete options; **a recommendation with
   its reason** (always recommend first); the branches -- which questions follow each answer.

**Explore before asking:** if a question can be answered by reading existing files, read them
first and ask only what remains uncertain.

## Phase 3 -- One question at a time

```
Decision N -- <short title>

Context: <one or two sentences>

Recommendation: **<option X>**
Reason: <one sentence>

Alternatives:
- A) <option> -- <trade-off>
- B) <option> -- <trade-off>
- C) <other>

A, B, C, or something else?
```

**Wait for the answer before the next one.** Never two at once.

- "You decide" -> record the recommendation as the decision.
- A new option from the user -> record it as the user's decision.
- A question back -> answer it, then resume.
- "Enough" / "you decide the rest" / "stop" -> go to Phase 6; mark the rest as deferred or decided
  by recommendation.

**Check-in between batches:** *"Batch X done: N decisions resolved; M more mapped. Continue, or is
this enough to close the memo?"*

## Phase 4 -- Partial delegation (optional)

If a question needs market research, clinical or scientific evidence, a financial model or a
legal reading, pause and say: *"This decision needs <kind of input>. Shall I delegate it to
`<agent-slug>`?"* When it returns: *"Resuming. With that input, the updated recommendation
is..."*

## Phase 5 -- Decide the output folder

1. If the user named a folder, use it.
2. Otherwise look for a project folder whose name matches the topic's slug; one match -> propose
   it; several -> list them and ask.
3. No match -> ask: create a new project folder, use the general deliverables folder, or another
   path. **Never fall back silently.**

## Phase 6 -- Synthesis: the decision memo

Name: `YYYY-MM-DD_grill-me_<slug>_decision-memo.md`. Seven sections, all required:

```markdown
# Decision memo -- <topic>

**Date:** YYYY-MM-DD

## 1. Context
## 2. Decisions taken (N)
| # | Decision | Choice | Recommendation followed? |
## 3. Decisions deferred
## 4. Dependencies and risks
## 5. Next steps
- [ ] Action -- owner -- by DD/MM
## 6. Agents involved
## 7. Coordinator's notes (optional: patterns, tensions, risk flags)
```

## Phase 7 -- Quality gate

Run the `quality-gate` skill on the memo. Minimum 10/12 and zero blocking items; fix before
showing it.

## Phase 8 -- Log

```bash
python3 tools/store.py deliverable-add --filepath "<memo path>" --type decision-memo \
  --structural <0-9> --content <0-3> --blockers 0
python3 tools/store.py log-activity --actor coordinator --action grill_me_complete --entity-type skill_session \
  --summary "Decision memo delivered: <path>. N resolved, M deferred."
```

## Anti-patterns

- More than one decision per turn.
- Asking without recommending first.
- Continuing after "enough" / "you decide" / "stop".
- Inventing decisions to fill a batch.
- Writing the memo to a default folder without asking.
- Skipping the quality gate or the log.
