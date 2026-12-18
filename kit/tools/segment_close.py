#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""segment_close.py -- the MECHANICAL parts of closing a compaction segment.

A "segment" is the stretch of conversation between two compactions. precompact_handover.py
saves it as a handover file; this tool marks what happened to it. Two marks, and the
difference between them is the point:

  <handover>.triaged  AUTOMATIC. Written right after compaction (compact_rehydrate.py calls
                      `triage`). A rule-based pre-triage, no model involved: HINTS for whoever
                      reads the handover. It closes nothing.
  <handover>.closed   ONLY after a person-or-coordinator review of the handover. `close` logs
                      `segment_closed` to the store FIRST and writes the mark only if that worked:
                      no log, no mark -- the segment reappears at the next compaction. That is the
                      safe direction for a failure.

What it does NOT do, on purpose: launch the reading agent (a script cannot), decide what goes
into the shelf, memories or store. That review belongs to the coordinator.

usage:
  python3 tools/segment_close.py triage <handover.md>
  python3 tools/segment_close.py close  <handover.md> --acts "<one line per act, or 'nothing to write'>"
  python3 tools/segment_close.py status [<sid8>]
exit: 0 done (or already done) | 1 refused or failed | 2 usage.

The triage lexicon is English by default. To use another language, set "triage_lexicon" in
.claude/reachos-kit.json: an object mapping decisions / pending / memory / scope to Python regexes.
"""
import datetime
import os
import re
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

MAX_HANDOVER = 2_000_000
MAX_ITEM = 160
MAX_ACTS = 4000

LEXICON = {
    "decisions": r"\b(approved?|go ahead|confirm(?:ed)?|decided?|i want|i prefer|don'?t|never|always|"
                 r"from now on|rule|authori[sz]e|refuse|cancel|drop it|ship it)\b",
    "pending": r"\b(pending|to do|todo|still (?:to|need)|next step|later|tomorrow|after the|waiting|blocked on)\b",
    "memory": r"\b(remember (?:this|that)|note this|learn this|from now on|whenever|every time)\b",
    "scope": r"\b(not what i asked|that'?s not it|i already said|why are you|stop (?:doing|that)|"
             r"you misunderstood|wrong)\b",
}
TASK_RE = re.compile(r"(?<![\w#])#(\d{2,6})\b")
SENSITIVE_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b\d[\d .-]{7,}\d\b")
TITLES = (("decisions", "1. DECISION hints (user messages with decision vocabulary)"),
          ("pending", "2. PENDING hints (user or assistant)"),
          ("memory", "3. MEMORY hints (explicit request, or a 'from now on' rule)"),
          ("tasks", "4. Tasks cited (#id)"),
          ("scope", "5. SCOPE hints (the user correcting the framing, not the content)"))


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate(cfg, path):
    """None if `path` is a handover this tool may mark, otherwise the reason."""
    folder = os.path.abspath(cfg["compact_dir"])
    if os.path.dirname(os.path.abspath(path)) != folder:
        return "not inside %s" % folder
    if os.path.realpath(folder) != os.path.realpath(os.path.dirname(os.path.realpath(path))):
        return "the handover resolves outside the compact folder"
    if not re.match(_reachos.HANDOVER_RE, os.path.basename(path)):
        return "not a handover file name"
    if os.path.islink(path) or not os.path.isfile(path):
        return "missing, not a regular file, or a symlink"
    return None


def _create(target, text):
    """NEW file only: O_EXCL and O_NOFOLLOW, mode 0600. False if it already exists."""
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    return True


def _turns(text):
    start = text.find("\n## Conversation (user and assistant")
    end = text.rfind("\n## Files written in this segment")
    if start < 0:
        return [], []
    body = text[start:end if end > start else len(text)]
    turns = [(m.group(1), m.group(2), m.group(3).strip()) for m in re.finditer(
        r"(?m)^### (\S+) · (user|assistant)\n\n(.*?)(?=^### \S+ · (?:user|assistant)\n|\Z)", body, re.S)]
    files = re.findall(r"(?m)^- `([^`]+)`(.*)$", text[end:]) if end > 0 else []
    return turns, files


def _sentence(body, rx):
    for line in body.splitlines():
        if rx.search(line):
            s = SENSITIVE_RE.sub("[see handover]", line.strip())
            return s if len(s) <= MAX_ITEM else s[:MAX_ITEM] + "..."
    return None


def pretriage(cfg, text):
    lex = dict(LEXICON)
    custom = cfg.get("triage_lexicon")
    if isinstance(custom, dict):
        lex.update({k: v for k, v in custom.items() if k in LEXICON and isinstance(v, str)})
    rx = {k: re.compile(v, re.I) for k, v in lex.items()}
    turns, files = _turns(text)
    lists = {k: [] for k, _ in TITLES}
    n_user = 0
    for when, who, body in turns:
        if who == "user":
            n_user += 1
            for key in ("decisions", "memory", "scope"):
                s = _sentence(body, rx[key])
                if s:
                    lists[key].append((when, who, s))
        s = _sentence(body, rx["pending"])
        if s:
            lists["pending"].append((when, who, s))
        for t in TASK_RE.findall(body):
            if ("#" + t) not in [x[2] for x in lists["tasks"]]:
                lists["tasks"].append((when, who, "#" + t))
    ephemeral = [p for p, rest in files if "EPHEMERAL" in rest]
    return lists, n_user, len(turns), files, ephemeral


def triage(cfg, path):
    err = _validate(cfg, path)
    if err:
        print("REFUSED: %s" % err)
        return 1
    target = path + ".triaged"
    if os.path.islink(target):
        print("REFUSED: %s is a symlink" % target)
        return 1
    if os.path.lexists(target):
        print("already triaged: %s" % target)
        return 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read(MAX_HANDOVER)
    lists, n_user, n_turns, files, ephemeral = pretriage(cfg, text)
    lines = ["# Rule-based pre-triage -- %s" % os.path.basename(path), "",
             "- written: %s by segment_close.py triage (automatic, no model)" % _now(),
             "- HINTS, not conclusions. An empty list here does NOT prove the segment has none: the rules "
             "only see vocabulary.",
             "- This mark does NOT close the segment. Only `segment_close.py close` does, after review.",
             "- turns: %d (user: %d); files written: %d (ephemeral: %d)" % (n_turns, n_user, len(files),
                                                                            len(ephemeral)), ""]
    for key, title in TITLES:
        items = lists[key]
        lines += ["## %s -- %d" % (title, len(items)), ""]
        lines += ["- %s · %s · %s" % i for i in items] if items else ["- (no hint)"]
        lines.append("")
    lines += ["## 6. Ephemeral files -- %d" % len(ephemeral), ""]
    lines += ["- `%s`" % e for e in ephemeral] if ephemeral else ["- (none)"]
    if not _create(target, "\n".join(lines) + "\n"):
        print("already triaged: %s" % target)
        return 0
    counts = " ".join("%s=%d" % (k, len(v)) for k, v in lists.items())
    _reachos.log(cfg, "segment_triaged", "Pre-triage %s: turns=%d user=%d %s ephemeral=%d"
                 % (os.path.basename(path), n_turns, n_user, counts, len(ephemeral)))
    print("triaged: %s (%s)" % (target, counts))
    return 0


def close(cfg, path, acts):
    err = _validate(cfg, path)
    if err:
        print("REFUSED: %s" % err)
        return 1
    acts = (acts or "").strip()
    if not acts:
        print("REFUSED: --acts is empty. One line per act (what was written, where), or 'nothing to write'.")
        return 1
    if len(acts) > MAX_ACTS:
        print("REFUSED: --acts longer than %d characters; this is a log line, not a report" % MAX_ACTS)
        return 1
    target = path + ".closed"
    if os.path.islink(target):
        print("REFUSED: %s is a symlink; it does not count as a close" % target)
        return 1
    if os.path.lexists(target):
        print("already closed: %s (nothing logged again)" % target)
        return 0
    name = os.path.basename(path)
    if not _reachos.no_store():
        if not _reachos.log(cfg, "segment_closed", "Segment %s closed: %s" % (name, acts.replace("\n", " | "))):
            print("FAILED: segment_closed was not logged (is the store initialised?); the mark was NOT written,"
                  " so the segment will reappear")
            return 1
    try:
        made = _create(target, "closed: %s\n%s\n" % (_now(), acts))
    except OSError as exc:
        print("FAILED AFTER LOGGING: the mark was not written (%s); the segment will reappear. Run `close` again."
              % type(exc).__name__)
        return 1
    print(("closed: %s" % target) if made else ("already closed (race): %s" % target))
    return 0


def status(cfg, prefix=None):
    folder = cfg["compact_dir"]
    try:
        names = sorted(n for n in os.listdir(folder) if re.match(_reachos.HANDOVER_RE, n)
                       and (not prefix or n.startswith(prefix + "_")))
    except OSError as exc:
        print("could not read %s: %s" % (folder, type(exc).__name__))
        return 1
    for n in names:
        p = os.path.join(folder, n)
        print("%s  triaged=%s  closed=%s" % (n, "yes" if os.path.exists(p + ".triaged") else "no",
                                             "yes" if os.path.exists(p + ".closed") else "no"))
    print("%d handovers" % len(names))
    return 0


def main(argv):
    cfg = _reachos.config()
    if len(argv) == 3 and argv[1] == "triage":
        return triage(cfg, argv[2])
    if len(argv) == 5 and argv[1] == "close" and argv[3] == "--acts":
        return close(cfg, argv[2], argv[4])
    if len(argv) in (2, 3) and argv[1] == "status":
        return status(cfg, argv[2] if len(argv) == 3 else None)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
