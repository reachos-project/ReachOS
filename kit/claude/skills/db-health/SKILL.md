---
name: db-health
description: "Health audit of the transactional store, scored out of 100 with a deduction per problem."
user-invocable: true
allowed-tools: ["Bash", "Read"]
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Store health

## When to run

- As part of the daily `kaizen`.
- At the user's request, or whenever the store is suspected.

## Checks (start at 100; deduct per problem)

The store is opened read-only by `store.py query`; none of these checks writes.

### 1 -- Integrity (-20 if it fails)
```bash
python3 tools/store.py query --sql "SELECT * FROM pragma_integrity_check"
```
Anything other than one row `ok` fails.

### 2 -- Foreign keys (-10 if any row)
```bash
python3 tools/store.py query --sql "SELECT * FROM pragma_foreign_key_check"
```

### 3 -- Required tables (-20 if any is missing)
```bash
python3 tools/store.py health
```
A missing table makes this command fail; `store.py init` restores it without touching data.

### 4 -- Tasks stuck in progress (-5 per task older than 7 days)
```bash
python3 tools/store.py query --sql "SELECT id, title, assigned_to, updated_at FROM tasks WHERE status = 'in_progress' AND updated_at < strftime('%Y-%m-%dT%H:%M:%SZ','now','-7 days')"
```

### 5 -- Delivered, never verified (-5 per task older than 3 days)
```bash
python3 tools/store.py query --sql "SELECT id, title, updated_at FROM tasks WHERE status = 'review' AND updated_at < strftime('%Y-%m-%dT%H:%M:%SZ','now','-3 days')"
```

### 6 -- Clocks overdue and unanswered (-5 each)
```bash
python3 tools/store.py query --sql "SELECT slug, question, due_on FROM clocks WHERE state = 'armed' AND due_on < date('now')"
```

### 7 -- Procedural memory (informative, no deduction)
```bash
python3 tools/store.py query --sql "SELECT COUNT(*) AS total, SUM(CASE WHEN success_count + fail_count >= 3 AND success_count < fail_count THEN 1 ELSE 0 END) AS unreliable FROM procedural_memory"
```

## Output

The final score and each check's result. Report in full only if the score is under 80; above
that, one line.

## Log

```bash
python3 tools/store.py log-activity --actor coordinator --action db_health --summary "score <n>/100: <failed checks>"
```
