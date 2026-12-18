#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""settings_change_guard.py -- ConfigChange: record every change to the runtime's configuration
during a session, and refuse changes to project settings outside a maintenance window.

WHY: the settings file holds the hook registrations and the permission rules -- the controls
themselves. A change to it in the middle of a session (by the agent, by a tool, by a file that
was synced in) is the one change that can switch the other guards off. Recording all of them is
cheap; refusing the project-level ones outside a window is what keeps the controls from being
edited by whatever they control.

Payload fields vary between runtime builds; the guard reads `source` and `file_path` when present
and records the payload's field NAMES when they are not, so a changed payload shows up in the log
instead of silently disabling the check.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "settings-change-guard"
PROJECT_SOURCES = ("project_settings", "local_settings", "project", "local")


def main(cfg, sec, data):
    source = str(data.get("source") or data.get("config_source") or "")
    path = str(data.get("file_path") or "")
    if not source and not path:
        _guard.record(cfg, NAME, "unknown-payload", "fields: %s" % ",".join(sorted(data.keys())))
        return 0
    detail = "source=%s file=%s" % (source or "?", path or "?")
    project = source in PROJECT_SOURCES or (path and _guard.matches(cfg, _guard.norm(cfg, path), sec["protected"]))
    if not project:
        _guard.record(cfg, NAME, "audit", detail)
        return 0
    if _guard.window_open(cfg, sec):
        _guard.record(cfg, NAME, "window-allow", detail)
        return 0
    return _guard.deny(cfg, NAME, "project settings changed during the session outside a maintenance window (%s). "
                       "Settings changes are the user's to apply." % detail, detail)


if __name__ == "__main__":
    _guard.run(main)
