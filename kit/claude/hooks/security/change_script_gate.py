#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""change_script_gate.py -- PreToolUse (Write): a CHANGE script -- one the user will run in a
terminal to change protected configuration -- must carry its own way back before it is written.

Such a script runs where no hook runs. What decides whether it can be reviewed, verified and
undone is written INTO it, so this gate checks the text when the file is written. It applies to
file names in `security.change_script_names` (default `apply*.sh`, `apply*.py`, `*_apply.sh`,
`*_apply.py`). Four requirements, each a line it looks for:

  log        it writes what it did to a log file (`tee`, or a path ending in `.log`) -- what ran
             must not live only in a terminal's scrollback
  rollback   it prints the word ROLLBACK and the way back -- a change without a written return
             path is undone only from memory
  expected   it states `expected:` values before checking them -- without the right value written
             first, any output looks right
  backup     it makes or checks a backup (`backup` together with `sha256`/`shasum`)

Missing any -> refused, with the list. The checks are lexical: they show the forms are present,
not that they work. Reading the whole script is still the reviewer's job.
"""
import fnmatch
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "change-script-gate"
CHECKS = [
    ("log", re.compile(r"\btee\b|\.log\b"), "writes no log file: what ran would live only in the terminal"),
    ("rollback", re.compile(r"ROLLBACK"), "prints no ROLLBACK: there is no written way back"),
    ("expected", re.compile(r"(?i)\bexpected\s*:"), "states no expected values: any output would look right"),
    ("backup", re.compile(r"(?is)backup.*(sha256|shasum)|(sha256|shasum).*backup"), "makes or checks no backup"),
]


def main(cfg, sec, data):
    if data.get("tool_name") != "Write":
        return 0
    ti = data.get("tool_input") or {}
    base = os.path.basename(str(ti.get("file_path") or ""))
    names = sec.get("change_script_names") or ["apply*.sh", "apply*.py", "*_apply.sh", "*_apply.py"]
    if not any(fnmatch.fnmatch(base, n) for n in names):
        return 0
    text = str(ti.get("content") or "")
    missing = [(k, why) for k, rx, why in CHECKS if not rx.search(text)]
    if not missing:
        return 0
    return _guard.deny(cfg, NAME, "the change script %s is missing:\n%s\nAdd them, or hand the design back to the user."
                       % (base, "\n".join("  [%s] %s" % m for m in missing)), "%s: %s" % (base, ",".join(k for k, _ in missing)))


if __name__ == "__main__":
    _guard.run(main)
