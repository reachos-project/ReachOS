#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""tier_guard.py -- PreToolUse (every tool): per-agent capability tiers.

Each agent is mapped to a TIER; each tier says which tools it may not use and, for the file
tools, where it may write. The file is `security.tier_rules` (an example ships in
tools/security/tier_rules.example.json -- it is an illustration, not a recommended policy).

Who the caller is comes from the runtime's own payload (`agent_type` when the call is made inside
a sub-agent), never from anything in the tool input, which the caller writes. A call with no
`agent_type` is the main session and gets the `main` tier. An agent not in the map gets
`default_tier` -- make that the most restrictive tier you have, so a new agent starts narrow.
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "tier-guard"
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def load(cfg, sec):
    try:
        with open(_guard.expand(cfg, sec.get("tier_rules") or ""), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def main(cfg, sec, data):
    rules = load(cfg, sec)
    if rules is None:
        return 0  # not configured
    agent = str(data.get("agent_type") or "")
    tier_name = (rules.get("agents") or {}).get(agent) if agent else rules.get("main_tier", "main")
    if tier_name is None:
        tier_name = rules.get("default_tier", "reader")
    tier = (rules.get("tiers") or {}).get(tier_name) or {}
    tool = str(data.get("tool_name") or "")
    if tool in (tier.get("deny_tools") or []):
        return _guard.deny(cfg, NAME, "agent '%s' (tier '%s') may not use %s." % (agent or "main", tier_name, tool),
                           "%s/%s/%s" % (agent, tier_name, tool))
    roots = tier.get("write_roots")
    if tool in FILE_TOOLS and roots is not None:
        ti = data.get("tool_input") or {}
        p = _guard.norm(cfg, ti.get("file_path") or ti.get("notebook_path") or "")
        if not _guard.within(cfg, p, roots):
            return _guard.deny(cfg, NAME, "agent '%s' (tier '%s') may write only under %s; not %s."
                               % (agent or "main", tier_name, ", ".join(roots), p), p)
    return 0


if __name__ == "__main__":
    _guard.run(main)
