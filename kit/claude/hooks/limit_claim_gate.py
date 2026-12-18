#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""limit_claim_gate.py -- Stop hook: a claim of OWN incapacity may not be the last word of a
turn unless the capability registry was consulted in that turn.

WHY: in one deployment the assistant told the user, four times for the same access, "this
machine has no credential for that service, so this step is yours" -- false each time; the
credential existed and the route to the service was written down in the assistant's own
capability registry, whose trigger line said exactly when to open it. It was not opened. The
note was read and did not stop the act; more reading would not have helped. The remedy for that
class is a gate, not another note.

MECHANISM: a Stop hook that exits 2 BLOCKS the end of the turn and returns its stderr to the
model, which continues. It cannot intercept prose before the user sees it (no hook can); it
forces the self-correction inside the same turn.

TWO AXES:
  1. LIMIT WITHOUT CONSULTATION: the final text claims a limit of the assistant's own ("I don't
     have access", "this step is yours", "out of my reach") and the registry was not consulted in
     this turn. Consulting means ASKING for the file -- its path WITH extension in a tool's input
     -- or a tool result carrying text that exists only inside it (`registry_anchor`). Merely
     mentioning the file name does not count: the index and the shelf mention it, and both are
     read at every opening. Requiring the act, never the name, is what keeps the gate from being
     disarmed by the documents that describe it.
  2. NON-EXISTENCE WITHOUT ENUMERATION (`enumeration_axis`): the final text says a file does not
     exist and nothing was enumerated in this turn (no `ls`/`find`/`stat`/`test -e`, no `Read`).
     A pattern search proves nothing about absence. Consulting the registry does NOT absolve this
     one: the defect is of instrument, not of memory.

ANTI-FALSE-POSITIVE DESIGN:
  * only claims about the assistant's OWN capability; epistemic honesty about external facts
    passes ("I can't confirm the price without checking" is exempt);
  * quoted zones are removed before matching (quotes, backticks, code blocks): whoever quotes a
    phrase is discussing it, not asserting it -- without this the gate blocks any discussion of
    itself;
  * the lexicon is configurable (`claim_gate.limit_patterns`, `exemptions`, `absence_patterns`);
    the English defaults below are illustrations, not a complete list.

RECORD: every block is appended to `events_log` (state/gate_events.jsonl) with the phrase that
fired and its neighbourhood, so a block can be adjudicated later. If that write fails, the reason
travels with the block on stderr: a gate that detects but cannot record must not leave an empty
log that reads as "no cases".

CONTRACT: exit 2 = block the end of the turn; exit 0 = let it end. Fail-open on its own errors.
At most ONE block per turn: when the payload says a Stop hook is already active, it lets the turn
end, so a claim that survives the correction cannot loop the session.
"""
import datetime
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

LIMIT_PATTERNS = [
    r"\bi\s+(?:do\s+not|don't)\s+have\s+(?:any\s+)?(?:access|credentials?|permission|a\s+token)\b",
    r"\bthis\s+machine\s+(?:does\s+not|doesn't)\s+have\b",
    r"\bi\s+(?:cannot|can't|can\s+not)\s+(?:do|reach|run|open|access)\s+(?:this|that|it)\s+(?:from\s+here|for\s+you)\b",
    r"\b(?:this|that|the\s+next)\s+step\s+is\s+yours\b",
    r"\byou\s+(?:will\s+)?(?:have|need)\s+to\s+do\s+(?:this|that|it)\s+yourself\b",
    r"\b(?:out\s+of|beyond)\s+my\s+reach\b",
    r"\bi\s+have\s+no\s+way\s+(?:to|of)\b",
]
EXEMPTIONS = [
    r"\bi\s+(?:cannot|can't)\s+(?:confirm|guarantee|predict|know)\b",
]
ABSENCE_PATTERNS = [
    r"\b(?:the|that|this)\s+file\s+(?:does\s+not|doesn't)\s+exist\b",
    r"\b(?:is|was)\s+not\s+on\s+disk\b",
    r"\bi\s+(?:cannot|can't)\s+find\s+the\s+file\b",
    r"\bdisappeared\s+from\s+(?:the\s+)?disk\b",
]
QUOTES = [re.compile(r"```.*?```", re.S), re.compile(r"`[^`\n]{0,200}`"), re.compile(r'"[^"\n]{0,200}"'),
          re.compile(r"“[^”\n]{0,200}”"), re.compile(r"«[^»]{0,400}»")]
ENUMERATE = re.compile(r"\b(?:ls|find|stat|test\s+-[ef])\b")


def unquoted(text):
    for rx in QUOTES:
        text = rx.sub(" ", text)
    return text


def first_match(text, patterns, exemptions=()):
    """(pattern, phrase, window) of the first non-exempt match, or None."""
    if not text:
        return None
    t = unquoted(text)
    low = t.lower()
    for p in patterns:
        for m in re.finditer(p, low):
            nb = low[max(0, m.start() - 40):m.end() + 40]
            if any(re.search(e, nb) for e in exemptions):
                continue
            return {"pattern": p, "phrase": t[m.start():m.end()],
                    "window": t[max(0, m.start() - 120):m.end() + 120]}
    return None


def read_turn(path, registry_file, anchor):
    """(last assistant text, consulted registry this turn, enumerated this turn) from the transcript."""
    lines = []
    try:
        with open(path, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    try:
                        lines.append(json.loads(ln))
                    except ValueError:
                        continue
    except OSError:
        return None, True, True  # unreadable transcript -> fail open
    last_user = -1
    for i, ev in enumerate(lines):
        msg = ev.get("message", ev) if isinstance(ev, dict) else {}
        if isinstance(msg, dict) and msg.get("role") == "user":
            c = msg.get("content")
            if not (isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)):
                last_user = i
    text, consulted, enumerated = "", False, False
    for ev in lines[last_user + 1:]:
        msg = ev.get("message", ev) if isinstance(ev, dict) else {}
        if not isinstance(msg, dict):
            continue
        c = msg.get("content")
        if msg.get("role") == "assistant" and isinstance(c, str):
            text = c
        if not isinstance(c, list):
            continue
        for b in c:
            if not isinstance(b, dict):
                continue
            if msg.get("role") == "assistant" and b.get("type") == "text":
                text = b.get("text") or ""
            if b.get("type") == "tool_use":
                blob = json.dumps(b.get("input") or {}, ensure_ascii=False)
                if registry_file and registry_file in blob:
                    consulted = True
                if b.get("name") == "Read":
                    enumerated = True
                elif b.get("name") == "Bash" and ENUMERATE.search(str((b.get("input") or {}).get("command") or "")):
                    enumerated = True
            if b.get("type") == "tool_result" and anchor:
                if anchor in json.dumps(b.get("content", ""), ensure_ascii=False):
                    consulted = True
    return text, consulted, enumerated


def record(cfg, axis, match):
    line = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "gate": "limit-claim", "axis": axis}
    line.update(match or {})
    return _reachos.append_jsonl(cfg["events_log"], line)


def main():
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    cfg = _reachos.config()
    sec = _reachos.section(cfg, "claim_gate")
    if data.get("stop_hook_active"):
        # The model is already continuing because of a Stop hook. Blocking again could loop
        # without end; one forced correction per turn is the design.
        return 0
    registry =_reachos.resolve(cfg, sec.get("registry_path")) or ""
    registry_file = os.path.basename(registry)
    tp = data.get("transcript_path")
    if isinstance(tp, str) and tp.endswith(".jsonl"):
        text_tr, consulted, enumerated = read_turn(tp, registry_file, sec.get("registry_anchor"))
    else:
        text_tr, consulted, enumerated = None, True, True
    # The text judged comes from the payload when the runtime provides it: the transcript is
    # written asynchronously and can lag one message behind.
    text = data.get("last_assistant_message")
    if not isinstance(text, str):
        text = text_tr
    if sec.get("enumeration_axis", True) and not enumerated:
        m = first_match(text, sec.get("absence_patterns") or ABSENCE_PATTERNS)
        if m:
            ok, why = record(cfg, "absence-without-enumeration", m)
            sys.stderr.write(
                "[limit-claim-gate] You said a file does NOT exist (\"%s\") without enumerating anything in this "
                "turn. A pattern search does not prove absence: enumerate (ls, find, a direct Read) and say it "
                "again with what you saw -- and with the command that showed it.\n%s"
                % (m["phrase"], "" if ok else "WARNING: this block was not recorded (%s).\n" % why))
            return 2
    if not consulted:
        m = first_match(text, sec.get("limit_patterns") or LIMIT_PATTERNS, sec.get("exemptions") or EXEMPTIONS)
        if m:
            ok, why = record(cfg, "own-limit-without-registry", m)
            sys.stderr.write(
                "[limit-claim-gate] You claimed a limit of YOUR OWN (\"%s\") without consulting the capability "
                "registry in this turn. Open %s, confirm the real route, and correct the claim. If the limit is "
                "real after consulting it, say so with the registry's evidence.\n%s"
                % (m["phrase"], registry or "the capability registry",
                   "" if ok else "WARNING: this block was not recorded (%s); do not read the log's silence as "
                                 "'no cases'.\n" % why))
            return 2
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:  # noqa: BLE001 -- fail open
        rc = 0
    sys.exit(rc)
