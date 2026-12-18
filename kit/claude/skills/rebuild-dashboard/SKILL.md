---
name: rebuild-dashboard
description: "Regenerate the static HTML dashboard of the installation from the store: roster, tasks by status, deliverables and their quality, recent activity. Runs tools/dashboard.py."
user-invocable: true
allowed-tools: ["Bash", "Read"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Rebuild the dashboard

## When to run

- At the user's request.
- After significant changes to the team or the numbers.
- Before a presentation or a review.

## The pattern

The dashboard is a **derived, static view**: one self-contained HTML file generated from the
store, never edited by hand and never a source of truth. Regenerating it is cheap and
idempotent; a stale dashboard is a dashboard nobody regenerated, not a broken one -- which is why
it prints its own generation time at the top.

## Step 1 -- Generate

```bash
python3 tools/dashboard.py --out state/dashboard.html
```

It reads the store read-only and writes one HTML file (no network, no external assets) with five
tabs and an English / Portuguese selector:

| Tab | Shows |
|---|---|
| Dashboard | agents, tasks by status, the oldest open and awaiting-verification tasks, recent activity |
| Costs | delegations and token counts by agent and by model, from the delegation hook's `llm_call` rows; delegations with no counters are shown as such, never summed as zero |
| Org chart | the roster by role, with each agent's open work |
| System | installed rules, skills and hooks; the store's tables and row counts |
| Guide | how to use the installation, in five lines |

It prints one JSON line, `{"status": "success", ...}`, or `{"status": "error", ...}` and exits 1.
To see it before there is real data: `python3 tools/dashboard.py --demo` builds the page from a
throw-away store seeded with the fictional Halcyon Consulting of the worked example.

Extend it for your own views (clocks, routines) the same way: one query, one section, one tab.

## Step 2 -- Log

```bash
python3 tools/store.py log-activity --actor coordinator --action rebuild_dashboard \
  --entity-type deliverable --summary "dashboard regenerated: <path>"
```

## Step 3 -- Tell the user

The file's path, the number of agents and of open tasks, and the generation time.

## Rules

- Check that the JSON line says `success`; on `error`, report the reason, not a path.
- Keep the dashboard out of synced or shared folders if task titles or summaries are sensitive.
