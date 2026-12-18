#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""tool_trail.py -- PostToolUse (every tool): a crash-resilient trail, and tool errors in the store.

TWO JOBS, both best effort:

  1. TRAIL. Keeps the last tool calls of the session (time, tool, and the file path when there is
     one -- never command text or content) and, every `trail.every` calls, rewrites
     `state/sessions/<sid8>-recent.md`. When a session dies abruptly (a dropped connection, a
     crashed terminal), the next session reads that file and knows what the dead one was doing
     in its last minutes. It complements the session log convention: the log carries intent,
     written on purpose; the trail carries activity, written passively.
  2. ERRORS. When a tool result reports an error, it logs `tool_error` to the store with the tool
     name and the first characters of the error, scrubbed of control characters. Errors that
     only scroll past are errors nobody counts.

NEVER BLOCKS: always exits 0 and writes nothing to stdout. Cost per call: one small JSON read and
write; the Markdown file is rewritten only every N calls.
"""
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

MAX_STDIN = 4_000_000
KEEP = 30


def clean(s, n):
    s = "".join(c if c.isprintable() else " " for c in str(s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def error_text(tr):
    if isinstance(tr, dict):
        if tr.get("is_error") or tr.get("isError"):
            return clean(tr.get("content") or tr.get("error") or "error", 200)
        if isinstance(tr.get("error"), str) and tr["error"].strip():
            return clean(tr["error"], 200)
    return None


def main():
    try:
        data = json.loads(sys.stdin.read(MAX_STDIN) or "{}")
    except ValueError:
        return
    if not isinstance(data, dict):
        return
    cfg = _reachos.config()
    sec = _reachos.section(cfg, "trail")
    sid = _reachos.sid8(data.get("session_id") or "no-session")
    folder = _reachos.resolve(cfg, sec.get("dir") or "state/sessions")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    state_path = os.path.join(folder, sid + ".trail.json")
    try:
        with open(state_path, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {"count": 0, "calls": []}
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    target = ti.get("file_path") or ti.get("notebook_path") or ""
    st["count"] = int(st.get("count") or 0) + 1
    st["calls"] = (st.get("calls") or [])[-(KEEP - 1):] + [
        [time.strftime("%Y-%m-%dT%H:%M:%S"), clean(data.get("tool_name"), 40), clean(target, 200)]]
    tmp = state_path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, state_path)
    every = max(1, int(sec.get("every") or 5))
    if st["count"] % every == 0:
        lines = ["# Recent activity -- session %s" % sid, "",
                 "- written: %s (every %d tool calls; %d calls so far)" % (time.strftime("%Y-%m-%dT%H:%M:%S"),
                                                                        every, st["count"]),
                 "- passive trail: what was done, not why. If this session died abruptly, read this,"
                 " then the session log of the work in flight.", ""]
        lines += ["- %s · %s%s" % (t, name, (" · `%s`" % p) if p else "") for t, name, p in st["calls"]]
        md = os.path.join(folder, sid + "-recent.md")
        fd = os.open(md + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(md + ".tmp", md)
    err = error_text(data.get("tool_response"))
    if err:
        _reachos.log(cfg, "tool_error", "%s %s: %s" % (sid, clean(data.get("tool_name"), 40), err), "tool")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        pass
    sys.exit(0)
