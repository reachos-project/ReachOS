# Session log convention -- recent memory that survives a crash

**Problem it solves:** when the session or the terminal dies (a network switch, a dropped remote
connection, a crash), the session loses its in-flight detail. The next session reads the
coordinator file and the memory index, but not "today I tried command X, which failed, then Y,
which worked".

---

## When to apply

Whenever the coordinator opens a **multi-turn iteration** with any of these:

- the user works from an environment where the session can be interrupted (travel, unstable or
  switching networks);
- the iteration is **live debugging** with several attempts at a command or configuration;
- important granular decisions not yet captured in a formal deliverable;
- a material risk of a crash (very long sessions, network switching).

**Not for:** Route 1 answers, single-shot tasks closed in the same turn, work where a crash is
unlikely.

## Procedure

1. **Create the session log** at `projects/<project>/notes/YYYY-MM-DD_<slug>-iteration-log.md`
   with front matter (`status: ACTIVE`, `purpose: read FIRST if the session is resumed`) and five
   required sections: **Context · What failed · What worked (validated) · Pending (by priority) ·
   Current state (snapshot)**.
2. **Add an in-flight entry to the active shelf** pointing at the log ("read FIRST if the session
   is resumed; remove when the iteration closes").
3. **Update it incrementally** at every significant turn (timestamp + what changed + why).
   Faithful, not pretty.
4. **Close it** when the user says "closed" / "validated": add a `## Conclusion`, promote the
   learnings to permanent memory notes, and **remove the in-flight entry** from the shelf (or turn
   it into a closed pointer).

**Passive complement:** the `tool_trail.py` hook writes `state/sessions/<sid8>-recent.md` every N
tool calls. The trail captures activity; the log captures intent. Both are needed.

**At the opening:** if the shelf has an in-flight entry pointing at a log, read the log before
acting in that domain; if the previous session died abruptly, cross-check it with the trail.
