# INSTALL — running ReachOS on Claude Code

> **Scope.** The rest of this repository describes patterns. This page turns them into a working
> installation on **one** runtime: Claude Code (Anthropic PBC). It names the files the runtime
> actually reads, where they go, how hooks are registered, and how to prove each step works
> before moving to the next. Behaviour of the runtime is as observed and documented in
> [`docs/14-runtime-observed.md`](docs/14-runtime-observed.md) — re-measure on your own host.
>
> *Claude, Claude Code and Anthropic are trademarks of Anthropic PBC. This project is not
> affiliated with or endorsed by Anthropic PBC; see [`NOTICE`](NOTICE).*

What ships: the file map, the store, the session opening and closing, the three compaction
mechanisms (plus an optional gate), the method and operations skills, the rules, the delegation
hook, and the behaviour gates. The security hooks are a separate, optional step (step 11): the
onboarding interview asks whether you want them.

---

## 0 — Prerequisites

| Need | Why | Check |
|---|---|---|
| Claude Code, recent build | the runtime this page targets | `claude --version` |
| Python 3.8+ as `python3` on `PATH` | every kit hook and tool is a stdlib-only Python script | `python3 --version` |
| A project folder you control | everything below lives inside it | — |

**Platform notes.**
- **macOS / Linux:** as written.
- **Windows:** two differences matter. (1) Claude Code's OS-level sandbox (capability 6 in
  [`docs/13`](docs/13-runtime-requirements.md)) is not available there, so step 7 of
  `docs/13`'s instantiation order has no substrate — the rule layer is all you have. (2) Hook
  commands are run through a shell; make sure `python3` resolves in it (on some installs the
  interpreter is `python` or `py -3` — edit the commands accordingly). Re-measure; this page was
  exercised on macOS only.

---

## 1 — The file map: template → the file the runtime reads

The repository's templates use neutral names. The runtime does not. **This table is the single
most important thing on the page** — without it nothing below is found by the runtime.

| Repository | Goes to (inside your project) | Read by the runtime how |
|---|---|---|
| `templates/ORCHESTRATOR.template.md` | **`CLAUDE.md`** (project root, exactly this name) | loaded automatically into every session |
| `templates/MEMORY-INDEX.template.md` | `memory/MEMORY.md` — and add the line `@memory/MEMORY.md` to `CLAUDE.md` | loaded with `CLAUDE.md` through the `@` import |
| `templates/ACTIVE.template.md` | `ACTIVE.md` (project root) | **not** auto-loaded; the opening reads it on purpose |
| `templates/agents/agent.template.md` | `.claude/agents/<slug>.md`, one file per agent | the dispatcher reads `name` / `description` / `tools` / `model` |
| `templates/rules/rule.template.md` | `.claude/rules/<rule>.md` — or inline in `CLAUDE.md` | see the runtime's documentation for rule loading on your build |
| `templates/skills/skill.template/SKILL.md` | `.claude/skills/<name>/SKILL.md` | listed by name and description; loaded when invoked |
| `kit/claude/rules/*.md` | `.claude/rules/<rule>.md` | rules: the published set, to adapt (step 6) |
| `kit/claude/hooks/*.py` | `.claude/hooks/` | run by the runtime **only if registered** in `.claude/settings.json` |
| `kit/claude/skills/<name>/SKILL.md` | `.claude/skills/<name>/SKILL.md` | as above |
| `kit/claude/reachos-kit.example.json` | `.claude/reachos-kit.json` | read by the kit's own scripts (paths, ceilings, language) |
| `kit/settings.example.json` | merged into `.claude/settings.json` | the runtime: hook registration and permission rules |
| `kit/tools/*` | `tools/` | called by hooks and skills; never by the runtime directly |
| `examples/db/schema.example.sql` | (created by `tools/store.py init`) → `state/assistant.db` | the kit's store |

⚠️ **Why the kit ships as `kit/claude/` and not `.claude/`:** a `.claude/` folder at the top of
this repository would be picked up by Claude Code the moment you open the repository itself in
it — its skills would load into *your* session. The kit is inert until you copy it.

⛔ **A hook file in `.claude/hooks/` does nothing by itself.** Hooks run only when an entry in
`.claude/settings.json` registers them for an event. This is the second thing third parties miss.

**Probe (from your project root, after step 3):** `python3 tools/kit_probe.py layout` — positive:
every kit file is where the runtime looks; negative: the probe reports a file that is absent.

---

## 2 — The coordinator file and the agents

```bash
cp <repo>/templates/ORCHESTRATOR.template.md CLAUDE.md
mkdir -p .claude/agents
cp <repo>/templates/agents/agent.template.md .claude/agents/<your-first-agent>.md
```

1. Replace every `{{TOKEN}}` in `CLAUDE.md` (see the token table in the [README](README.md)).
2. Check that `CLAUDE.md` holds the line `@memory/MEMORY.md` (the template already does) — this
   is what makes the memory index load in every session.
3. Run the onboarding interview ([`templates/onboarding-interview.md`](templates/onboarding-interview.md))
   with the person the system works for, and write its answers into `CLAUDE.md`.
4. Create the agent named in `memory_agent` (step 3) — the compaction close in step 7 delegates
   its reading to it. The worked example's `knowledge-steward` is a good starting point:
   [`examples/halcyon-consulting/agents/knowledge-steward.md`](examples/halcyon-consulting/agents/knowledge-steward.md).

**Probe:** start a fresh session and ask *"What is your coordinator's name, and which agents can
you delegate to?"* Positive: it answers from `CLAUDE.md` and lists your agents. Negative: rename
`CLAUDE.md` temporarily, start a fresh session, ask again — it must not know. (This is the
control that proves the file, not the model's guess, produced the first answer.)

---

## 3 — Copy the kit, configure it, create the store

From your project root:

```bash
mkdir -p .claude/hooks .claude/skills .claude/rules tools
cp -Rn <repo>/kit/claude/hooks/. .claude/hooks/
cp -Rn <repo>/kit/claude/skills/. .claude/skills/
cp -Rn <repo>/kit/claude/rules/. .claude/rules/
cp -Rn <repo>/kit/tools/. tools/
cp -n  <repo>/kit/claude/reachos-kit.example.json .claude/reachos-kit.json
python3 tools/store.py init
```

`-n` never overwrites a file you already have. Then:

- Edit `.claude/reachos-kit.json` if your paths differ from the defaults (relative paths resolve
  against the project root). `summary_language` sets the language of compaction summaries;
  `memory_agent` names the agent from step 2.4.
- Add to your `.gitignore`:
  ```
  state/
  ```
  `state/` holds the store, the index snapshot and the compaction handovers — and the handovers
  contain the user's words verbatim (step 7).

`tools/store.py` is the kit's only writer to the store: `init`, `log-activity`, `task-add`,
`task-update`, `task-list`, `interaction-add`, `deliverable-add`, `deliverable-rate`,
`agent-add`, `query` (read-only), `health`. Task statuses are `open`, `in_progress`, `review`
(delivered, not yet verified), `completed`, `cancelled`, `failed`.
Run `python3 tools/store.py --help`.

**Probe:** `python3 tools/kit_probe.py store` — positive: `init` creates the database (mode
`0600`, in a `0700` folder), a write lands, a second `init` keeps the data; negative: a write before `init` is refused, `query` refuses
a `DELETE` and the row survives, an update to a missing task is refused.

---

## 4 — Memory index, active shelf, snapshot

```bash
mkdir -p memory
cp -n <repo>/templates/MEMORY-INDEX.template.md memory/MEMORY.md
cp -n <repo>/templates/ACTIVE.template.md ACTIVE.md
```

Fill both in and **delete the instruction comment** at the top of the memory index (the
template says why). Keep `memory/` for one-file-per-note warm memory
([`templates/memory-note.template.md`](templates/memory-note.template.md)).

**Probe:** `python3 tools/kit_probe.py memory` — positive: both files exist, the index is under
its ceiling (`index_max_kb`) and the template comment is gone; negative: the check sees an
absent file as absent.

---

## 5 — Session opening and closing

The two skills are already in `.claude/skills/` from step 3. Now register the opening hook, so
the opening runs *without being asked* (capability 4 in `docs/13`):

**Merge** `kit/settings.example.json` into `.claude/settings.json` (create it if absent — but
never overwrite an existing one; merge the `hooks` and `permissions.deny` blocks by hand). The
example registers these hooks — none of them can block:

| Event | Matcher | Command | What it does |
|---|---|---|---|
| `SessionStart` | `startup\|resume\|clear` | `tools/session_gather.py hook` | gathers once and injects the digest; asks for the `session-start` skill |
| `SessionStart` | `compact` | `.claude/hooks/compact_rehydrate.py` | step 7 |
| `PreCompact` | — | `.claude/hooks/precompact_handover.py` | step 7 |
| `PreToolUse`, `PostToolUse`, `PostToolUseFailure` | `Agent\|Task` | `.claude/hooks/delegation_tracker.py pre\|post\|fail` | step 8 |
| `SubagentStop`, `UserPromptSubmit` | — | `.claude/hooks/delegation_tracker.py stop\|notif` | step 8 |
| `PostToolUse` | (every tool) | `.claude/hooks/tool_trail.py` | crash-resilient trail; tool errors to the store |

Every command has the same shape, and the shape matters:

```
python3 "$CLAUDE_PROJECT_DIR/<path>.py" || exit 0
```

(The delegation hook uses the equivalent `sh -c '…; exit 0'` form, which also covers an
interpreter that fails to start.)

- `$CLAUDE_PROJECT_DIR` is set by the runtime for hook commands; it keeps the command working
  from any working directory.
- `|| exit 0` is **not optional**. If the script is missing, `python3` exits with status 2 — and
  on a pre-tool event a status-2 exit **blocks the tool call**. One deleted file would then block
  every tool in the session. The guard turns a broken hook into a silent no-op, which is the
  right direction for a behaviour hook. (Kit hooks already exit 0 on any internal error.)

⚠️ The example's `permissions.deny` block is a **generic illustration** — secrets files, SSH and
cloud credentials, `sudo`, force-push. It is deliberately not anyone's real deny list, and it is
not a security design: see [`docs/05-guardrails.md`](docs/05-guardrails.md) and
[`docs/12-os-sandbox.md`](docs/12-os-sandbox.md). Never ship an empty one: that teaches insecurity.

Restart Claude Code after editing settings.

**Probes:**
- `python3 tools/kit_probe.py settings` — positive: the three kit hooks are registered and point
  at files that exist, each guarded with `|| exit 0`, and a deny list exists; negative: a
  command naming a missing, unguarded script is flagged.
- `python3 tools/kit_probe.py gather` — positive: four layers answer, the sweep classifies a
  fixture shelf correctly (2 OK · 1 unanchored · 1 dangling · 2 actionable), the overdue clock is
  reported, the first run creates the index baseline; negative: a line added to the index
  without a close is surfaced, a block still open after its clock was acked is drift, and a shelf
  whose anchors resolve to nothing raises `CRITERION BLIND`.
- `python3 tools/kit_probe.py startup` — positive: the hook emits the digest at startup;
  negative: it emits nothing on `source: compact`, and exits 0 on malformed input.
- **Live:** start a new session. The first answer should offer the opening banner. Type
  `/session-close` at the end of it.

---

## 6 — Rules and skills

They were copied in step 3. Now adapt them — they are a working set, not decoration.

**Rules** (`.claude/rules/`). Read each once and replace what is specific to someone else:

| Rule | Adapt before use? |
|---|---|
| `autonomy-criterion.md` | yes — the "autonomous" list is your user's to set; the two-item closed list generalises |
| `smart-routing.md` | **yes** — the delegation map is an example roster |
| `model-routing.md` | yes — the zone matrix is an example; drop it if you do not route models |
| `language-diacritics.md` | yes — fill in `{{PREFERRED_LANGUAGE}}` and the variant |
| `session-routines.md`, `memory-writing-authority.md` | review the tiers and triggers |
| `socratic-advisory-norm.md`, `epistemic-humility.md`, `subagent-command-hygiene.md`, `subagent-write-doctrine.md`, `retired-instruments.md`, `session-log-convention.md`, `pre-apply-validation.md`, `store-usage.md`, `semantic-search-usage.md` | usable as they are |

**Skills** (`.claude/skills/`):

| Skill | What it does |
|---|---|
| `session-start`, `session-close`, `session-gather` | step 5 |
| `quality-gate` | Rule 4: nine blocking checks, three warnings; the mechanical ones run `tools/quality_check.py` |
| `write-plan`, `brainstorm-before-build` | plan with done-criteria; read-only discovery before building |
| `grill-me` | pre-kick-off interrogation, one decision at a time, ending in a decision memo |
| `memory-maintenance`, `kaizen`, `db-health`, `team-status`, `system-audit` | operations over the store and memory |
| `hire` | add an agent: research → persona → registration |
| `on-demand-mcp` | load MCP tools only when needed, only from approved servers |
| `biostats`, `psychometrics` | domain analysis in R (need R installed) |
| `rebuild-dashboard` | a static HTML view of the store (`tools/dashboard.py`) |

**Probe:** `python3 tools/kit_probe.py qg` — positive: a clean document passes every check, the
dashboard is generated; negative: each check catches its own defect, and a format the verifier
does not read returns `3` (not measured), never `0`.

---

## 7 — Compaction: handover → rehydrate → segment close → (optional) gate

Compaction rewrites the conversation: it keeps a summary and a short tail and discards the rest
([`docs/14`](docs/14-runtime-observed.md) §"The turn, and the shape of a session"). Anything said
only in the discarded part survives only if the summary kept it. In one deployment, before these
mechanisms existed, across six compactions, 42 of 81 material items existed only in the summary
or the preserved tail. Install
the three pieces in this order — each one depends on the previous.

### 7a — Before: `precompact_handover.py` (PreCompact)

Writes `state/compact/<sid8>_<UTC>.md` with the segment since the last compaction: the user's
messages **verbatim**, the conversation without tool output, and the files written (temporary
paths marked *EPHEMERAL*). Prints instructions for the summary (decisions, pending items with
where they are recorded, what was already answered). **Never blocks.**

⚠️ **Privacy property:** the handover holds the user's words verbatim. It is created `0600` in a
`0700` folder. Keep `state/` out of version control and out of any synced or shared folder.

**Probe:** `python3 tools/kit_probe.py precompact` — positive: one handover, mode `0600`, user
messages verbatim (including one typed during a turn), temporary writes marked, instructions on
stdout with no block decision; negative: text from before the previous boundary and injected
reminders are excluded, malformed input still exits 0, a compact folder that already existed
with mode `0755` is tightened to `0700`, and a line break inside a written file path cannot add
a line of its own to the handover or to the summary instructions.

### 7b — After: `compact_rehydrate.py` (SessionStart, matcher `compact`)

The session-start event fires again after a compaction, with a source value saying so — the only
re-injection point. The hook tells the model to read the shelf, lists this session's segments
that have no `.closed` mark (found by **discovery**: a close that failed reappears next time),
runs a rule-based pre-triage on each (`<handover>.triaged`), gives the mandate for the reading
agent, and states when the last reply was sent before the compaction.

**Probe:** `python3 tools/kit_probe.py rehydrate` — positive: the open segment is named and
pre-triaged, and the pre-triage catches a "from now on" rule and a task id; negative: another
session's segments are not listed.

### 7c — Closing a segment: `tools/segment_close.py`

```bash
python3 tools/segment_close.py status
python3 tools/segment_close.py close <handover> --acts "shelf: deck entry updated; memory: feedback_x written"
```

`close` logs `segment_closed` to the store **first** and writes `<handover>.closed` only if the
log succeeded: no log, no mark, and the segment reappears — the safe direction. The triage
lexicon is English; set `triage_lexicon` in `.claude/reachos-kit.json` for another language.

**Probe:** `python3 tools/kit_probe.py segment` — positive: a close with acts logs and marks, and
the segment stops being listed; negative: empty acts are refused, a file outside the compact
folder is refused, and with no store to log to no mark is written.

### 7d — Optional, last: `segment_gate.py`

The rehydrate hook *reminds*. In one deployment the reminder alone was not enough: eight
segments in a row were left unclosed. The gate *holds*: while this session has an open segment
whose reading agent was not launched, it **denies every tool** outside a free list (`Agent`,
`Task`, `Read`, `ToolSearch`, `AskUserQuestion`). Launching an agent whose prompt contains the
handover's path writes `<handover>.launched`, which opens the gate for `launched_ttl_hours`.

⛔ **Read before installing.** It denies tools to the whole session — sub-agents included — until
the agent is launched. It fails **open** on any error, and it is **off until armed**. Install it
only after 7a-7c have run cleanly through at least one real compaction.

1. Merge `kit/settings.segment-gate.example.json` into `.claude/settings.json`.
2. Arm it: in `.claude/reachos-kit.json`, set `segment_gate.since` to the current UTC time as
   `YYYYMMDDTHHMMSS`. Only handovers written after that moment count, so arming never asks you to
   read a backlog.
3. To disarm: set `since` back to `null`. To remove: delete the two entries from settings.

⛔ **Escape from outside the session.** If the gate ever holds a tool you need — including the
`Edit` you would use to disarm it — do not fight it from inside the session. Open
`.claude/reachos-kit.json` in any editor outside Claude Code and set `segment_gate.since` to
`null`, or delete the two segment-gate entries from `.claude/settings.json`. Both take effect on
the next tool call; neither needs a tool inside the session.

The gate recognises a launch by finding the handover's path in the agent's prompt. It compares
decoded text, with the path normalised for case and separators on your OS, so folders whose path
holds quotes or backslashes (every path on Windows) work as well as plain ones.

**Probe:** `python3 tools/kit_probe.py gate` — positive: armed with an open segment, `Bash` is
denied, `Read` stays free, launching the agent writes `.launched` and `Bash` passes again, also
for a compact folder whose path holds a quote and a backslash; negative: not armed, nothing is
held; another session is not held; malformed input fails open; an agent prompt that does not name
the handover leaves the gate shut.

---

## 8 — Delegation hook

`delegation_tracker.py` is registered by step 5's settings. On every `Agent`/`Task` call it
creates a task `in_progress` (or reuses task N when the prompt opens with `task #N`), links it to
the call, logs the usage counts, and on delivery moves it to `review` — **never** to `completed`,
which is yours after checking the work. A launch that fails leaves `failed`, not a ghost. The
store gets the short `description` (scrubbed of secrets, paths and control characters) and
structured metadata — never the prompt. It never blocks and writes nothing to stdout.

**Probe:** `python3 tools/kit_probe.py delegation` — positive: a task in progress for the agent,
usage logged, `review` on delivery, `task #N` reused; negative: no prompt text, secret or path in
the store, a late notification does not reopen a closed task, a failed launch leaves `failed`,
and a missing script exits 2 bare but 0 inside the wrapper.

## 9 — Behaviour gates (optional)

Merge `kit/settings.behaviour-gates.example.json` into `.claude/settings.json`.

| Gate | Event | Refuses |
|---|---|---|
| `language_gate.py` | `PreToolUse Write\|Edit` | new Markdown prose in your language written without its diacritics — **off until** `language_gate.locale_file` points at a locale file |
| `shelf_glyph_gate.py` | `PreToolUse Write\|Edit` | an in-flight glyph in the middle of a shelf line, where the sweep cannot see it |
| `backtick_quote_guard.py` | `PreToolUse Bash` | a backtick inside double quotes, which the shell runs as a command |
| `limit_claim_gate.py` | `Stop` | ending a turn on "I don't have access / this step is yours" without consulting the capability registry (`claim_gate.registry_path`), or on "the file does not exist" without enumerating |

⛔ **Gates are registered differently.** They block by exiting 2, so `|| exit 0` would turn every
block into a pass. Their commands are `test -f <script> || exit 0; python3 <script>`: a missing
script is still a silent no-op, and a refusal still reaches the model. `kit_probe settings` flags
a gate wrapped the wrong way.

Each gate judges only what the write **adds**, and each has a declared, traced valve (an anchored
override line with a reason). Create the capability registry the claim gate points at: a note
listing what the assistant can reach and how, with the anchor line from `claim_gate.registry_anchor`.

**The language gate's locale.** Two example locale files ship in `tools/locales/`:
`pt.example.json` (Portuguese) and `el.example.json` (Modern Greek, monotonic). Point the gate at
one in `.claude/reachos-kit.json`:

```json
"language_gate": { "locale_file": "tools/locales/el.example.json" }
```

For another language, copy one of them and edit five things: `language` (the name the refusal
message prints); `markers` (frequent short words that tell the text is in this language -- include
the unaccented spelling of any that carry an accent, or unaccented text will not be recognised);
`forms` (pairs `[written without accents, correct]`); `diacritics` (every accented letter of the
language, lower case); and `min_density`. Two rules keep the list honest. A pair goes in only if
its unaccented side is **never** a correct word: a homograph such as Greek `που`/`πού` or
Portuguese `esta`/`está` would refuse correct text, so it stays out (the Greek file lists the ones
left out under `_not_judged`). And each pair should come from a source you can name -- the Greek
file says in `_source` which frequency list it started from and where the spelling was checked.
Set `skip_all_caps: true` for a language that writes capitals without accents, as Greek does.

**Probe:** `python3 tools/kit_probe.py gates` — for each gate, the defect is refused and the
correct form passes (accented text, a glyph at the line start or in backticks, single quotes,
a quoted heredoc, a claim after opening the registry, an absence claim after `ls`), plus: the
language gate judges nothing until configured, it is run with both example locales (Portuguese
and Greek: unaccented text refused, the same text accented passes, homographs and monosyllables
not judged, decomposed accents and all-capitals headings pass, other languages not judged), and
the claim gate forces at most one correction per turn.

## 10 — Routines (optional)

[`examples/routines/routines.example.json`](examples/routines/routines.example.json) is a
neutral routine registry for a heartbeat daemon ([`docs/06-heartbeat.md`](docs/06-heartbeat.md),
[`docs/09-clocks-and-routines.md`](docs/09-clocks-and-routines.md)): each routine has a
recurrence, a completion criterion read from the store, and an autonomy class. Every one starts
disarmed.

---

## 11 — Security hooks (optional — the onboarding interview asks)

The design, layer by layer, is [`docs/16-security-hooks.md`](docs/16-security-hooks.md). The
guards are in `.claude/hooks/security/` (copied in step 3 with the other hooks); the example
lists in `tools/security/`.

1. **Configure first.** Add a `security` section to `.claude/reachos-kit.json` with your
   `protected` paths, `workspace` roots, `inbox`, `sync_roots`, and point `url_lists` and
   `tier_rules` at your own copies of the examples. The defaults are illustrations.
2. **Register the ones you chose.** Merge the matching entries of
   `kit/settings.security.example.json` into `.claude/settings.json`, as they are. Guards block
   on purpose, so they never end in `|| exit 0`; their `test -f <script> || { …; exit 0; }`
   prefix lets a missing guard through but writes a `guard-missing` line to the security log and
   a warning to stderr (to fail closed instead, see `docs/16`). `kit_probe settings` flags a
   guard wrapped the wrong way, or registered so that its absence leaves no trace.
3. **Restart, then probe.** `python3 tools/kit_probe.py security` runs two probes per guard —
   one defect that must be refused, one ordinary case that must pass — plus: the memory index
   write is recorded; the agent cannot open, extend or delete the window nor touch the event
   logs, with a window closed or open; a window longer than the cap is not honoured; the guards,
   their settings and the security lists cannot be moved, copied out or hard-linked away; a
   missing guard leaves a trace; `bash -c`, `python3 -c`, `xargs rm` and `tee` are read; cloud
   metadata endpoints are refused; a catastrophic command has no escape; audits never block or
   print; a symlink planted at the log's name is not followed; and **no secret value reaches the
   security log** — passwords in URLs, tokens in query strings, tokens in a denied command and
   values in denied SQL are all checked.
4. **Maintenance window**, for when you want the assistant to carry out a change to protected
   configuration. Open it from your own terminal, outside the assistant's session (never ask the
   assistant to — the guards refuse it, and that refusal is the point):
   ```bash
   mkdir -p ~/.config/reachos && chmod 700 ~/.config/reachos
   python3 -c "import time; print(time.time() + 30*60)" > ~/.config/reachos/maintenance-window
   ```
   Delete the file to close it early. Add `~/.config/reachos` to the OS sandbox's denied write
   paths (`docs/12-os-sandbox.md`): the guards read text, the sandbox stops the act.

⛔ These guards are **one layer**. They read text, not behaviour; the OS sandbox
(`docs/12-os-sandbox.md`) is the layer that sees acts, and the deny list in settings stays in
force. Do not remove either because a guard is installed.

## 12 — Run every probe

```bash
python3 tools/kit_probe.py all
```

Every probe prints `PASS` or `FAIL`, the line at the end counts them, and the exit status is 0
only if all passed. Behaviour probes run your installed scripts, in place, against throw-away
data in a temporary folder: they never copy your files and never write to your store, shelf,
index or compaction folder. The data folder is left for inspection and its path is printed.

⭐ Two probes per step, one that must pass and one that must be caught. A probe that only ever
says PASS has not shown it can see a failure ([`docs/15-verification.md`](docs/15-verification.md)).

## 13 — One real session, end to end

1. Start Claude Code in the project. The opening banner appears (or ask for `/session-start`).
2. Do a small piece of real work that delegates once.
3. Run `/compact`. Check that `state/compact/` has a new handover and that the next answer
   mentions the segment close.
4. Close the segment after the reading agent reports (`tools/segment_close.py close ...`).
5. Run `/session-close`. Check that `state/memory-index.snapshot` was refreshed and that
   `python3 tools/store.py query --sql "SELECT action, occurred_at FROM activity_history ORDER BY id DESC LIMIT 10"`
   shows `session_start`, `compact_handover`, `compact_rehydrated`, `segment_closed`, `session_close`.

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| A hook never seems to run | not registered in `.claude/settings.json`, or the session was not restarted after editing it |
| Every tool call is blocked | a pre-tool hook command without `|| exit 0` whose script is missing; or the segment gate is armed with an open segment (read its message: it names the segment). Escape from outside the session: set `segment_gate.since` to `null` in `.claude/reachos-kit.json` with any editor (step 7d) |
| The opening banner says `CRITERION BLIND` | the shelf's anchors resolve to nothing — wrong `warm_memory_dir`, store not initialised, or paths written relative to the wrong root |
| A hook "warned" but the model never saw it | it wrote to stderr and exited 0; only stdout reaches the model ([`docs/14`](docs/14-runtime-observed.md) §"Hooks") |
| `segment_close.py close` refuses with "not logged" | the store is missing: `python3 tools/store.py init` |

## Licence

Everything under `kit/` is Apache-2.0 ([`LICENSE`](LICENSE)); this page is CC-BY-4.0
([`LICENSE-docs`](LICENSE-docs)).
