#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""session_gather.py -- one gather at each end of a session (docs/10-session-lifecycle.md).

Opening and closing a session are six or seven separate checks if done one by one. This tool
does them in one process and returns one structured digest, so the skills that present it
cost two steps instead of seven. It reads; the only thing it writes is the index snapshot.

MODES
  start     digest for the opening: layers, shelf sweep, index diff, open segments, open tasks,
            clocks and routines due. Creates the index snapshot on first run only.
  close     the same, plus the session's activity since the last `session_start` row.
  snapshot  re-baseline the memory index snapshot (run at the END of a close, after review).
  hook      for a SessionStart hook (startup/resume): prints the digest as additional context
            and asks for the session-start skill. Does nothing on source "compact" -- that is
            compact_rehydrate.py's job.

OUTPUT: JSON on stdout (start/close/snapshot), or a hook payload (hook). Exit 0 always for
`hook`; otherwise 0 ok, 1 failed.

THE SWEEP follows the shelf grammar in templates/ACTIVE.template.md: the unit is the BLOCK (a
paragraph opening with a state symbol), comments are ignored, headings are taxonomy. Each open
block is classified by DISCOVERY -- does its anchor resolve on disk or in the store?
  ok          at least one anchor resolves, no drift
  unanchored  no anchor at all (a legitimate, small class: a question waiting on the user)
  dangling    anchors present, none resolves
  drift       still open while a clock it names is already acked or retired
"actionable" = drift + dangling + clock blocks whose clock is due. CRITERION BLIND is raised
when a non-empty shelf resolved zero anchors: a sweep that resolves nothing is not checking.
"""
import datetime
import difflib
import json
import os
import re
import sqlite3
import sys


def _helper_dir():
    """The installed hooks folder next to this tools folder; else the project's."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    for base in (here, env):
        if base and os.path.isfile(os.path.join(base, ".claude", "hooks", "_reachos.py")):
            return os.path.join(base, ".claude", "hooks")
    return os.path.join(here, ".claude", "hooks")


sys.path.insert(0, _helper_dir())
import _reachos  # noqa: E402

OPEN_SYMBOLS = ("⏳", "⏰", "📋", "⏸", "🔴")
CLOSED_SYMBOLS = ("🟢", "✅")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
MEMORY_LINK_RE = re.compile(r"\[\[([^\]\s]+)\]\]")
TICK_RE = re.compile(r"`([^`\n]+)`")
TASK_RE = re.compile(r"(?<![\w#])#(\d{1,7})\b")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
MAX_LIST = 20


def _today():
    return datetime.datetime.now(datetime.timezone.utc).date()


def _ro(db):
    if not os.path.isfile(db):
        return None
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        conn.execute("SELECT 1").fetchone()
        return conn
    except sqlite3.Error:
        return None


def _rows(conn, sql, args=()):
    if conn is None:
        return []
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    except sqlite3.Error:
        return []


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return None


# ---- the shelf --------------------------------------------------------------------------

def _starts_block(line):
    s = line.lstrip()
    if s.startswith("- "):
        s = s[2:].lstrip()
    if s.startswith("**"):
        s = s[2:]
    for sym in OPEN_SYMBOLS + CLOSED_SYMBOLS:
        if s.startswith(sym):
            return sym
    return None


def blocks(text):
    """[(symbol, text)] -- blocks per the shelf grammar; comments removed first."""
    text = COMMENT_RE.sub("", text)
    out, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        heading = bool(re.match(r"#{1,6}\s", s))
        ends = (not s) or heading or s.startswith("|") or s == "---"
        sym = None if heading else _starts_block(line)
        if sym:
            if cur:
                out.append(cur)
            cur = [sym, line]
            continue
        if ends:
            if cur:
                out.append(cur)
            cur = None
            continue
        if cur:
            cur[1] += "\n" + line
    if cur:
        out.append(cur)
    return [(b[0], b[1]) for b in out]


def _resolve(cfg, conn, block_text):
    """(anchors_found, anchors_resolved, clock_states_named)."""
    found, resolved, clock_states = 0, 0, []
    for slug in MEMORY_LINK_RE.findall(block_text):
        if "{{" in slug:
            continue
        found += 1
        if os.path.isfile(os.path.join(cfg["warm_memory_dir"], slug + ".md")):
            resolved += 1
    for tok in TICK_RE.findall(block_text):
        tok = tok.strip()
        if not tok or "{{" in tok or " " in tok:
            continue
        if "/" in tok or re.search(r"\.[A-Za-z0-9]{1,5}$", tok):
            found += 1
            p = tok if os.path.isabs(tok) else os.path.join(cfg["root"], tok)
            if os.path.exists(p):
                resolved += 1
        elif SLUG_RE.match(tok):
            found += 1
            c = _rows(conn, "SELECT state, due_on FROM clocks WHERE slug = ?", (tok,))
            if c:
                resolved += 1
                clock_states.append((tok, c[0]["state"], c[0]["due_on"]))
            elif _rows(conn, "SELECT id FROM routines WHERE id = ?", (tok,)):
                resolved += 1
    for tid in TASK_RE.findall(block_text):
        found += 1
        if _rows(conn, "SELECT id FROM tasks WHERE id = ?", (int(tid),)):
            resolved += 1
    return found, resolved, clock_states


def sweep(cfg, conn):
    path = cfg["active_path"]
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return {"present": False, "line": "sweep: shelf not found at %s" % path}
    today = _today().isoformat()
    counts = {"ok": 0, "unanchored": 0, "dangling": 0, "drift": 0}
    closed, resolved_total, items = 0, 0, []
    for sym, body in blocks(text):
        if sym in CLOSED_SYMBOLS:
            closed += 1
            continue
        found, resolved, clocks = _resolve(cfg, conn, body)
        resolved_total += resolved
        drift = sym in ("⏳", "⏰") and any(st in ("acked", "retired") for _, st, _ in clocks)
        due = sym == "⏰" and any(st == "armed" and (d or "9999") <= today for _, st, d in clocks)
        if drift:
            cls = "drift"
        elif found == 0:
            cls = "unanchored"
        elif resolved == 0:
            cls = "dangling"
        else:
            cls = "ok"
        counts[cls] += 1
        first = body.strip().splitlines()[0]
        items.append({"symbol": sym, "class": cls, "clock_due": due, "first_line": first[:160]})
    n = sum(counts.values())
    actionable = [i for i in items if i["class"] in ("drift", "dangling") or i["clock_due"]]
    blind = n > 0 and resolved_total == 0
    line = "sweep: %d · %d OK · %d unanchored · %d actionable" % (n, counts["ok"], counts["unanchored"],
                                                                 len(actionable))
    if blind:
        line += " · CRITERION BLIND (zero anchors resolved)"
    size = _size(path) or 0
    return {"present": True, "path": path, "bytes": size, "ceiling_kb": cfg.get("shelf_max_kb"),
            "over_ceiling": size > int(cfg.get("shelf_max_kb") or 0) * 1024, "open_blocks": n,
            "closed_blocks": closed, "counts": counts, "criterion_blind": blind, "line": line,
            "actionable": actionable[:MAX_LIST], "by_symbol": {s: sum(1 for i in items if i["symbol"] == s)
                                                               for s in OPEN_SYMBOLS}}


# ---- the memory index ------------------------------------------------------------------

def _snapshot_path(cfg):
    return os.path.join(cfg["state_dir"], "memory-index.snapshot")


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def write_snapshot(cfg):
    live = _read(cfg["memory_index_path"])
    if live is None:
        return False
    os.makedirs(cfg["state_dir"], mode=0o700, exist_ok=True)
    tmp = _snapshot_path(cfg) + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(live)
    os.replace(tmp, _snapshot_path(cfg))
    return True


def index_diff(cfg, create_if_missing):
    live = _read(cfg["memory_index_path"])
    snap = _read(_snapshot_path(cfg))
    size = len(live.encode("utf-8")) if live is not None else None
    out = {"path": cfg["memory_index_path"], "present": live is not None, "bytes": size,
           "ceiling_kb": cfg.get("index_max_kb"),
           "over_ceiling": bool(size and size > int(cfg.get("index_max_kb") or 0) * 1024)}
    if live is None:
        out.update(changed=None, note="memory index not found")
        return out
    if snap is None:
        if create_if_missing:
            write_snapshot(cfg)
            out.update(changed=False, note="no snapshot yet -- baseline created now")
        else:
            out.update(changed=None, note="no snapshot -- run `session_gather.py snapshot`")
        return out
    if snap == live:
        out.update(changed=False, note="unchanged since the last snapshot")
        return out
    diff = [l for l in difflib.unified_diff(snap.splitlines(), live.splitlines(), lineterm="", n=0)
            if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    out.update(changed=True, added=[l[1:] for l in diff if l.startswith("+")][:MAX_LIST],
               removed=[l[1:] for l in diff if l.startswith("-")][:MAX_LIST],
               note="CHANGED since the last snapshot -- show it to the user before anything else")
    return out


# ---- the rest --------------------------------------------------------------------------

def open_segments(cfg):
    try:
        names = [n for n in os.listdir(cfg["compact_dir"]) if re.match(_reachos.HANDOVER_RE, n)]
    except OSError:
        return {"open": 0, "total": 0, "note": "no compact folder yet"}
    still = [n for n in names if not os.path.exists(os.path.join(cfg["compact_dir"], n + ".closed"))]
    return {"open": len(still), "total": len(names), "oldest_open": sorted(still)[:3]}


def store_state(conn):
    today = _today()
    tasks = _rows(conn, "SELECT id, title, assigned_to, status FROM tasks WHERE status IN ('open','in_progress')"
                        " ORDER BY id LIMIT ?", (MAX_LIST,))
    clocks_due = _rows(conn, "SELECT slug, question, due_on FROM clocks WHERE state = 'armed' AND due_on <= ?"
                             " ORDER BY due_on", (today.isoformat(),))
    clocks_acked = _rows(conn, "SELECT slug, question, acked_at FROM clocks WHERE state = 'acked'")
    due = []
    for r in _rows(conn, "SELECT * FROM routines"):
        last = (r.get("completed_at") or "")[:10]
        try:
            age = (today - datetime.date.fromisoformat(last)).days if last else None
        except ValueError:
            age = None
        if age is None or age >= int(r.get("cadence_days") or 0):
            item = {"id": r["id"], "practice": r["practice"], "days_since_done": age,
                    "autonomy_class": r.get("autonomy_class")}
            if r.get("autonomy_class") == "propose-and-hold" and r.get("last_conclusion"):
                item["last_conclusion"] = r["last_conclusion"]
                item["last_conclusion_at"] = r.get("last_conclusion_at")
            due.append(item)
    return {"open_tasks": tasks, "clocks_due": clocks_due, "clocks_acked_not_retired": clocks_acked,
            "routines_due": due}


def layers(cfg, conn):
    checks = [
        ("memory index", os.path.isfile(cfg["memory_index_path"])),
        ("active shelf", os.path.isfile(cfg["active_path"])),
        ("warm memory folder", os.path.isdir(cfg["warm_memory_dir"])),
        ("store answers", conn is not None and bool(_rows(conn, "SELECT COUNT(*) AS n FROM activity_history"))),
    ]
    ok = sum(1 for _, v in checks if v)
    return {"line": "%d/%d layers OK" % (ok, len(checks)),
            "detail": [{"layer": n, "ok": v} for n, v in checks]}


def session_activity(conn):
    start = _rows(conn, "SELECT occurred_at FROM activity_history WHERE action = 'session_start'"
                        " ORDER BY id DESC LIMIT 1")
    since = start[0]["occurred_at"] if start else (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_action = _rows(conn, "SELECT action, COUNT(*) AS n FROM activity_history WHERE occurred_at >= ?"
                            " GROUP BY action ORDER BY n DESC", (since,))
    tasks = _rows(conn, "SELECT id, title, status FROM tasks WHERE updated_at >= ? ORDER BY id", (since,))
    return {"since": since, "since_source": "last session_start" if start else "last 24 h (no session_start row)",
            "by_action": by_action, "tasks_touched": tasks,
            "nothing_logged": not by_action}


def digest(cfg, mode):
    conn = _ro(cfg["db_path"])
    out = {"mode": mode, "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "project_root": cfg["root"], "layers": layers(cfg, conn), "shelf": sweep(cfg, conn),
           "index": index_diff(cfg, create_if_missing=(mode == "start")),
           "segments": open_segments(cfg), "store": store_state(conn) if conn else {"note": "store unavailable"}}
    if mode == "close":
        out["session"] = session_activity(conn) if conn else {"note": "store unavailable"}
    if conn is not None:
        conn.close()
    return out


def hook_context(d):
    lines = ["[SESSION OPEN] Gathered by session_gather.py. Run the session-start skill to present this "
             "to the user, then stop and wait.",
             "- " + d["layers"]["line"],
             "- " + d["shelf"].get("line", "sweep: n/a")]
    idx = d["index"]
    if idx.get("changed"):
        lines.append("- MEMORY INDEX CHANGED without a recorded close -- show this diff before anything else:")
        lines += ["    + %s" % l for l in idx.get("added", [])]
        lines += ["    - %s" % l for l in idx.get("removed", [])]
    else:
        lines.append("- memory index: %s" % idx.get("note"))
    seg = d["segments"]
    if seg.get("open"):
        lines.append("- %d compaction segment(s) still open (not closed after review)." % seg["open"])
    st = d.get("store") or {}
    for key, label in (("clocks_due", "clocks due"), ("routines_due", "routines due"), ("open_tasks", "open tasks")):
        if isinstance(st.get(key), list):
            lines.append("- %s: %d" % (label, len(st[key])))
    return "\n".join(lines)[:9000]


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    cfg = _reachos.config()
    if mode == "hook":
        try:
            data = json.loads(sys.stdin.read(1_000_000) or "{}")
        except ValueError:
            data = {}
        if isinstance(data, dict) and data.get("source") == "compact":
            return 0
        try:
            ctx = hook_context(digest(cfg, "start"))
            sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                                "additionalContext": ctx}}, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return 0
    if mode in ("start", "close"):
        print(json.dumps(digest(cfg, mode), ensure_ascii=False, indent=2))
        return 0
    if mode == "snapshot":
        ok = write_snapshot(cfg)
        if ok:
            _reachos.log(cfg, "index_snapshot", "memory index snapshot re-baselined")
        print(json.dumps({"snapshot": _snapshot_path(cfg), "written": ok}))
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
