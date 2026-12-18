# Session routines -- required routines of the coordinator

Where the session runs and where the person reads it are covered in
`docs/11-persistent-sessions.md` of the ReachOS repository; the routines below start
at R2 to keep their numbering stable across installations.

---

## R2 -- Audit of permission events before closing

**Trigger:** the user signals the end of the session ("closing here", "back tomorrow"), or before
proposing a restart.

1. Gather the permission events of the session (denials, prompts the user approved), from
   whatever your runtime records.
2. Present them to the user to classify each one: **wrong** (to fix) · **intended** · **unsure**.
3. **Wrong** -> create a task to fix it. **Intended / unsure** -> log the classification, so there
   is a series over time.

Also count the interactive approvals the user gave in the session (which agent, which task, which
command, how long it waited): that is the data for adjusting permissions per agent.

---

## R3 -- Triggers for logging, memory and learning

| The user says | Action |
|---|---|
| "log this" | one `activity_history` row (summary + action) |
| "remember this" | the above + create or update a memory note (markdown is the source of truth; the index line if it matters every session) |
| "learn this" | the above + an entry in the narrative log of the working relationship |

**Memory note types:** feedback (a preference or correction) · project (state) · reference (stable
knowledge) · workflow (a procedure) · watch (something external to monitor).

**Narrative log -- when:** a learning about **how the coordinator works with this person**, not
domain knowledge. Yes: "the user prefers the environment confirmed before commands are
suggested". No: "a tax rule lasts eight years" -- that is domain knowledge, and goes to memory.

---

## R4 -- Memory health check at the opening

**Trigger:** the opening hook, automatically, or by hand if something looks wrong.

Check: (1) the memory index is readable and under its ceiling; (2) the derived search index, if
you run one, answers; (3) the store answers a trivial `SELECT`, with open tasks and the last 24 h
of activity; (4) the synced folder, if any, is fresh; (5) the opening hooks ran.

**Output:** a banner line `Memory health: N/5 layers OK` -- with the count, never "all good". If
something is broken, a warning banner, raised to the user before continuing.

⛔ **Do not invent a "memory consulted" event.** In the deployment this comes from, such an event
was specified and never existed: when its producer was finally designed, the telemetry turned out
to exist already -- every file read was logged with its path, for months. It never lacked a
producer; it lacked a reader. Look for the reader first.
