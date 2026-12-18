#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""pdf_guard.py -- PreToolUse (Read): a PDF with ACTIVE content is not opened by the agent.

A PDF from outside can carry JavaScript, actions that run on open, launch commands, embedded
files, forms that submit, or rich media. The agent reading it is one risk (hidden text written to
instruct the reader); the user later opening a file the agent vouched for is another. This guard
scans the raw bytes for the PDF name objects that carry active content:
  /JavaScript /JS /OpenAction /AA /Launch /EmbeddedFile /RichMedia /XFA /SubmitForm /ImportData
and refuses the read when any is present, listing them. A plain document passes.

It is a byte scan of the uncompressed structure: names hidden inside compressed object streams
are not seen. Treat a pass as "nothing obvious", and give untrusted PDFs to a sandboxed
converter, not to the agent.
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "pdf-guard"
ACTIVE = [b"/JavaScript", b"/JS", b"/OpenAction", b"/AA", b"/Launch", b"/EmbeddedFile", b"/RichMedia", b"/XFA",
          b"/SubmitForm", b"/ImportData"]
MAX = 50_000_000


def main(cfg, sec, data):
    if data.get("tool_name") != "Read":
        return 0
    raw = (data.get("tool_input") or {}).get("file_path") or ""
    p = _guard.norm(cfg, raw)
    if not p.lower().endswith(".pdf") or not os.path.isfile(p):
        return 0
    with open(p, "rb") as fh:
        body = fh.read(MAX)
    if not body.startswith(b"%PDF"):
        return 0
    found = sorted({k.decode() for k in ACTIVE if re.search(re.escape(k) + rb"(?![A-Za-z])", body)})
    if not found:
        return 0
    return _guard.deny(cfg, NAME, "%s has active content (%s). Not opened. Convert it in a sandbox to plain text or "
                       "images first, or ask the user how they want it handled." % (os.path.basename(p), ", ".join(found)),
                       "%s: %s" % (p, ", ".join(found)))


if __name__ == "__main__":
    _guard.run(main)
