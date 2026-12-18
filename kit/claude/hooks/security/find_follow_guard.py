#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""find_follow_guard.py -- PreToolUse (Bash): two rules for `find`.

1. A `find` rooted in a tree whose first level holds symlinks must follow them (`-L`). Without
   it, `find` stops at each link and the result LOOKS complete and is not. In one deployment the
   project root linked its main folders to a synced drive; a `find` without `-L` returned nothing
   from them, and the assistant concluded files did not exist -- a wrong claim built on a probe
   that could not see. The roots to watch are `security.symlinked_roots`.
2. `find` with an action that writes or executes is refused: `-delete`, `-exec`, `-execdir`,
   `-ok`, `-okdir`, `-fprint`, `-fprint0`, `-fprintf`, `-fls`. A search stays a search; a
   change goes through a tool the other guards can see. `-ls` and `-printf` (read-only) pass.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "find-follow-guard"
ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}


def has_symlinks(path):
    try:
        with os.scandir(path) as it:
            return any(e.is_symlink() for e in it)
    except OSError:
        return False


def main(cfg, sec, data):
    if data.get("tool_name") != "Bash":
        return 0
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    for seg in _guard.segments(cmd):
        prog, args = _guard.command_name(seg)
        if prog not in ("find", "gfind"):
            continue
        bad = sorted(ACTIONS & set(args))
        if bad:
            return _guard.deny(cfg, NAME, "`find` with %s writes or executes. Search with find; change files with a tool "
                               "the other guards can see." % ", ".join(bad), cmd[:200])
        opts, roots = [], []
        for a in args:
            if a in ("-L", "-H", "-P", "-follow") or (a.startswith("-") and not roots and a in ("-E", "-X", "-s", "-x")):
                opts.append(a)
            elif a.startswith("-") or a in ("(", "!", ")"):
                break
            else:
                roots.append(a)
        if "-L" in opts or "-follow" in args:
            continue
        for r in roots or ["."]:
            p = _guard.norm(cfg, r)
            if _guard.within(cfg, p, sec.get("symlinked_roots") or []) and has_symlinks(p):
                return _guard.deny(cfg, NAME, "`find %s` without -L: that tree has symlinks at its first level, and "
                                   "without -L the result looks complete and is not. Add -L." % r, cmd[:200])
    return 0


if __name__ == "__main__":
    _guard.run(main)
