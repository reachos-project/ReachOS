#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""prompt_secret_guard.py -- UserPromptSubmit: a message from the user that carries a secret
(an API key, a token, a private key) is stopped before it enters the conversation.

WHY: secrets pasted into a chat live on in the transcript, the compaction summary and the
handover, and in every backup of those. The user rarely means to keep them there; they paste a
config to ask about it. Stopping the prompt costs one retype; letting it in costs a rotation.

What is recorded is the SHAPE that matched (its pattern prefix), never the value. Exit 2 on this
event blocks the prompt and shows the reason to the user, who can resend it without the secret
-- or with a reference to where the secret lives.
"""
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _guard  # noqa: E402

NAME = "prompt-secret-guard"


def main(cfg, sec, data):
    found = _guard.secrets_in(str(data.get("prompt") or ""))
    if not found:
        return 0
    return _guard.deny(cfg, NAME, "your message contains what looks like a secret (%s). It was not sent, so it is not in "
                       "the transcript. Send it again without the value -- say where it is stored instead (an environment "
                       "variable, a vault entry) -- and rotate it if it was already shared elsewhere." % ", ".join(found),
                       "shapes: %s" % ", ".join(found))


if __name__ == "__main__":
    _guard.run(main)
