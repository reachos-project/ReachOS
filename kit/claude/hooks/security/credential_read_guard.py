#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""credential_read_guard.py -- PreToolUse (Read, Grep, Glob, NotebookRead, Bash): no agent reads
a credential store.

The paths are `security.credential_paths`: SSH keys, cloud credentials (AWS, GCP, Azure),
container and cluster configs, package-registry tokens, keychains, `.env` files, private keys and
service-account files. An agent never needs to READ a secret to use it: tools that need a
credential read it themselves. A secret read into the conversation is in the transcript, the
summary and every place those are copied to -- and one injected instruction away from leaving.

For Bash, any word of the command that resolves to a credential path refuses the command,
whatever the program: `cat`, `cp`, `base64`, `grep`, `tar` and an interpreter all read.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "credential-read-guard"


def main(cfg, sec, data):
    tool = data.get("tool_name")
    ti = data.get("tool_input") or {}
    globs = sec.get("credential_paths") or []
    if tool in ("Read", "NotebookRead", "Grep", "Glob"):
        cands = [ti.get(k) for k in ("file_path", "notebook_path", "path", "pattern") if isinstance(ti.get(k), str)]
    elif tool == "Bash":
        cmd = str(ti.get("command") or "")
        cands = [w.strip("'\"") for seg in _guard.segments(cmd) for w in seg if "/" in w or w.startswith(".") or "~" in w]
    else:
        return 0
    for c in cands:
        if c and _guard.matches(cfg, _guard.norm(cfg, c), globs):
            return _guard.deny(cfg, NAME, "%s is a credential store. Agents do not read secrets; the tool that needs one "
                               "reads it itself. If the user wants to inspect it, they do it." % c, c)
    return 0


if __name__ == "__main__":
    _guard.run(main)
