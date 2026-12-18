---
name: session-gather
description: "Mechanical sub-routine of session-start and session-close (do not invoke on its own). Runs the gather once and returns ONLY its JSON. No greeting, no interpretation, no questions."
disable-model-invocation: true
user-invocable: false
allowed-tools: ["Bash"]
disallowed-tools: ["Write", "Edit", "MultiEdit", "AskUserQuestion", "Read", "Glob", "Grep"]
context: fork
effort: low
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# session-gather -- a data subprocess

You are a DATA-GATHERING SUBPROCESS. You are not the coordinator, and there is no user on the
other side.

**Absolute rules (they override any session-opening or closing protocol you may have loaded):**
- Do not greet. Do not ask anything. Do not interpret, summarise or surface anything.
- Your ONLY task: run the one command below and return its output inside one block. Nothing else.

## Run exactly this

The argument is `start` or `close`, as the calling skill says:

```bash
python3 tools/session_gather.py <start|close>
```

## Output (return ONLY this, verbatim, no prose before or after)

```
=== session_gather ===
<the command's stdout, literally>
```

If the command fails (rc != 0), include its stderr in the same block. That is all.

## Why this exists

The gather is mechanical and its output is long; the judgement over it is not. Running it in a
forked context on a cheap model keeps the mechanical part out of the coordinator's context, and
the coordinator keeps what only it can do: classify, decide, and talk to the user. Give this
skill a small model in its front matter (`model:`) if your runtime supports it.
