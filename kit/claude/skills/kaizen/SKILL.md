---
name: kaizen
description: "Daily continuous-improvement review: system health, failures, recurring patterns, and one to three proposals. Never implements its own proposals."
user-invocable: true
allowed-tools: ["Read", "Bash", "Glob", "Grep"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Kaizen

## When to run

- Once a day, in the first session.
- At the user's request.

## Phase 1 -- System health

Run the `db-health` skill and keep its score.

## Phase 2 -- Failures of the last 24 hours

```bash
python3 tools/store.py query --sql "SELECT actor, action, summary, occurred_at FROM activity_history WHERE (action LIKE '%fail%' OR action = 'tool_error') AND occurred_at > strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours') ORDER BY occurred_at DESC"
python3 tools/store.py query --sql "SELECT id, title, assigned_to, status, result_summary FROM tasks WHERE status = 'failed' AND updated_at > strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')"
```

Look for recurrence (the same action failing more than once) and for agents that fail
repeatedly.

## Phase 3 -- Procedural memory

```bash
python3 tools/store.py query --sql "SELECT trigger_pattern, action, success_count, fail_count FROM procedural_memory WHERE success_count + fail_count >= 3 ORDER BY 1.0 * success_count / (success_count + fail_count)"
```

Patterns under 50 % success with three or more uses are candidates to change; patterns over 80 %
with five or more uses are candidates to write into a skill or template.

## Phase 4 -- Infrastructure

1. Every agent named in the coordinator file has a file in `.claude/agents/`.
2. Every skill folder has a `SKILL.md` with valid front matter.
3. Every hook registered in `.claude/settings.json` points at a file that exists:
   `python3 tools/kit_probe.py settings`.

## Phase 5 -- Proposals

- One to three specific, actionable improvements, each justified by the data above.
- Kinds: a new skill, a prompt or template change, a schema change, a new hook, knowledge hygiene.
- ⛔ **Never implement them here.** Present them for the user to prioritise.

## Log

```bash
python3 tools/store.py log-activity --actor coordinator --action kaizen \
  --summary "health <score>/100; <n> failures; <n> proposals"
```
