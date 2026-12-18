#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""precompact_handover.py -- PreCompact hook: save the segment before compaction rewrites it.

WHY: compaction discards most of the context and keeps a summary plus a short tail
(docs/14-runtime-observed.md). Anything said only in the discarded part -- a decision, a
correction, a pending step -- survives only if the summary happened to keep it. This hook
writes a HANDOVER file first, so that nothing depends on the summary alone.

WHAT IT DOES, before every compaction (manual or automatic):
  1. Writes <compact_dir>/<sid8>_<UTC>.md, mode 0600, with the SEGMENT since the previous
     compaction: the user's messages verbatim, the conversation (user and assistant text, no
     tool output), and the files written, marking scratch/temporary paths as ephemeral.
  2. Logs `compact_handover` to the store (counts only, never content).
  3. Prints instructions for the summary on stdout. On the observed host, the stdout of a
     PreCompact hook that exits 0 is used as extra instructions for the compaction.

WHAT IT NEVER DOES:
  * Never blocks: always exits 0 and never prints a block decision. A compaction that cannot
    happen can leave a session stuck at a full window.
  * Reads nothing but this session's own transcript; no network; deletes nothing.

PRIVACY PROPERTY: the handover holds the user's words verbatim. It is created 0600 inside a
0700 folder, and the instructions tell the summary not to copy identifiers out of it. Keep the
compact folder out of version control and out of any synced or shared location.
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

MAX_STDIN = 1_000_000
MAX_MSGS = 60
MAX_MSG_CHARS = 2000
MAX_TURN_CHARS = 6000
MAX_CONVERSATION = 400_000
MAX_STDOUT = 9000
EPHEMERAL = ("/tmp/", "/private/tmp/", "/var/tmp/")
INJECTED = ("<system-reminder", "<command-", "<local-command", "Caveat:", "<task-notification",
            "[SYSTEM NOTIFICATION", "<agent-message")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def user_text(entry):
    """Text typed by the user, or None (tool results, meta records, injected reminders)."""
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isCompactSummary"):
        return None
    content = (entry.get("message") or {}).get("content")
    parts = []
    if isinstance(content, str):
        parts.append(content)
    elif isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                return None
            if b.get("type") == "text":
                parts.append(b.get("text") or "")
    text = "\n".join(p for p in parts if p).strip()
    if not text or text.startswith(INJECTED):
        return None
    return text


def queued_text(entry):
    """A user message typed DURING a turn. Some builds record it as an attachment of kind
    `queued_command` rather than as a user entry; only the human-origin prompt form counts."""
    if entry.get("type") != "attachment" or entry.get("isMeta"):
        return None
    a = entry.get("attachment")
    if not isinstance(a, dict) or a.get("type") != "queued_command":
        return None
    if a.get("commandMode") != "prompt" or (a.get("origin") or {}).get("kind") != "human":
        return None
    p = a.get("prompt")
    if isinstance(p, list):
        p = "\n".join(b.get("text") or "" for b in p if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(p, str) or not p.strip() or p.strip().startswith(INJECTED):
        return None
    return p.strip()


def read_segment(path):
    """Entries since the last compaction boundary. Tolerates a torn last line."""
    entries = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                if o.get("subtype") == "compact_boundary" or o.get("type") == "compact_boundary":
                    entries = []
                    continue
                entries.append(o)
    except OSError:
        return []
    return entries


def clean_path(p):
    """A file path as it may be shown: no line breaks or other control characters, so that a
    path cannot add lines of its own to the handover or to the summary instructions."""
    return "".join(c if (c.isprintable() and c not in "\r\n\t") else "?" for c in p)


def extract(entries):
    msgs, written, conversation = [], [], []
    for o in entries:
        when = str(o.get("timestamp") or "")[:19]
        t = user_text(o)
        if t is None:
            t = queued_text(o)
        if t is not None:
            msgs.append((when, t))
            conversation.append((when, "user", t))
        if o.get("type") == "assistant" and not o.get("isMeta"):
            texts = []
            for b in (o.get("message") or {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") in WRITE_TOOLS:
                    p = (b.get("input") or {}).get("file_path")
                    if isinstance(p, str):
                        p = clean_path(p)
                        if p not in written:
                            written.append(p)
                elif b.get("type") == "text" and (b.get("text") or "").strip():
                    texts.append(b["text"].strip())
            if texts:
                conversation.append((when, "assistant", "\n\n".join(texts)))
    return msgs, written, conversation


def trimmed_conversation(conversation):
    """Each turn cut to MAX_TURN_CHARS, the whole to MAX_CONVERSATION, keeping the MOST RECENT."""
    blocks, total = [], 0
    for when, who, text in reversed(conversation):
        body = text if len(text) <= MAX_TURN_CHARS else text[:MAX_TURN_CHARS] + " [...cut]"
        block = "### %s · %s\n\n%s\n" % (when or "no time", who, body)
        if total + len(block) > MAX_CONVERSATION:
            break
        blocks.append(block)
        total += len(block)
    blocks.reverse()
    return blocks, len(conversation) - len(blocks)


def write_handover(cfg, session_id, trigger, msgs, written, conversation):
    folder = cfg["compact_dir"]
    os.makedirs(folder, mode=0o700, exist_ok=True)
    try:
        os.chmod(folder, 0o700)  # a folder that already existed keeps its old mode otherwise
    except OSError:
        pass
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    target = os.path.join(folder, "%s_%s.md" % (_reachos.sid8(session_id), stamp))
    shown = msgs[-MAX_MSGS:]
    lines = [
        "# Compaction handover -- session %s" % session_id,
        "",
        "- written: %s UTC · trigger: %s" % (stamp, trigger),
        "- user messages in this segment: %d (shown: the last %d, each up to %d characters)"
        % (len(msgs), len(shown), MAX_MSG_CHARS),
        "- WARNING: verbatim text. Identifiers, amounts and personal data do not travel from here into "
        "memories, the shelf, tasks or summaries.",
        "- The segment is closed when `<this file>.closed` exists next to it.",
        "",
        "## User messages (verbatim)",
        "",
    ]
    for when, text in shown:
        body = text if len(text) <= MAX_MSG_CHARS else text[:MAX_MSG_CHARS] + " [...cut]"
        lines += ["### %s" % (when or "no time"), "", body, ""]
    blocks, omitted = trimmed_conversation(conversation)
    lines += ["## Conversation (user and assistant, in order; no tool output)", ""]
    if omitted:
        lines += ["- %d older turns omitted by the %d-character ceiling." % (omitted, MAX_CONVERSATION), ""]
    lines += blocks if blocks else ["- none", ""]
    lines += ["## Files written in this segment", ""]
    for p in written:
        mark = " -- EPHEMERAL (temporary path): move it somewhere durable if it must stay" \
            if p.startswith(EPHEMERAL) else ""
        lines.append("- `%s`%s" % (p, mark))
    if not written:
        lines.append("- none")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return target


def instructions(cfg, target, n_msgs, written):
    ephemeral = [p for p in written if p.startswith(EPHEMERAL)]
    parts = [
        "INSTRUCTIONS FOR THIS SUMMARY (PreCompact hook):",
        "1. Write the summary in %s." % cfg.get("summary_language", "English"),
        "2. Section 'Decisions and rules from the user': every decision, authorisation, refusal, rule or "
        "correction the user gave in this segment, as close to their words as possible, with the time. "
        "Never merge two decisions into one. Identifiers, amounts and personal data do NOT go in: write "
        "'see handover' instead.",
        "3. Section 'Pending': every step not yet done, with its owner (assistant, user or agent) and where "
        "it is recorded: 'on disk: <file or table>' or 'ONLY IN THIS SUMMARY -- write it down on resume'.",
        "4. Section 'Already answered': the last thing said to the user. Do not write 'still to answer' about "
        "something the conversation already answered.",
        "5. Add no rule, conclusion or norm that was not stated in the conversation.",
        "6. End the summary with these two lines, exactly:",
        "   'Handover (user messages verbatim): %s'" % (target or "NOT WRITTEN -- see activity log"),
        "   'On resume: read %s and write down every pending item marked ONLY IN THIS SUMMARY.'"
        % cfg["active_path"],
        "",
        "Measured by the hook: %d user messages in this segment; %d files written." % (n_msgs, len(written)),
    ]
    if ephemeral:
        parts.append("Files that exist only in temporary paths -- list them as pending if they must stay:")
        parts += ["- %s" % p for p in ephemeral[:30]]
    return "\n".join(parts)[:MAX_STDOUT]


def main():
    try:
        data = json.loads(sys.stdin.read(MAX_STDIN) or "{}")
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    cfg = _reachos.config()
    session_id = str(data.get("session_id") or "no-session")
    trigger = str(data.get("trigger") or "?")
    tp = data.get("transcript_path")
    msgs, written, conversation, target = [], [], [], None
    try:
        if isinstance(tp, str) and tp.endswith(".jsonl") and os.path.isfile(tp):
            msgs, written, conversation = extract(read_segment(tp))
        target = write_handover(cfg, session_id, trigger, msgs, written, conversation)
    except Exception:
        target = None
    _reachos.log(cfg, "compact_handover",
                 "PreCompact %s trigger=%s: %d user messages, %d files written; handover %s"
                 % (_reachos.sid8(session_id), trigger, len(msgs), len(written),
                    "written" if target else "NOT WRITTEN"))
    try:
        sys.stdout.write(instructions(cfg, target, len(msgs), written) + "\n")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
