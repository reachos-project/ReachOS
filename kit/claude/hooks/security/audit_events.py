#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""audit_events.py -- four AUDIT-ONLY hooks in one file (argv[1] picks the mode). They never
block, never print to stdout, and always exit 0. They exist so that the close of a session can
show the user what happened at the edges, and so that a guard's silence can be read.

  permission   PermissionRequest / PermissionDenied: every permission prompt and every denial,
               with the tool and a short, scrubbed description of the input. The session close
               asks the user to classify them (wrong / intended / unsure): that series is how
               permissions get tuned without guessing.
  url          PostToolUse (WebFetch, WebSearch, Bash): the HOSTS the session reached -- hosts
               only, never paths or queries, which can carry data.
  wide-bash    PreToolUse (Bash): commands with a wide blast radius that no guard refused --
               recursive deletes and permission changes, `sudo`, a download piped to a shell,
               `eval`, forced pushes, hard resets. Not a block: a record to review.
  tmp-write    PostToolUse (Write, Edit): a SUB-AGENT writing into a temporary folder. Its
               output can vanish with the folder before anyone reads it; the record lets the
               coordinator move what matters somewhere durable.
"""
import os
import re
import sys
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

WIDE = [r"\brm\s+-[a-zA-Z]*r", r"\bch(?:mod|own)\s+-R\b", r"(?:^|[\s;&|])sudo\s", r"\b(?:curl|wget)\b[^|\n]*\|\s*\w*sh\b",
        r"(?:^|[\s;&|])eval\s", r"\bgit\s+push\b[^\n]*(?:--force|-f\b)", r"\bgit\s+reset\s+--hard\b",
        r"\bfind\b[^\n]*-delete\b", r"\bgit\s+clean\s+-[a-z]*f"]
TMP = ("/tmp/", "/private/tmp/", "/var/tmp/", "/var/folders/")
URL_RX = re.compile(r"\bhttps?://[^\s'\"<>`)\]]+", re.I)


def short(ti):
    s = ti.get("command") or ti.get("file_path") or ti.get("url") or ti.get("description") or ""
    s = "".join(c if c.isprintable() else " " for c in str(s))
    for rx in _guard.SECRET_RX:
        s = rx.sub("[REDACTED]", s)
    return s[:160]


def main_for(mode):
    def main(cfg, sec, data):
        ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        tool = str(data.get("tool_name") or "")
        if mode == "permission":
            _guard.record(cfg, "audit-permission", str(data.get("hook_event_name") or "permission"),
                          "%s: %s" % (tool, short(ti)))
        elif mode == "url":
            text = " ".join(str(ti.get(k) or "") for k in ("url", "command", "query"))
            hosts = sorted({(urlsplit(u).hostname or "?") for u in URL_RX.findall(text)})
            if hosts:
                _guard.record(cfg, "audit-url", "touched", "%s: %s" % (tool, ", ".join(hosts[:10])))
        elif mode == "wide-bash" and tool == "Bash":
            cmd = str(ti.get("command") or "")
            hit = [p for p in WIDE if re.search(p, cmd)]
            if hit:
                _guard.record(cfg, "audit-wide-bash", "wide", short(ti))
        elif mode == "tmp-write" and data.get("agent_id"):
            p = str(ti.get("file_path") or "")
            if p.startswith(TMP):
                _guard.record(cfg, "audit-tmp-write", "subagent-tmp", "%s wrote %s" % (data.get("agent_type") or "agent", p[:200]))
        return 0
    return main


if __name__ == "__main__":
    _guard.run(main_for(sys.argv[1] if len(sys.argv) > 1 else ""))
