#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""shelf_glyph_gate.py -- PreToolUse (Write|Edit) on the active shelf: refuse a bare in-flight
glyph in the MIDDLE of a line.

WHAT IT PREVENTS: the shelf sweep (tools/session_gather.py) opens an entry when a line STARTS with
a state glyph. A glyph in the middle of a line opens nothing, so that item becomes invisible: it
is not classified, not counted, and can never be actionable. Measured on one live shelf: ten such
glyphs on eight lines; unpacking them raised the entries from 41 to 46 -- five real work items
had been hidden by sharing a line with another.

WHY A GATE AND NOT A CONVENTION: it was a convention first, and nothing enforced it. The
recurrence classifier of the deployment it comes from said, on the same day and about two misses:
"the note was read and did not stop the act; more reading would not help; make it a gate."

TWO SPELLINGS, and the distinction is mechanical on purpose:
  entry  -> the glyph at the START of the line, bare        (opens a block, is counted)
  prose  -> the glyph between backticks                      (quoted, ignored)
A mention in prose is not an entry. Without that distinction the counter can never reach zero
(any document that talks about "in-flight blocks" would count), and a counter that cannot reach
zero cannot be an alarm.

WHAT IT JUDGES: only the lines the write ADDS, for the same reason as the language gate.
SCOPE: one glyph (`shelf_gate.glyph`, default the in-flight hourglass) on one file (`active_path`).
A misplaced "closed" glyph loses a closed item; a misplaced in-flight glyph loses PENDING work.
The narrow scope is chosen and declared; widen it if another glyph shows the same packing.

ESCAPE, declared and traced: a line in the delta with [GLYPH-OVR: <reason>] lets the whole delta
through and the reason goes to stderr. A gate on every shelf write without a valve is paid for
in blocked sessions; the valve leaves a trace, which is what makes it auditable.

CONTRACT: exit 0 = let through; exit 2 = refuse, stderr to the model; fail-open on anything else.
"""
import difflib
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

TICK = re.compile(r"`[^`\n]*`")
OVR = re.compile(r"\[GLYPH-OVR:\s*([^\]]{3,120})\]")


def after_write(ti, path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""
    if ti.get("content") is not None:
        return before, str(ti["content"])
    new, old = ti.get("new_string"), ti.get("old_string")
    if new is None:
        return before, None
    if before and old:
        return before, before.replace(old, new, 1)
    return before, new


def bare_mid_line(line, glyph):
    """How many bare glyphs on this line open nothing."""
    bare = TICK.sub("", line)
    n = bare.count(glyph)
    if n == 0:
        return 0
    opens = re.match(r"^[^\w\n%s]*%s" % (re.escape(glyph), re.escape(glyph)), bare)
    return n - 1 if opens else n


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return 0
    try:
        cfg = _reachos.config()
        glyph = _reachos.section(cfg, "shelf_gate").get("glyph") or "⏳"
        ti = data.get("tool_input") or {}
        path = ti.get("file_path") or ""
        if not path or os.path.realpath(path) != os.path.realpath(cfg["active_path"]):
            return 0
        before, after = after_write(ti, path)
        if after is None:
            return 0
        added = [l[2:] for l in difflib.ndiff((before or "").splitlines(), after.splitlines()) if l.startswith("+ ")]
        if not added:
            return 0
        m = OVR.search("\n".join(added))
        if m:
            sys.stderr.write("[shelf-glyph-gate] override accepted: %s\n" % m.group(1).strip()[:120])
            return 0
        bad = [(i, l) for i, l in enumerate(added, 1) if bare_mid_line(l, glyph) > 0]
        if not bad:
            return 0
        sys.stderr.write(
            "[shelf-glyph-gate] REFUSED: %d added line(s) with a bare %s in the middle of the line.\n"
            "  The sweep opens an entry only when a line STARTS with the glyph; in the middle the item is "
            "invisible.\n  Two spellings, your choice:\n"
            "    entry -> put %s at the START of its own line\n"
            "    prose -> write `%s` between backticks (ignored on purpose)\n" % (len(bad), glyph, glyph, glyph))
        for i, l in bad[:5]:
            sys.stderr.write("  delta L%d: %s\n" % (i, l.strip()[:110]))
        sys.stderr.write("  Valve, if it is legitimate: [GLYPH-OVR: <reason>] in the delta itself.\n")
        return 2
    except Exception:  # noqa: BLE001 -- fail open
        return 0


if __name__ == "__main__":
    sys.exit(main())
