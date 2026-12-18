---
name: system-audit
description: "Full audit of the installation: agents, store, memory, skills, hooks, deliverables. Monthly, or after a significant change."
user-invocable: true
allowed-tools: ["Bash", "Read", "Glob", "Grep"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# System audit

## When to run

- At the user's request.
- Monthly, as a global health review.
- After a significant change (a new agent, a store migration, new hooks).

## Phase 1 -- Team

1. Agents in the store:
   `python3 tools/store.py query --sql "SELECT slug, role FROM agents WHERE active = 1"`
2. Agent files: list `.claude/agents/`.
3. The delegation map in `CLAUDE.md`. Flag every disagreement between the three: an agent in the
   map with no file, a file no route reaches, a store row for neither.

## Phase 2 -- Store

Run the `db-health` skill and keep its score.

## Phase 3 -- Memory

```bash
python3 tools/session_gather.py start
```

From the digest: index size against its ceiling, index drift, shelf sweep (OK / unanchored /
dangling / actionable), and `CRITERION BLIND` if the sweep resolved nothing. Then count the note
bodies in `memory/` without `source:` or `created:` in their front matter.

## Phase 4 -- Skills and hooks

1. Every skill folder has a `SKILL.md` with valid front matter (`name`, `description`).
2. Every hook registered in `.claude/settings.json` points at a file that exists, with the right
   guard for its kind: `python3 tools/kit_probe.py settings`.
3. Run all the probes: `python3 tools/kit_probe.py all`. A probe failing here is a finding, not
   noise.

## Phase 5 -- Activity and deliverables

```bash
python3 tools/store.py query --sql "SELECT deliverable_type, COUNT(*) AS n, ROUND(AVG(quality_score),1) AS avg_q, ROUND(AVG(user_rating),1) AS avg_rating FROM deliverables WHERE created_at > strftime('%Y-%m-%dT%H:%M:%SZ','now','-30 days') GROUP BY deliverable_type"
python3 tools/store.py task-list --status review
```

A high average quality score with a low average user rating is the most useful finding this
audit can produce: the checklist is missing something the user cares about.

## Output

An executive report: a global score (0-100), one line per area (team, store, memory, skills and
hooks, deliverables), the top three risks and the top three recommendations.

## Log

```bash
python3 tools/store.py log-activity --actor coordinator --action system_audit --summary "score <n>/100; risks: <...>"
```
