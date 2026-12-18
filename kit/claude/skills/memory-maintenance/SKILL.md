---
name: memory-maintenance
description: "Maintenance of the three-tier memory: check health, propose promotions and demotions, find stale and duplicate notes. Proposes; never moves anything without the user's yes."
disable-model-invocation: true
user-invocable: true
allowed-tools: ["Bash", "Read", "Glob", "Grep"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Memory maintenance

Memory has three tiers: the **index** (`memory/MEMORY.md`, pointers only, loaded every session),
the **bodies** (`memory/*.md`, one note per file, read on demand), and a **cold** derived index
(semantic search over the bodies, if you run one). Markdown is the source of truth; anything
derived is rebuilt from it.

## When to run

- At the user's request.
- When the index approaches its ceiling (`index_max_kb` in `.claude/reachos-kit.json`).
- Periodically (weekly is a reasonable start).

## Phase 1 -- Orient

```bash
python3 tools/session_gather.py start
```

Read the `index` block: size against the ceiling, and whether it changed without a close. If the
index is under its ceiling and there is no drift, report that and stop.

## Phase 2 -- Promotion and demotion candidates

- **Promote** (body -> a pointer in the index): notes that keep being opened. If your runtime
  logs file reads, count them; otherwise use what the user and the session log say. A pointer
  costs index space every session, so promote only what earns it.
- **Demote** (pointer out of the index, body stays): pointers to notes nobody opened for a long
  time, or whose rule is now carried by an artefact (a gate, a template line).
- Present the candidates as one batch, with the reason for each. Move nothing yet.

## Phase 3 -- Stale notes

For each note older than your staleness horizon, ask: is it still true? Then one of three:
- still true -> leave it (age alone is not staleness);
- outdated -> rewrite the claim, keeping `created:` and adding what changed and how you know it;
- dead -> archive it (never delete a note that is the only record of something).

## Phase 4 -- Duplicates

Find notes that say the same thing under different names. Keep the richest, merge what the
other adds, and leave the other as a one-line pointer to the survivor, so old links still lead
somewhere.

## Rules

- ⛔ Propose, do not move. Every change is shown to the user first, as one batch.
- ⛔ A body that already carries `source:` and `created:` keeps them; a reconstructed `source:`
  says it was reconstructed.
- ⭐ "Nothing to do" is a result: report it.

## Log

```bash
python3 tools/store.py log-activity --actor coordinator --action memory_maintenance \
  --summary "<n> promoted, <n> demoted, <n> archived, <n> merged; index <KB>/<ceiling> KB"
```
