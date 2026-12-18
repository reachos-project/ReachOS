---
name: team-status
description: "Current state of the team: active roster, open tasks, tasks delivered and awaiting verification, the last 24 hours of activity, and recent failures."
user-invocable: true
allowed-tools: ["Bash", "Read"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Team status

## When to run

- At the user's request ("how is the team?", "what is open?").
- As a quick check at the start of a working block, if asked.

## Step 1 -- Active roster

```bash
python3 tools/store.py query --sql "SELECT slug, display_name, role FROM agents WHERE active = 1 ORDER BY slug"
```

## Step 2 -- Open and in-flight tasks

```bash
python3 tools/store.py task-list --status open
python3 tools/store.py task-list --status in_progress
```

## Step 3 -- Delivered, not yet verified

```bash
python3 tools/store.py task-list --status review
```

These are the coordinator's to check and close. A long list here means verification is lagging
behind delegation.

## Step 4 -- Last 24 hours

```bash
python3 tools/store.py query --sql "SELECT actor, action, summary, occurred_at FROM activity_history WHERE occurred_at > strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours') ORDER BY occurred_at DESC LIMIT 40"
```

## Step 5 -- Recent failures

```bash
python3 tools/store.py query --sql "SELECT id, title, assigned_to, result_summary FROM tasks WHERE status = 'failed' ORDER BY updated_at DESC LIMIT 10"
```

## Output

A short, direct answer in the conversation -- no file:
- active agents (count);
- open / in progress / awaiting verification (counts, and the oldest of each);
- the last 24 hours in two or three lines;
- alerts: failures, and tasks in progress for more than a day.
