# 16 — Security hooks: the layered design, and what each guard does

The pattern is in [`patterns/defense-in-depth/`](../patterns/defense-in-depth/README.md) and
[`docs/05-guardrails.md`](05-guardrails.md); this chapter is its installable form. The code is in
`kit/claude/hooks/security/`, the example registration in `kit/settings.security.example.json`,
and the installation, with two probes per guard, is [`INSTALL.md`](../INSTALL.md) step 11.
Whether to install them is asked in the onboarding interview — all, some, or none.

## Layers, from the outside in

| Layer | What it is | What it sees | What it cannot see |
|---|---|---|---|
| 1. Permission rules | `permissions.deny` in settings | the command or path **at the tool boundary**, by its spelling | anything inside a script; a different spelling of the same act |
| 2. Guards (hooks) | small programs run before or after a tool call | the tool input **with context**: normalised paths, the text of a script about to run, a URL's host | what a running program does after it starts |
| 3. OS sandbox | the runtime's process sandbox ([`docs/12`](12-os-sandbox.md)) | the **act**: a write, a read, a connection, whatever spelled it | nothing above the act — why it was done |
| 4. Backups and integrity | verified backups, a tripwire over protected files ([`patterns/tripwire-baseline/`](../patterns/tripwire-baseline/README.md)) | the **result**, after the fact | the moment before |
| 5. Audit | records of every denial, prompt and edge event, read at the session close | the **history** | nothing in real time |

Each layer exists because the one before it has a blind spot that is a property, not a bug: a
deny rule matches spelling; a guard reads text, not behaviour; a sandbox stops acts but cannot
tell a remedy from an attack by intent; a backup restores but does not prevent. No layer is
asked to do another's job, and no layer's pass is read as proof that the others are unneeded.

⛔ **Four design rules hold for every guard:**
- **Guards fail open on their own errors** — a bug in a guard must not hold the session; the
  sandbox and the deny list below are the floor. The price is silence when a guard breaks,
  which is why each one ships with a probe that must be refused and one that must pass, and
  why `kit_probe.py security` is part of the audit.
- **A missing guard is a pass, but never a silent one.** Each guard is registered as
  `test -f <guard> || { <log a guard-missing line>; <warn on stderr>; exit 0; }; python3 <guard>`.
  If someone moves or deletes a guard, every call it should have judged goes through — and
  each one leaves a `guard-missing` line in `state/security_events.jsonl`. The guards also
  refuse `mv`/`cp`/`ln`/`rm`/`chmod` with a guard, the settings or the kit's security lists on
  **either** side of the command, so the move itself is refused when it comes from the agent.
  An in-place edit is the same attack without the trace — `sed -i` (also `sed -i ''`,
  `sed -i.bak`, `--in-place`), `perl -i`/`-pi`/`-pie` and `ruby -i` can turn a guard into
  `exit 0` in one command while the file stays where it is — so the destructive guard refuses
  these forms on the guards, the settings and the coordinator file too. Other editors run
  without a terminal (`ed`, `ex`, `vim -c`, `awk -i inplace`, a program built at run time) are
  not parsed: the second layer for all of them is the OS sandbox's write-deny on `.claude/hooks`
  and the settings files ([`docs/12`](12-os-sandbox.md)), which sees the write whatever spelled it.
  ⚠️ **The trade-off, stated:** fail-open on a missing guard keeps a broken install from
  locking the session (including the commands you would use to repair it); fail-closed —
  change that branch's `exit 0` to `exit 2` — makes a missing guard block every call it
  covers. The kit ships fail-open with a trace; choose fail-closed if a guard that silently
  stops judging is worse for you than a session you have to repair from outside. Either way,
  the tripwire over protected files (layer 4) and `kit_probe.py settings` are what see that a
  guard is gone.
- **Every denial is recorded** (`state/security_events.jsonl`, and the store). A guard that
  denies without a trace cannot be audited, and an empty log must mean "nothing happened".
  **No secret value is recorded**: details pass through one scrub first (secret-shaped values,
  `…TOKEN=…`-style assignments, `-u user:pass`, a URL's user-info and query string, SQL string
  literals). The guards open the log without following symlinks (`O_NOFOLLOW`) and create it
  `0600`. The one writer that is not a guard — the shell `guard-missing` branch of the
  registration, which runs when the guard itself is absent — appends with `>>`, which would
  follow a link, so it checks `test -L` first and skips the line when the log is a symlink (the
  stderr warning still fires). What it writes is fixed: the guard's name and the time, no
  attacker data. The residual risk is low: the agent's own routes to plant that link (`ln -s`
  onto the log, a Write of it) are refused, and a check-then-append race needs a second actor.
- **The guards protect their own record and their own window.** The maintenance-window file
  and both event logs are refused to the agent by every guard that writes — file tools and
  shell forms (`>`, `>>`, `tee`, `truncate`, `rm`, `mv`, `cp`, `sed -i`, …) alike — and an open
  window does not lift that. Reading them (`cat`, `tail`, `grep`, …) passes.

## The guards

| Guard | Event | Refuses | Ordinary case that passes |
|---|---|---|---|
| `destructive_command_guard.py` | PreToolUse Bash | `rm`/`truncate`/`chmod`/`tee`/redirection/in-place edit (`sed -i`, `perl -pi`, `ruby -i`) onto protected paths (and `rm` of a folder that contains one); `mv` with a protected path on either side; moving, copying out or hard-linking the control layer; a script or inline code (`bash -c`, `python3 -c`, `xargs rm`) whose **text** does so; any write to the guards' own record or window; catastrophic commands anywhere (`rm -rf ~`, `mkfs`, a download piped to a shell) | deleting or renaming a project file; reading the log |
| `sql_guard.py` | PreToolUse Bash | write or schema SQL sent straight to a database | a `SELECT`; writes through `tools/store.py` |
| `find_follow_guard.py` | PreToolUse Bash | `find` without `-L` in a tree with symlinks; `find` with `-delete`/`-exec` | `find -L ... -ls` |
| `url_guard.py` | PreToolUse WebFetch, Bash | cloud instance-metadata endpoints (169.254.0.0/16, `fd00:ec2::254`, `metadata.google.internal`, …, in any spelling it can parse), deny-listed hosts (paste sites, request catchers, tunnels, shorteners, look-alikes), credentials in a URL, punycode labels, raw public IPs | an ordinary host or private address; the allow list is a shortcut |
| `workspace_guard.py` | PreToolUse Write/Edit | writes outside the workspace; writes to protected configuration without a maintenance window (also through a symlink that points at it); the window file and the event logs, always | project files; the memory index (recorded) |
| `tier_guard.py` | PreToolUse (all) | a tool or write location an agent's tier does not allow | what the tier allows |
| `sync_folder_guard.py` | PreToolUse Write/Edit | secrets and databases into a synced folder; overwriting a cloud-only placeholder | ordinary documents |
| `inbox_guard.py` | PreToolUse Write/Edit, Bash | writing, moving or deleting in the user's inbox | reading and copying out of it |
| `settings_change_guard.py` | ConfigChange | project settings changed mid-session without a window | user-level changes (recorded) |
| `credential_read_guard.py` | PreToolUse Read/Grep/Glob, Bash | reading SSH keys, cloud credentials, `.env`, private keys, token files | everything else |
| `prompt_secret_guard.py` | UserPromptSubmit | a message carrying a secret-shaped value (it never enters the transcript) | ordinary messages |
| `output_secret_scrub.py` | PostToolUse (all) | — (adds an instruction beside a tool output that holds a secret) | nothing added |
| `pdf_guard.py` | PreToolUse Read | a PDF with active content (JavaScript, open actions, launch, embedded files) | a plain PDF |
| `change_script_gate.py` | PreToolUse Write | a change script (`apply*.sh` …) with no log, no ROLLBACK, no `expected:` values or no backup | a script that has all four |
| `audit_events.py` | PermissionRequest/Denied, PostToolUse, PreToolUse | — (records only: permission events, hosts reached, wide-blast commands, sub-agent writes to temp) | — |

## The maintenance window

Protected configuration is changed by the user, not by an agent. When the user wants the agent to
carry out a change, they open a window **from their own terminal**, outside the assistant's
session (the window file lives outside the project, at `maintenance_window_path`, default
`~/.config/reachos/maintenance-window`):

```bash
mkdir -p ~/.config/reachos && chmod 700 ~/.config/reachos
python3 -c "import time; print(time.time() + 30*60)" > ~/.config/reachos/maintenance-window   # 30 minutes
```

The guards honour it only while it has not expired, only up to `maintenance_window_max_minutes`,
and never through a symlinked file or folder; every action it lets through is recorded. A
catastrophic command is refused even inside a window. Delete the file to close it early.

**Why the agent cannot open one.** The file is outside every workspace root, so the workspace
guard refuses it; it is also on the guards' own protected list, which no configuration removes
and no open window lifts, so neither a file tool nor a shell form (`echo … >`, `tee`, `cp`,
`mv`) can create, extend or delete it from inside the session. ⚠️ **That holds only as far as the
guards see.** They read text: a program that writes the file in a way they do not parse (a
compiled binary, a value built at run time) is not stopped by them. The window is only as
strong as the OS sandbox's write-deny on that path — add `~/.config/reachos` to the sandbox's
denied write paths ([`docs/12`](12-os-sandbox.md)), so the layer that sees acts enforces it too.

## Configuring

Everything is in the `security` section of `.claude/reachos-kit.json`: `protected`, `control`,
`workspace`, `inbox`, `sync_roots`, `credential_paths`, `symlinked_roots`, `url_lists`,
`tier_rules`, `maintenance_window_path`, `maintenance_window_max_minutes`. The
defaults and the two example lists are **common industry practice**, not anyone's real
configuration — read them against your own layout before arming a guard, and run the probes
after every change to them.
