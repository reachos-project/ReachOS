# Store usage

## Access

- Every write to the store goes through `tools/store.py`. It is the kit's only writer.
- Direct SQL is for reading only: `python3 tools/store.py query --sql "SELECT ..."` opens the
  database read-only and refuses anything that is not `SELECT`/`WITH`.
- If you add a hook that guards SQL, list every verb it blocks (`DELETE`, `DROP`, `UPDATE`,
  `INSERT`, `REPLACE`, `CREATE`, `ALTER`, `ATTACH`, `DETACH`, `VACUUM`, ...) in this rule -- a
  rule that names fewer verbs than its hook makes readers think the rest pass.

## Required logging

Every delegated task is recorded:
1. `task-add` -- when the request arrives (the delegation hook does this by machine);
2. `interaction-add` -- at each delegation between agents;
3. `task-update` -- on delivery (`review`) and on verification (`completed`), with a result summary;
4. `deliverable-add` -- when a file is delivered, with its quality scores.

## Tables

| Table | Purpose |
|---|---|
| `tasks` | every delegated task |
| `interactions` | audit trail of each delegation |
| `deliverables` | files delivered, with structural and content scores and the user's rating |
| `agents` | the active roster |
| `activity_history` | every notable event |
| `procedural_memory` | what worked and what failed, per kind of task |
| `clocks`, `routines` | time: one-shot questions and recurring practices |

## Frequent commands

```bash
python3 tools/store.py task-list --status in_progress
python3 tools/store.py log-activity --actor coordinator --action session_start --summary "..."
python3 tools/store.py health
python3 tools/store.py query --sql "SELECT id, title, status FROM tasks ORDER BY id DESC LIMIT 10"
```

⚠️ Pass free text in **single quotes** on the command line: inside double quotes a backtick runs
as a command and the stored text loses pieces, silently (`backtick_quote_guard.py` refuses it).
