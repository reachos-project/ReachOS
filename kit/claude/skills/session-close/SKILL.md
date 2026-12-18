---
name: session-close
description: "Close a working session: one gather, a batched review of what changed, the narrative log entry, memory writes by tier, shelf update, and a fresh index snapshot. Use when the user signals the end of a session or before a planned restart."
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Session close

Implements the close in `docs/10-session-lifecycle.md`. The close turns the session's residue
into something the next session can use. Design for it being skipped: a skipped close must
cost only narrative, never safety -- the next opening's index diff still catches any change.

## When to run

- **Mandatory** when the user signals the end of the session ("that's it for today", "closing").
- **Optional** before a planned restart, or after a long block of work in a long session.

## Procedure

### 1 -- Gather, once

```bash
python3 tools/session_gather.py close
```

Same digest as the opening, plus `session`: the activity logged since the last `session_start`
row, by action, and the tasks touched.

### 2 -- Present ONE batch for review

Present everything that needs the user's eye **in a single message**, not one item at a time
(a queue of confirmations is how a close gets abandoned halfway):

1. **Index diff.** Every line added or removed since the snapshot. The user may revert any of
   them; revert exactly those, nothing else.
2. **Shelf sweep.** Blocks in drift (open symbol, closed clock), dangling anchors, clocks due.
   Propose the flip of each symbol; the flip and the closing of the work happen in the **same
   edit**.
3. **Tasks touched.** Each task the session moved, with its status. Propose closing the ones
   that are done.
4. **Open segments.** Compaction segments still without `.closed`. Each is closed only after its
   handover was reviewed: `python3 tools/segment_close.py close <handover> --acts "<...>"`.
5. **Authorisation events** your runtime recorded this session, if you can read them: the user
   classifies each as wrong / intended / unsure.

### 3 -- Write the narrative log entry

Append to the file named by `narrative_log_path` (default `memory/narrative-log.md`). One entry,
four fields and no more:

```
## <date>
- What went wrong: <the misunderstanding or friction>
- The person's correction: "<their words, quoted, not paraphrased>"
- What generalises: <the rule -- and the artefact that now carries it>
```

The test for an entry: is this about **how the assistant works with this person**, or is it
domain knowledge? Domain knowledge goes to memory, not here. If nothing qualifies, write
`## <date> -- nothing new`: an empty section is indistinguishable from a close that did not run.
An entry that ends "so I will remember to..." is unfinished: find the file -- a routing row, a
template line, a rule -- that makes the correction unnecessary, and change that.

### 4 -- Memories, by tier

Propose new memories only for what **generalises** -- not because the session went well. Each
note follows `templates/memory-note.template.md` (`source:` and `created:` filled in). Present the
candidates in one batch; write the ones the user accepts; add one pointer line each to the
memory index. Never write a memory whose only content is a work log.

### 5 -- Update the shelf

Every item that closed becomes a one-line pointer (🟢/✅) or leaves the shelf; every open item
that changed gets its state rewritten as one dated sentence plus the next step. Compress by
removing detail, never by rewriting claims. Check the size against `shelf_max_kb`.

### 6 -- Re-baseline and log

Only after steps 2-5:

```bash
python3 tools/session_gather.py snapshot
python3 tools/store.py log-activity --actor coordinator --action session_close --summary "<one line: tasks closed, memories written, shelf size>"
```

The snapshot is what the next opening diffs against. Taking it before the review would bless
lines the user has not seen.

### 7 -- Banner

```
=== Session closed · <date> ===
Tasks  : <closed> closed · <open> still open
Shelf  : <bytes> / <ceiling> KB · sweep: ...
Index  : <n> lines changed this session, <r> reverted · snapshot re-baselined
Log    : narrative entry written | "nothing new" written
Next   : <the one action the next session should start with>
```

## Rules

- ⛔ Never re-baseline the snapshot before the user has seen the index diff.
- ⛔ Never treat "the log says the write was allowed" as "the write happened" -- check the file.
- ⛔ Never close a compaction segment whose handover nobody reviewed.
- ⭐ "Nothing new" is printed, in the log and in the banner. Silence is not a result.
