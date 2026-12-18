#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""compact_rehydrate.py -- SessionStart hook (matcher "compact"): re-inject state after compaction.

The session-start event fires again after a compaction, with a source value saying so
(docs/14-runtime-observed.md). That is the only moment to re-inject state into a context that
was just gutted without the process restarting. This hook uses it to inject, as additional
context:

  1. the order to read the active shelf explicitly;
  2. the SEGMENT CLOSE: this session's handovers that have no `.closed` mark yet -- found by
     discovery, not declaration, so a close that failed after one compaction reappears after
     the next -- each with its rule-based pre-triage, and the mandate for the reading agent;
  3. the time of the last reply sent before the compaction (the summary can lag one step
     behind the preserved tail: check it before repeating an answer);
  4. the order to write down at once every pending item marked ONLY IN THIS SUMMARY.

Always exits 0. Decides nothing and blocks nothing.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

MAX_STDIN = 1_000_000
MAX_LISTED = 5
MAX_CONTEXT = 9000


def mandate(cfg):
    return (
        "Mandate for the reading agent (%s, in the background, read-only, returns its result inline): "
        "'Read the handover <path> and the active shelf (%s), in parts if it is refused for size. The "
        "handover is one segment of a session between two compactions. Return six lists, each item with "
        "its time and the sentence that supports it: (1) DECISIONS and rules from the user, as close to "
        "their words as possible, never merging two; (2) PENDING items, with owner and next step; (3) "
        "MEMORY CANDIDATES -- type, one line, and why it matters for future sessions; (4) TASKS to create "
        "or update in the store, with the id when it appears; (5) SHELF ENTRIES TOUCHED -- for each, its "
        "bold title as it stands on the shelf, the CURRENT STATE in one dated sentence, and the next step "
        "with its owner; an entry only mentioned, with no change of state, does not count; (6) "
        "CONTRADICTIONS -- shelf entries whose stated state the segment disproves: title, the shelf "
        "sentence that stopped being true, and the segment sentence that disproves it. Mark the user "
        "correcting the framing (not the content) as [SCOPE]. Write no files, run nothing that changes "
        "state, copy no identifiers, amounts or personal data -- write \"see handover\". Invent nothing: "
        "if a list is empty, say it is empty.'"
        % (cfg.get("memory_agent") or "the memory agent", cfg["active_path"])
    )


def last_reply(transcript_path):
    """Timestamp of the last assistant text message BEFORE the last compaction boundary."""
    last, before_boundary = None, None
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                if o.get("subtype") == "compact_boundary" or o.get("type") == "compact_boundary":
                    before_boundary = last
                    continue
                if o.get("type") == "assistant":
                    for b in (o.get("message") or {}).get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "text" and (b.get("text") or "").strip():
                            last = o.get("timestamp")
                            break
    except OSError:
        return None
    return before_boundary or last


def handovers(cfg, session_id):
    """(most recent, still open) for this session; open = no `<name>.closed` next to it."""
    folder = cfg["compact_dir"]
    prefix = _reachos.sid8(session_id) + "_"
    try:
        names = sorted(n for n in os.listdir(folder)
                       if n.startswith(prefix) and re.match(_reachos.HANDOVER_RE, n))
    except OSError:
        return None, []
    paths = [os.path.join(folder, n) for n in names]
    still_open = [p for p in paths if not os.path.exists(p + ".closed")]
    return (paths[-1] if paths else None), still_open


def pretriage(cfg, still_open):
    """Best effort: run `segment_close.py triage` on each listed handover that lacks one."""
    tool = os.path.join(cfg["tools_dir"], "segment_close.py")
    done = set()
    for p in still_open[:MAX_LISTED]:
        if not os.path.exists(p + ".triaged") and os.path.isfile(tool):
            try:
                subprocess.run([sys.executable, tool, "triage", p], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10, check=False)
            except Exception:
                pass
        if os.path.exists(p + ".triaged"):
            done.add(p)
    return done


def build(cfg, data):
    session_id = str(data.get("session_id") or "no-session")
    tp = data.get("transcript_path")
    reply = last_reply(tp) if isinstance(tp, str) and tp.endswith(".jsonl") and os.path.isfile(tp) else None
    recent, still_open = handovers(cfg, session_id)
    triaged = pretriage(cfg, still_open)
    tool = os.path.join(cfg["tools_dir"], "segment_close.py")
    lines = [
        "[COMPACT] This session was just compacted. Before acting on the summary:",
        "1. Read the active shelf: %s" % cfg["active_path"],
        "2. SEGMENT CLOSE. Most recent handover: %s"
        % (recent or "NOT FOUND -- the PreCompact hook did not write one; trust the summary less"),
    ]
    if still_open:
        lines.append("   Open segments in this session (%d, oldest first):" % len(still_open))
        lines += ["   - %s  (%s)" % (p, ("pre-triage: %s.triaged" % p) if p in triaged else "no pre-triage")
                  for p in still_open[:MAX_LISTED]]
        if len(still_open) > MAX_LISTED:
            lines.append("   - (+%d older ones in the same folder)" % (len(still_open) - MAX_LISTED))
        lines += [
            "   Answer the user FIRST; then, for each open segment, launch one reading agent in the background,"
            " with the handover PATH in its prompt.",
            "   " + mandate(cfg),
            "   The .triaged file is a rule-based PRE-TRIAGE (automatic, no model): hand it to the agent as hints"
            " to check against the handover, never as a finished list. An empty list there proves nothing.",
            "   With what the agent returns: check EACH item against disk (shelf, store, memories) and write only"
            " what is missing. Lists (5) and (6): REPLACE the entry's state on the shelf with the dated sentence"
            " and next step (keep the title), and fix each contradiction in the SAME close.",
            "   ONLY AFTER that review: python3 %s close <handover> --acts \"<one line per act: what was written"
            " and where, or 'nothing to write'>\" -- it logs segment_closed and only then writes the mark." % tool,
            "   If the close does not run, do NOT create the mark by hand: the segment reappears at the next"
            " compaction, which is the safe direction.",
        ]
    else:
        lines.append("   No open segments in this session.")
    lines += [
        "3. The last reply sent before the compaction was at %s (UTC). If the summary says something is "
        "'still to answer' from before that time, check the preserved tail before repeating it."
        % (reply or "unknown time"),
        "4. Pending items marked ONLY IN THIS SUMMARY: write them to disk now (shelf, store or memory),"
        " without waiting for the agent in step 2.",
    ]
    return "\n".join(lines)[:MAX_CONTEXT], recent, still_open, reply


def main():
    try:
        data = json.loads(sys.stdin.read(MAX_STDIN) or "{}")
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    cfg = _reachos.config()
    context, recent, still_open, reply = build(cfg, data)
    out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
    try:
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    except Exception:
        pass
    _reachos.log(cfg, "compact_rehydrated", "SessionStart compact %s: handover=%s open_segments=%d last_reply=%s"
                 % (_reachos.sid8(data.get("session_id") or ""), "yes" if recent else "NO",
                    len(still_open), reply or "?"))
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
