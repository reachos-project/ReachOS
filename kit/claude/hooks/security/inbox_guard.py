#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""inbox_guard.py -- PreToolUse (Write, Edit, MultiEdit, Bash): the user's inbox is read-only
for agents.

The inbox (`security.inbox`) is where the user drops files for the assistant. Its contents are
the user's originals, and often untrusted material from outside (a forwarded attachment, a
download). Agents read them; they never write, move, rename or delete them there -- outputs go
to the project's folders. A tidy inbox is the user's job, not the agent's: an agent that "cleans
up" an inbox destroys the only copy of what someone sent.
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "inbox-guard"
MUTATE = {"rm", "rmdir", "unlink", "mv", "cp", "touch", "truncate", "shred", "ln", "install", "rsync", "tee",
          "chmod", "chown", "mkdir"}


def main(cfg, sec, data):
    roots = sec.get("inbox") or []
    tool = data.get("tool_name")
    ti = data.get("tool_input") or {}
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        p = _guard.norm(cfg, ti.get("file_path") or ti.get("notebook_path") or "")
        if _guard.within(cfg, p, roots):
            return _guard.deny(cfg, NAME, "the inbox is read-only for agents; write the output to the project's folder.", p)
        return 0
    if tool != "Bash":
        return 0
    cmd = str(ti.get("command") or "")
    for seg in _guard.segments(cmd):
        prog, args = _guard.command_name(seg)
        targets = [a for a in args if not a.startswith("-")]
        if prog in ("cp", "install", "ln", "rsync"):
            targets = targets[-1:]  # copying FROM the inbox is reading; only the destination counts
        if prog in MUTATE and any(_guard.within(cfg, _guard.norm(cfg, t), roots) for t in targets):
            return _guard.deny(cfg, NAME, "`%s` would change the inbox; it is read-only for agents." % prog, cmd[:200])
    for m in re.finditer(r"(?<![>&0-9])>>?\|?\s*([^\s;&|]+)", cmd):
        if _guard.within(cfg, _guard.norm(cfg, m.group(1).strip("'\"")), roots):
            return _guard.deny(cfg, NAME, "a redirection would write into the inbox.", cmd[:200])
    return 0


if __name__ == "__main__":
    _guard.run(main)
