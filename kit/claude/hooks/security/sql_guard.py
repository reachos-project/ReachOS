#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""sql_guard.py -- PreToolUse (Bash): direct SQL against a database is read-only; writes go
through the store's own writer (`tools/store.py`).

WHY: the store is the audit trail (Rule 3). An agent that edits it with an ad-hoc `sqlite3 ...
"DELETE ..."` rewrites the record of what it did. One writer, with fixed verbs, keeps the trail
honest; every other path to the database reads.

WHAT IT REFUSES: a command that runs a database client (sqlite3, psql, mysql, mariadb, duckdb) or
an inline interpreter (`python -c`, `node -e`) mentioning sqlite, AND contains a write or schema
verb: DELETE, DROP, UPDATE, INSERT, REPLACE, CREATE, ALTER, ATTACH, DETACH, TRUNCATE, VACUUM,
REINDEX, PRAGMA ... = (a pragma assignment). Every verb is listed here, so nobody reading this
concludes that an unlisted verb is allowed. `tools/store.py` itself is never refused.

WHAT IT RECORDS: the command with every SQL string literal replaced by '?', then scrubbed of
secret-shaped values -- the shape of the statement, never the data it carried.
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "sql-guard"
CLIENTS = re.compile(r"(?:^|[\s;&|(])(?:sqlite3|psql|mysql|mariadb|duckdb)\b|\b(?:python3?|node)\s+-[ce]\b[^\n]*sqlite", re.I)
VERBS = re.compile(r"\b(DELETE|DROP|UPDATE|INSERT|REPLACE|CREATE|ALTER|ATTACH|DETACH|TRUNCATE|VACUUM|REINDEX)\b"
                   r"|\bPRAGMA\s+\w+\s*=", re.I)


def main(cfg, sec, data):
    if data.get("tool_name") != "Bash":
        return 0
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    if not CLIENTS.search(cmd):
        return 0
    m = VERBS.search(cmd)
    if not m:
        return 0
    return _guard.deny(cfg, NAME, "SQL write or schema verb (%s) sent straight to a database. Direct SQL is read-only "
                       "here; write through `python3 tools/store.py <command>`, which is the store's only writer."
                       % m.group(0).upper(), redact_sql(cmd)[:200])


def redact_sql(cmd):
    """What reaches the log: the statement's shape, never its data. Every SQL string literal
    becomes '?' (values written into a table are data, and data can be a secret); the rest then
    goes through the shared scrub."""
    return re.sub(r"'(?:[^']|'')*'", "'?'", cmd)


if __name__ == "__main__":
    _guard.run(main)
