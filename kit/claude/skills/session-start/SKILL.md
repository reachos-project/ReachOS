---
name: session-start
description: "Open a working session: read the active shelf, run one gather, and present a banner of what is in flight, what is due and what changed -- then stop and wait. Use at the start of every session, and whenever the user asks for status at the beginning of the day."
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Session start

Implements the opening in `docs/10-session-lifecycle.md`. **One gather, one banner, then stop.**
The opening surfaces; it does not investigate, tidy, or start work.

## When to run

- **Mandatory** at the start of every session. If the SessionStart hook is installed, the
  digest already arrived as additional context -- this skill is what turns it into a banner.
- **Optional** when the user asks "where are we?" at the start of a working block.

## Procedure

### 1 -- Read the active shelf, explicitly

`Read` the shelf named by `active_path` in `.claude/reachos-kit.json` (default `ACTIVE.md` at the
project root). It does not arrive through the automatic memory load. Read all of it; if the
read is refused for size, read it in parts -- and say the shelf is over its ceiling.

### 2 -- Run the gather, once

```bash
python3 tools/session_gather.py start
```

It returns one JSON digest: `layers`, `shelf` (the sweep), `index` (diff against the snapshot),
`segments` (compaction handovers not yet closed), and `store` (open tasks, clocks due, routines
due). Do not re-run individual checks by hand; if the gather fails, say so in the banner and
fall back to step 1 alone.

### 3 -- Interpret, in this order

1. **Index changed?** If `index.changed` is true, the memory index was altered without a
   recorded close -- usually a crashed session. Show the added and removed lines **first**,
   verbatim, and ask the user whether to keep or revert them. Nothing else before this.
2. **Layers.** Report the count as given (`N/M layers OK`) and name any layer that failed. Never
   replace a count with "all good".
3. **Sweep.** Print the sweep line as given. If it says `CRITERION BLIND`, say that the sweep
   resolved nothing -- the shelf's anchors are broken or the store is missing -- and do not
   present the shelf as healthy. List the actionable blocks (drift, dangling, clock due).
4. **Clocks and routines.** For each clock due, its question. For each routine due, its practice
   -- and for a `propose-and-hold` routine, its **last conclusion**, not just its name: the
   conclusion is waiting for a decision only the user can take.
5. **Open segments.** If any compaction segment is still open, say how many; closing them is
   the session-close's job, or the post-compaction notice's.
6. **Cached readings.** If you report any number you did not measure now, report its value,
   **its age**, and its source. A reading older than the period it describes is no reading:
   say "no reading for this period" instead of showing it.

### 4 -- Banner, then stop

```
=== Session open · <date> ===
<anything that disabled a channel the user relies on -- verbatim, at the top>
Layers : N/M OK  [failed: ...]
Shelf  : sweep: N · a OK · b unanchored · c actionable
Index  : unchanged | CHANGED (shown above) | baseline created
Due    : clocks <n> · routines <n> · open tasks <n> · open segments <n>
Waiting on you: <the 📋 decisions, one line each, recommendation first>
```

Then **stop and wait** for the user. Do not start on any item in the banner.

### 5 -- Log

```bash
python3 tools/store.py log-activity --actor coordinator --action session_start --summary "<layers line> | <sweep line>"
```

The close uses this row to know where the session began.

## Rules

- ⛔ Do not open a browser, call an external API, or run a scan at start-up. Read what
  background services already wrote; the opening is the worst moment for slow work.
- ⛔ Do not infer which machine or terminal the user is on from session variables; under a
  persistent multiplexer they freeze. Assume the stated default; ask only when it matters.
- ⛔ "Nothing found" is a result and is printed: `clocks due: 0`, not an empty line.
- ⭐ A failure of the channel that would normally announce a failure is announced here, at the
  top of the banner, because it cannot announce itself.

## Fallback

If `tools/session_gather.py` is missing or fails: read the shelf, say "gather unavailable
(<reason>)" in the banner, report the layer count as unknown -- not as OK -- and stop.
