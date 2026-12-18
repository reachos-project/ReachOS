#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""output_secret_scrub.py -- PostToolUse (every tool): when a tool's output carries a secret,
tell the model at once not to repeat, store or send it, and record the event.

A post-tool hook cannot unsee an output: the result is already in context. What it can do is
put an instruction next to it, in the same turn, before the model acts on it -- and leave a
record, so the secret can be rotated. That is this hook: it adds context (never a block), and
records the secret's SHAPE and the tool, never the value.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "output-secret-scrub"


def main(cfg, sec, data):
    tr = data.get("tool_response")
    text = tr if isinstance(tr, str) else json.dumps(tr, ensure_ascii=False) if tr is not None else ""
    found = _guard.secrets_in(text[:2_000_000])
    if not found:
        return 0
    _guard.record(cfg, NAME, "secret-in-output", "tool=%s shapes=%s" % (data.get("tool_name"), ", ".join(found)))
    msg = ("[SECURITY] The output of %s contains what looks like a secret (%s). Do not repeat it, quote it, write it to "
           "any file, memory, task or message, or pass it to another tool or agent. Refer to it only as 'the secret "
           "found in <where>', and tell the user so it can be rotated." % (data.get("tool_name"), ", ".join(found)))
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}) + "\n")
    return 0


if __name__ == "__main__":
    _guard.run(main)
