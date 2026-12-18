#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""sync_folder_guard.py -- PreToolUse (Write, Edit, MultiEdit): writes into folders synced to
the cloud (`security.sync_roots`).

Two refusals:
  1. Secret-bearing and database file names (`security.sync_forbidden_names`: .env, keys,
     certificates, credentials, *.db, *.sqlite). A synced folder copies whatever lands in it to
     every device and to the provider; a key written there has left the machine. A database also
     corrupts when two machines sync it mid-write.
  2. Overwriting a cloud-only PLACEHOLDER: a file whose bytes are not on this disk (on macOS the
     "dataless" flag). Writing onto it can hang or fail half-way, and an edit that reads the old
     content first reads nothing. Download it first (open it in the file manager), then write.
"""
import fnmatch
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "sync-folder-guard"
SF_DATALESS = 0x40000000


def main(cfg, sec, data):
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return 0
    roots = sec.get("sync_roots") or []
    if not roots:
        return 0
    raw = (data.get("tool_input") or {}).get("file_path") or ""
    p = _guard.norm(cfg, raw)
    if not _guard.within(cfg, p, roots):
        return 0
    base = os.path.basename(p)
    for pat in sec.get("sync_forbidden_names") or []:
        if fnmatch.fnmatch(base, pat):
            return _guard.deny(cfg, NAME, "%s matches '%s': secrets and databases do not go into a synced folder." % (base, pat), p)
    try:
        st = os.stat(p)
        if getattr(st, "st_flags", 0) & SF_DATALESS:
            return _guard.deny(cfg, NAME, "%s is a cloud-only placeholder (its bytes are not on this disk). Download it "
                               "first, then write." % base, p)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    _guard.run(main)
