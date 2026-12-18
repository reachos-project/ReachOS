#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""store.py -- minimal command-line front end for the transactional store.

The store is what makes Rule 3 (traceability) enforceable: every delegated task, every
delegation, every deliverable and every notable event gets a row. This file is the only
writer the kit ships; hooks and skills call it instead of touching the database directly.

The schema is compatible with examples/db/schema.example.sql (same tables, same column
names), minus the seed rows of the worked example. Python 3 standard library only.

WHERE THE DATABASE LIVES (first match wins):
  1. --db PATH on the command line
  2. the REACHOS_DB environment variable
  3. "db_path" in <project>/.claude/reachos-kit.json, or in the file named by REACHOS_CONFIG
     (relative paths resolve against <project>)
  4. <project>/state/assistant.db
<project> is CLAUDE_PROJECT_DIR when set, otherwise the parent of the folder holding this file.

COMMANDS
  init                       create the tables and view (idempotent; never drops anything)
  log-activity               append one row to activity_history
  task-add                   create a task, print its id
  task-update                change a task's status and/or result summary
  task-list                  list tasks, optionally by status
  interaction-add            record one delegation (coordinator -> agent)
  deliverable-add            record a deliverable with its two quality axes
  deliverable-rate           record the user's 1..10 rating of a deliverable, after delivery
  agent-add                  register (or update) an agent in the roster
  query --sql "SELECT ..."   read-only query (the connection is opened read-only)
  health                     the v_system_health view, as JSON

EXIT CODES: 0 ok | 1 refused or failed | 2 usage.
"""
import argparse
import datetime
import json
import os
import re
import sqlite3
import sys

# `review` = delivered by an agent, not yet verified by the coordinator. Whoever delivers never
# closes: `completed` is set by the coordinator after checking the work.
TASK_STATUSES = ("open", "in_progress", "review", "completed", "cancelled", "failed")
CLOCK_STATES = ("armed", "acked", "retired")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id              INTEGER PRIMARY KEY,
    title           TEXT NOT NULL,
    assigned_to     TEXT,
    status          TEXT NOT NULL,
    result_summary  TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT
);
CREATE TABLE IF NOT EXISTS interactions (
    id          INTEGER PRIMARY KEY,
    task_id     INTEGER REFERENCES tasks(id),
    from_actor  TEXT,
    to_actor    TEXT,
    summary     TEXT,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agents (
    slug         TEXT PRIMARY KEY,
    display_name TEXT,
    role         TEXT,
    active       INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS deliverables (
    id                INTEGER PRIMARY KEY,
    task_id           INTEGER REFERENCES tasks(id),
    filepath          TEXT,
    deliverable_type  TEXT,
    structural_score  INTEGER,
    content_score     INTEGER,
    blockers          INTEGER,
    quality_score     INTEGER,
    revision_rounds   INTEGER,
    user_rating       INTEGER,
    tags              TEXT,
    created_at        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS procedural_memory (
    id              INTEGER PRIMARY KEY,
    trigger_pattern TEXT,
    action          TEXT,
    success_count   INTEGER DEFAULT 0,
    fail_count      INTEGER DEFAULT 0,
    last_used       TEXT
);
CREATE TABLE IF NOT EXISTS clocks (
    slug        TEXT PRIMARY KEY,
    question    TEXT NOT NULL,
    due_on      TEXT NOT NULL,
    state       TEXT NOT NULL,
    armed_at    TEXT NOT NULL,
    acked_at    TEXT,
    retired_at  TEXT,
    answer      TEXT
);
CREATE TABLE IF NOT EXISTS routines (
    id                TEXT PRIMARY KEY,
    practice          TEXT NOT NULL,
    cadence_days      INTEGER NOT NULL,
    completion_action TEXT,
    armed_since       TEXT NOT NULL,
    reminded_at       TEXT,
    completed_at      TEXT,
    autonomy_class    TEXT NOT NULL DEFAULT 'ask-first'
                      CHECK (autonomy_class IN ('measure-only','propose-and-hold','ask-first')),
    last_conclusion    TEXT,
    last_conclusion_at TEXT
);
CREATE TABLE IF NOT EXISTS activity_history (
    id           INTEGER PRIMARY KEY,
    actor        TEXT,
    action       TEXT,
    entity_type  TEXT,
    entity_id    INTEGER,
    summary      TEXT,
    occurred_at  TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS v_system_health AS
SELECT
    (SELECT COUNT(*) FROM tasks WHERE status = 'open')        AS open_tasks,
    (SELECT COUNT(*) FROM agents WHERE active = 1)            AS active_agents,
    (SELECT COUNT(*) FROM deliverables)                       AS total_deliverables,
    (SELECT ROUND(AVG(quality_score), 2) FROM deliverables)   AS avg_quality_score;
"""

REQUIRED_TABLES = ("tasks", "interactions", "agents", "deliverables", "procedural_memory",
                   "clocks", "routines", "activity_history")


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def project_root():
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return os.path.abspath(env)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _config(root):
    path = os.environ.get("REACHOS_CONFIG") or os.path.join(root, ".claude", "reachos-kit.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def resolve_db(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    if os.environ.get("REACHOS_DB"):
        return os.path.abspath(os.environ["REACHOS_DB"])
    root = project_root()
    rel = _config(root).get("db_path") or os.path.join("state", "assistant.db")
    return rel if os.path.isabs(rel) else os.path.join(root, rel)


def connect(db, read_only=False):
    if read_only:
        if not os.path.isfile(db):
            raise FileNotFoundError(db)
        conn = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=5)
    else:
        os.makedirs(os.path.dirname(db) or ".", exist_ok=True)
        conn = sqlite3.connect(db, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def missing_tables(conn):
    have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return [t for t in REQUIRED_TABLES if t not in have]


# ---- library functions (hooks import these) ----------------------------------------------

def init(db):
    """Create the tables. The store's folder is made 0700 and the database 0600 when this call
    creates them (best effort): its rows name tasks, files and people's requests."""
    folder = os.path.dirname(db) or "."
    if not os.path.isdir(folder):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        try:
            os.chmod(folder, 0o700)
        except OSError:
            pass
    fresh = not os.path.exists(db)
    if fresh:
        os.close(os.open(db, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    with connect(db) as conn:
        conn.executescript(SCHEMA)
    return db


def log_activity(db, actor, action, summary, entity_type=None, entity_id=None):
    with connect(db) as conn:
        cur = conn.execute(
            "INSERT INTO activity_history (actor, action, entity_type, entity_id, summary, occurred_at)"
            " VALUES (?, ?, ?, ?, ?, ?)", (actor, action, entity_type, entity_id, summary, now()))
        return cur.lastrowid


def task_add(db, title, assigned_to=None, status="open"):
    if status not in TASK_STATUSES:
        raise ValueError("status must be one of %s" % ", ".join(TASK_STATUSES))
    with connect(db) as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, assigned_to, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (title, assigned_to, status, now(), now()))
        return cur.lastrowid


def task_update(db, task_id, status=None, result_summary=None):
    if status is not None and status not in TASK_STATUSES:
        raise ValueError("status must be one of %s" % ", ".join(TASK_STATUSES))
    sets, args = ["updated_at = ?"], [now()]
    if status is not None:
        sets.append("status = ?")
        args.append(status)
    if result_summary is not None:
        sets.append("result_summary = ?")
        args.append(result_summary)
    args.append(task_id)
    with connect(db) as conn:
        cur = conn.execute("UPDATE tasks SET %s WHERE id = ?" % ", ".join(sets), args)
        return cur.rowcount


def task_get(db, task_id):
    """One task as a dict, or None."""
    with connect(db) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (int(task_id),)).fetchone()
        return dict(row) if row else None


def task_by_marker(db, from_actor, marker):
    """The task most recently linked, by `from_actor`, to an interaction whose summary holds the
    whole token `marker` (for example `tu=toolu_abc`). Parameterised: the marker is data, never SQL.
    Returns (task_id, summary) or (None, None)."""
    with connect(db) as conn:
        row = conn.execute(
            "SELECT task_id, summary FROM interactions WHERE from_actor = ? AND task_id IS NOT NULL"
            " AND instr(' ' || summary || ' ', ' ' || ? || ' ') > 0 ORDER BY id DESC LIMIT 1",
            (from_actor, marker)).fetchone()
        return (row["task_id"], row["summary"]) if row else (None, None)


def interaction_add(db, task_id, from_actor, to_actor, summary):
    with connect(db) as conn:
        cur = conn.execute(
            "INSERT INTO interactions (task_id, from_actor, to_actor, summary, created_at) VALUES (?, ?, ?, ?, ?)",
            (task_id, from_actor, to_actor, summary, now()))
        return cur.lastrowid


def deliverable_add(db, filepath, deliverable_type, structural, content, blockers,
                    task_id=None, rounds=None, rating=None, tags=None):
    if not (0 <= structural <= 9 and 0 <= content <= 3 and blockers >= 0):
        raise ValueError("structural is 0..9, content is 0..3, blockers >= 0")
    with connect(db) as conn:
        cur = conn.execute(
            "INSERT INTO deliverables (task_id, filepath, deliverable_type, structural_score, content_score,"
            " blockers, quality_score, revision_rounds, user_rating, tags, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, filepath, deliverable_type, structural, content, blockers, structural + content,
             rounds, rating, json.dumps(tags or []), now()))
        return cur.lastrowid


def agent_add(db, slug, display_name, role):
    with connect(db) as conn:
        conn.execute("INSERT OR REPLACE INTO agents (slug, display_name, role, active) VALUES (?, ?, ?, 1)",
                     (slug, display_name, role))
    return slug


def deliverable_rate(db, deliverable_id, rating):
    if not 1 <= int(rating) <= 10:
        raise ValueError("rating is 1..10")
    with connect(db) as conn:
        return conn.execute("UPDATE deliverables SET user_rating = ? WHERE id = ?",
                            (int(rating), int(deliverable_id))).rowcount


def query(db, sql):
    head = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ""
    if head not in ("SELECT", "WITH"):
        raise PermissionError("query accepts SELECT/WITH only; use the write commands to change data")
    with connect(db, read_only=True) as conn:
        return [dict(r) for r in conn.execute(sql).fetchall()]


# ---- command line --------------------------------------------------------------------------

def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Minimal CLI for the transactional store.")
    ap.add_argument("--db", help="database path (overrides env and config)")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("init")

    p = sub.add_parser("log-activity")
    p.add_argument("--actor", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--entity-type")
    p.add_argument("--entity-id", type=int)

    p = sub.add_parser("task-add")
    p.add_argument("--title", required=True)
    p.add_argument("--assigned-to")
    p.add_argument("--status", default="open")

    p = sub.add_parser("task-update")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--status")
    p.add_argument("--result-summary")

    p = sub.add_parser("task-list")
    p.add_argument("--status")

    p = sub.add_parser("interaction-add")
    p.add_argument("--task-id", type=int)
    p.add_argument("--from", dest="from_actor", required=True)
    p.add_argument("--to", dest="to_actor", required=True)
    p.add_argument("--summary", required=True)

    p = sub.add_parser("deliverable-add")
    p.add_argument("--filepath", required=True)
    p.add_argument("--type", dest="dtype", required=True)
    p.add_argument("--structural", type=int, required=True, help="passed structural items, 0..9")
    p.add_argument("--content", type=int, required=True, help="passed content items, 0..3")
    p.add_argument("--blockers", type=int, required=True, help="failed structural items")
    p.add_argument("--task-id", type=int)
    p.add_argument("--rounds", type=int)
    p.add_argument("--rating", type=int)
    p.add_argument("--tag", action="append", dest="tags")

    p = sub.add_parser("agent-add")
    p.add_argument("--slug", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--role", required=True)

    p = sub.add_parser("deliverable-rate")
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--rating", type=int, required=True, help="the user's rating, 1..10")

    p = sub.add_parser("query")
    p.add_argument("--sql", required=True)

    sub.add_parser("health")

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 2
    db = resolve_db(a.db)
    try:
        if a.cmd == "init":
            init(db)
            print("initialised: %s" % db)
            return 0
        if a.cmd != "query" and a.cmd != "health":
            if not os.path.isfile(db):
                print("REFUSED: no store at %s -- run `store.py init` first" % db)
                return 1
            with connect(db) as conn:
                gap = missing_tables(conn)
            if gap:
                print("REFUSED: store at %s lacks tables %s -- run `store.py init`" % (db, ", ".join(gap)))
                return 1
        if a.cmd == "log-activity":
            print(log_activity(db, a.actor, a.action, a.summary, a.entity_type, a.entity_id))
        elif a.cmd == "task-add":
            print(task_add(db, a.title, a.assigned_to, a.status))
        elif a.cmd == "task-update":
            if a.status is None and a.result_summary is None:
                print("REFUSED: nothing to update (give --status and/or --result-summary)")
                return 1
            n = task_update(db, a.id, a.status, a.result_summary)
            if not n:
                print("REFUSED: no task with id %d" % a.id)
                return 1
            print("updated: %d" % a.id)
        elif a.cmd == "task-list":
            sql = "SELECT id, title, assigned_to, status, updated_at FROM tasks"
            rows = query(db, sql + (" WHERE status = '%s'" % a.status if a.status in TASK_STATUSES else "")
                         + " ORDER BY id")
            _print(rows)
        elif a.cmd == "interaction-add":
            print(interaction_add(db, a.task_id, a.from_actor, a.to_actor, a.summary))
        elif a.cmd == "deliverable-add":
            print(deliverable_add(db, a.filepath, a.dtype, a.structural, a.content, a.blockers,
                                  a.task_id, a.rounds, a.rating, a.tags))
        elif a.cmd == "agent-add":
            if not re.match(r"^[a-z0-9][a-z0-9-]{1,60}$", a.slug):
                print("REFUSED: a slug is lowercase letters, digits and hyphens")
                return 1
            print("registered: %s" % agent_add(db, a.slug, a.name, a.role))
        elif a.cmd == "deliverable-rate":
            if not deliverable_rate(db, a.id, a.rating):
                print("REFUSED: no deliverable with id %d" % a.id)
                return 1
            print("rated: %d" % a.id)
        elif a.cmd == "query":
            _print(query(db, a.sql))
        elif a.cmd == "health":
            _print(query(db, "SELECT * FROM v_system_health"))
        return 0
    except (ValueError, PermissionError) as exc:
        print("REFUSED: %s" % exc)
        return 1
    except (sqlite3.Error, OSError) as exc:
        print("FAILED: %s: %s" % (type(exc).__name__, exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
