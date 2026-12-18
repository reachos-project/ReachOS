#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""segment_gate.py -- OPTIONAL. Hold the tools until the reading agent of each segment is launched.

WHY IT EXISTS: compact_rehydrate.py tells the coordinator to launch a reading agent for every
open segment. In one deployment that instruction alone was not enough -- eight consecutive
segments were left unclosed with the reminder present each time. A reminder informs; this gate
holds. Install it LAST, and only once the three compaction pieces have been proven to work.

TWO MODES, ONE FILE:
  pre   (PreToolUse, matcher "*"): if this session has segments with no `.closed` mark and no
        valid `.launched` mark, DENY every tool outside the free list, naming each segment.
  post  (PostToolUse, matcher "Agent|Task"): if the agent's prompt quotes the path of one of this
        session's handovers, write `<handover>.launched`. That mark opens the gate.

A `.launched` mark older than `launched_ttl_hours` with no `.closed` stops counting: a segment
launched and then forgotten holds the tools again.

OFF UNTIL ARMED: the gate does nothing until `segment_gate.since` is set in .claude/reachos-kit.json
(UTC, form YYYYMMDDTHHMMSS). Only handovers written after that moment count, so turning it on
never asks you to read a backlog from before it existed.

FAILS OPEN: any exception lets the call through. A broken gate must not stop the whole session.
ESCAPE FROM OUTSIDE THE SESSION: if the gate ever holds tools you need to disarm it, edit
.claude/reachos-kit.json in any editor and set `segment_gate.since` to null, or delete the two
segment-gate entries from .claude/settings.json. Neither needs a tool inside the session.
Note that the gate applies to the session, so a sub-agent of the same session that uses a
non-free tool is held too until the segment's agent is launched. Reading agents only need Read.
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

MAX_STDIN = 2_000_000
MAX_LISTED = 8
SINCE_RE = re.compile(r"^\d{8}T\d{6}$")


def _handovers(cfg, session_id):
    folder = cfg["compact_dir"]
    prefix = _reachos.sid8(session_id) + "_"
    try:
        names = sorted(n for n in os.listdir(folder) if n.startswith(prefix) and re.match(_reachos.HANDOVER_RE, n))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names]


def held(cfg, session_id, now=None):
    gate = cfg.get("segment_gate") or {}
    since = gate.get("since")
    if not isinstance(since, str) or not SINCE_RE.match(since):
        return []  # not armed
    ttl = float(gate.get("launched_ttl_hours") or 4) * 3600
    now = time.time() if now is None else now
    out = []
    for p in _handovers(cfg, session_id):
        if os.path.basename(p)[9:24] < since:
            continue
        if os.path.exists(p + ".closed"):
            continue
        mark = p + ".launched"
        if os.path.exists(mark) and now - os.path.getmtime(mark) < ttl:
            continue
        out.append(p)
    return out


def mode_pre(cfg, data):
    free = set((cfg.get("segment_gate") or {}).get("free_tools") or [])
    if str(data.get("tool_name") or "") in free:
        return None
    session_id = str(data.get("session_id") or "")
    if not session_id:
        return None
    pending = held(cfg, session_id)
    if not pending:
        return None
    listing = "\n".join("  - %s%s" % (p, "  (pre-triage: %s.triaged)" % p if os.path.exists(p + ".triaged") else "")
                        for p in pending[:MAX_LISTED])
    if len(pending) > MAX_LISTED:
        listing += "\n  - (+%d)" % (len(pending) - MAX_LISTED)
    ttl = (cfg.get("segment_gate") or {}).get("launched_ttl_hours") or 4
    reason = ("[SEGMENT] %d segment(s) of this session not yet handed to a reading agent. Tools are held until "
              "you launch one per segment (%s, in the background, with the handover PATH in the prompt and the "
              "mandate from the compaction notice). Free meanwhile: %s.\n%s\n"
              "Launching opens the gate for %sh; after that, with no `.closed` mark, it holds again."
              % (len(pending), cfg.get("memory_agent") or "the memory agent", ", ".join(sorted(free)), listing, ttl))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _leaves(obj, out, depth=0):
    """Every string inside the decoded tool_input, at any depth."""
    if depth > 20:
        return out
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _leaves(v, out, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _leaves(v, out, depth + 1)
    return out


def _forms(s):
    """The spellings under which one path can appear in a prompt: as written, case- and
    separator-normalised for this OS, and with forward slashes."""
    return {s, os.path.normcase(s), s.replace("\\", "/"), os.path.normcase(s).replace("\\", "/")}


def names_handover(path, leaves):
    """True if any decoded string of the tool input contains the handover path.

    The comparison is made on DECODED strings, never on the JSON text: in the JSON encoding a
    path holding a quote or a backslash (every Windows path) is escaped, and a raw substring
    test would never match -- the gate would then stay shut for the whole session.
    """
    wanted = _forms(path)
    for leaf in leaves:
        have = _forms(leaf)
        if any(w and w in h for w in wanted for h in have):
            return True
    return False


def mode_post(cfg, data):
    if str(data.get("tool_name") or "") not in ("Agent", "Task"):
        return None
    session_id = str(data.get("session_id") or "")
    if not session_id:
        return None
    leaves = _leaves(data.get("tool_input") or {}, [])
    for p in _handovers(cfg, session_id):
        if names_handover(p, leaves) and not os.path.exists(p + ".closed"):
            fd = os.open(p + ".launched", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
    return None


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.read(MAX_STDIN) or "{}")
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    cfg = _reachos.config()
    out = mode_pre(cfg, data) if mode == "pre" else mode_post(cfg, data) if mode == "post" else None
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
