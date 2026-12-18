# Memory-writing authority -- where the approval gate goes, and how a note says what it knows

---

## Principle: the body and the index are different risks

- **The body** (`memory/<file>.md`) is read on demand -- by search, by an explicit read. A wrong
  body sits there until something asks for it.
- **The index line** (`memory/MEMORY.md`) is loaded into **every** session. A wrong line changes
  the coordinator's behaviour directly, every time.

Put the approval gate **where the risk is**: an index line deserves more scrutiny than a body.

## Policy per tier

| Tier | Applies to | Regime |
|---|---|---|
| **1 -- free write (body only)** | `reference_*` notes | the body is written without approval **only if** all hold: the `reference_` prefix; front matter with `source:`; that source points at something verifiable (file + line range, URL + retrieval date, literal command output, a store query and its result, a release identifier); and a validating helper accepted it. Otherwise it falls back to approval. |
| **0 -- the index** | `memory/MEMORY.md` | free write, **reviewed after**: a two-sided diff against a snapshot -- at the opening (catches a crash-path change) and at the close (the user reverts any line), then the snapshot is re-baselined. Deleting or clobbering the index stays blocked at the shell boundary. |
| **2 -- approval** | `workflow_*`, `watch_*` | semi-narrative; body and index line need the user's yes |
| **3 -- approval** | `feedback_*`, `project_*` | narrative claims about the user's preferences or a project's state; body and index line need the user's yes |

Why the index can be free-written but reviewed after: a poisoned index line triggers nothing
irreversible by itself (the irreversible targets have their own destructive-act gates); the risk
that sets it apart is **silent propagation**, which is better met by detection and reversal within
a bounded delay than by a prior block that gets in the way of every legitimate write.

## Review queue: enqueue at write time, audit on demand

After writing a body **or** an index line, in the same turn, the coordinator enqueues it for
audit, with the **real content** (the full body for a new note, a diff for a change) -- so the
review is of what was written, not of a summary. It also runs the provenance check on the note
(`source:` present and substantive; provenance labels counted). The write stays free; the control
is audit, not mandatory review:

- the opening shows only the count and the anomalies a heuristic flags;
- the full audit is rendered on demand;
- reversal is total: markdown is the source of truth, the activity log names the path, and the
  derived index is rebuilt.

⛔ **Coupling invariant.** The index and body writes may be freed only if **both** controls are
live in the same change: the two-sided diff **and** the review queue. Freeing the write without
either is the one net-negative outcome -- halt.

Defence in depth: the audit cross-checks the queue against the activity log; a write event with
no queue item means the enqueue failed, and is flagged.

---

## Provenance convention

⛔ **Every claim of weight in a note carries HOW it is known.** In the deployment this comes from,
one note needed thirteen rewrites in a day and carried three false conclusions -- all from
verdicts written without a status; the worst of them was an inference by elimination promoted to
a title.

| Label | Must state | If it cannot |
|---|---|---|
| `[MEASURED]` | the command or `file:line` **and** the date | it is not measured -- change the label |
| `[READ]` | the URL or document **and** the date | same |
| `[REPORTED]` | **who** said it (agent, session) | -- |
| `[INFERRED]` | **from what** it was deduced | -- |

⛔ **`[INFERRED]` can never be a title or an index line.** The index loads every session and
whoever enters a file in the middle reads its heading: an inference promoted to a title becomes a
fact **by position**, without anyone deciding it.

⭐ **Promotion `[REPORTED]` -> `[READ]` needs independent corroboration,** and the reason for the
promotion is written. An agent's report on its own stays `[REPORTED]`.

## Two front-matter fields, and the difference between them is the point

| Field | Behaves like | Dates anything? |
|---|---|---|
| `mtime` | last edit | no -- lost at every write |
| `modified:` | last edit | no -- updated by design |
| **`created:`** | **written once, never touched** | **yes** |

`source:` and `created:` are written **for every note type**, not only the validated tier. In one
measurement over about 850 notes, `source:` was present on 75 % of the type whose writer
validated it, and on 4 % of a type nobody validated: the validation produces the difference;
discipline alone did not. A source **reconstructed** after the fact carries
`[reconstructed YYYY-MM-DD]` and the route (from the activity log / from the body). Without the
mark the field lies about itself.

## Constraint on content

Memory bodies -- and the review queue that copies them in clear -- **must not** contain
special-category personal data, secrets, or re-identification keys. Those live in their own
stores, never in a memory note.
