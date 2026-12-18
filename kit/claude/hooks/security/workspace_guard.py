#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""workspace_guard.py -- PreToolUse (Write, Edit, MultiEdit, NotebookEdit): where the file tools
may write.

  * Outside every `security.workspace` root                   -> DENY.
  * A protected path (`security.protected`), for every caller -> DENY, unless a maintenance
    window is open; then allowed and recorded.
  * A path in `security.audit_only` (default: the memory index) -> allowed and RECORDED: the
    index is free-write with review after (rules/memory-writing-authority.md), and the record
    is what the close's diff is checked against.

Deny by default on protected paths, for everyone: identity variables a caller can set, or that
the runtime leaves empty, are not trusted to grant an exception. The path is normalised first
(relative -> absolute, `..` collapsed, the parent's symlinks resolved), so `./CLAUDE.md`,
`.claude/hooks/../hooks/x` and a symlinked folder land on the same glob.

  * The guards' own record and window (`_guard.self_protected`: the maintenance-window file and
    the two event logs)                                       -> DENY, window or not.

The maintenance window is opened by the USER from a terminal, never by the agent: see
INSTALL step 11. It expires by itself and is capped. Its file lives outside the project by
default, and this guard refuses it to the file tools wherever it is configured -- so the
property holds by construction here, not by convention. Recommend an OS-sandbox write-deny on
that path as well: the window is only as strong as the layer that stops other writers.

A file that is itself a symlink is judged by where it points too: Write follows the link, so a
link inside the workspace pointing at protected configuration is protected configuration.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "workspace-guard"
TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def main(cfg, sec, data):
    if data.get("tool_name") not in TOOLS:
        return 0
    ti = data.get("tool_input") or {}
    raw = ti.get("file_path") or ti.get("notebook_path") or ""
    if not raw:
        return 0
    p = _guard.norm(cfg, raw)
    try:
        rp = os.path.realpath(p)
    except OSError:
        rp = p
    if _guard.is_self(cfg, sec, p):
        return _guard.deny(cfg, NAME, "%s is the guards' own record or maintenance window. Only the user opens a window, "
                           "from a terminal; the record is read-only to the assistant." % raw, p)
    if not _guard.within(cfg, p, sec.get("workspace") or ["."]):
        return _guard.deny(cfg, NAME, "%s is outside the workspace. Write inside the project (or a temporary folder)."
                           % raw, p)
    if _guard.matches(cfg, p, sec.get("audit_only") or ["memory/MEMORY.md"]):
        _guard.record(cfg, NAME, "audit", "memory index written: %s" % p)
        return 0
    if _guard.matches(cfg, p, sec["protected"]) or (rp != p and _guard.matches(cfg, rp, sec["protected"])):
        if _guard.window_open(cfg, sec):
            _guard.record(cfg, NAME, "window-allow", p)
            return 0
        return _guard.deny(cfg, NAME, "%s is protected configuration. Changes to it are the user's to apply: prepare "
                           "the change, and ask the user to open a maintenance window or apply it." % raw, p)
    return 0


if __name__ == "__main__":
    _guard.run(main)
