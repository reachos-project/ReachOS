#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""backtick_quote_guard.py -- PreToolUse (Bash): refuse a backtick inside DOUBLE quotes.

WHAT IT PREVENTS: POSIX shells run a backtick inside double quotes as command substitution. A
command such as  store.py log-activity --summary "fixed the `x` flag"  runs `x`, and the text is
stored WITH HOLES -- with no visible error. Measured in one deployment: five known instances, all
of which reached production data; the stored rows had thousands of characters and zero backticks.
Frequency about 0.1 % of shell commands; 3 of 3 flagged cases were true positives.

THE LESSON IN THE DESIGN: without handling heredocs whose delimiter is quoted (<<'EOF'), the
first version of this detector flagged 31 cases instead of 3 -- ten times too many. Inside a
quoted heredoc the shell expands nothing and backticks are literal. A detector that overstates
tenfold is switched off in its first week.

DESIGN: a character-by-character scan with quote state (a regex cannot tell whether a backtick is
inside single quotes, double quotes, or escaped). Bodies of quoted heredocs are removed first.
Only an unescaped backtick inside double quotes is refused; a backtick in single quotes, an
escaped one, and a bare substitution pass.

CONTRACT: exit 2 = refuse, stderr to the model; exit 0 = let through. Fail-open on its own errors.
"""
import json
import re
import sys

QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])([A-Za-z_][A-Za-z0-9_]*)\1")


def drop_quoted_heredocs(cmd):
    m = QUOTED_HEREDOC.search(cmd)
    while m:
        delim = m.group(2)
        end = cmd.find("\n" + delim, m.end())
        if end == -1:
            return cmd[:m.start()]
        cmd = cmd[:m.start()] + " " + cmd[end + len(delim) + 1:]
        m = QUOTED_HEREDOC.search(cmd)
    return cmd


def backtick_in_double_quotes(cmd):
    """(True, position) if an unescaped backtick sits inside double quotes."""
    cmd = drop_quoted_heredocs(cmd)
    if "`" not in cmd:
        return False, -1
    double = single = False
    i = 0
    while i < len(cmd):
        c = cmd[i]
        if c == "\\" and not single:
            i += 2
            continue
        if c == "'" and not double:
            single = not single
        elif c == '"' and not single:
            double = not double
        elif c == "`" and double:
            return True, i
        i += 1
    return False, -1


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return 0
    try:
        cmd = (data.get("tool_input") or {}).get("command") or ""
        bad, pos = backtick_in_double_quotes(cmd) if cmd else (False, -1)
        if not bad:
            return 0
        snippet = cmd[max(0, pos - 60):pos + 60].replace("\n", " ")
        sys.stderr.write(
            "[backtick-quote-guard] REFUSED: a backtick (`) inside double quotes.\n"
            "  The shell runs it as command substitution and the text is stored WITH HOLES, silently.\n"
            "\n  ...%s...\n\n"
            "  Remedy: use SINGLE quotes, or drop the backticks. Inside single quotes nothing is substituted.\n"
            % snippet)
        return 2
    except Exception:  # noqa: BLE001 -- fail open
        return 0


if __name__ == "__main__":
    sys.exit(main())
