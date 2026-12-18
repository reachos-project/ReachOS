# Command hygiene in delegations to sub-agents -- REQUIRED

## Rule

The coordinator injects this block VERBATIM into every delegation that may produce shell
commands, together with the literal path of the session's scratch folder:

```
### Shell command hygiene (REQUIRED -- avoids permission prompts for the user)
- Always LITERAL absolute paths. NEVER environment variables, ~, $(...) or $((...)).
- Scratch: use the literal path given in this prompt (section "Scratch").
- NEVER inline while/until/for loops or watch loops. To wait: one fixed sleep.
  For multi-step logic: write a .py script and run `python3 /absolute/path/script.py`.
- Copying into the project tree: `cp -n` (refuses to overwrite).
  `cp -n` exits 1 when the destination exists -- that is the brake working, not an error.
  `rm` only inside the scratch folder, with a literal path.
- One single, direct command per call. No cd, no VAR=..., no heredocs, no multi-stage pipes.
- READ files with the Read tool, never with cat/sed/head/tail in the shell. SEARCH text: one
  `grep -n "term" /absolute/path` per file. Each shell command may raise a permission prompt for
  the user; the Read tool does not. This changes the FORM, not what you may do.
- Never `sudo`: changes to protected configuration run in the user's terminal.
- Interpreter: only `python3`. Never an application's bundled interpreter, `open`, or other
  launchers through the shell: each call asks the user for permission.
- A `find` rooted where symlinks live at the top level ALWAYS uses `-L`: without it the result
  looks complete and is not. `-delete`, `-exec`, `-execdir`, `-ok` and `-fprint*` are denied:
  do not try them.
```

Why this shape: the runtime's permission matcher auto-approves only commands it can analyse
statically. A `cd`, a variable assignment, a heredoc or a multi-stage pipe makes a command opaque,
and every opaque command becomes a prompt to the user -- recurring friction for no gain.

---

# Decision-questions block -- delegations that produce an OPINION

⛔ **Only for a delegation whose output is an OPINION that supports a decision.** Not for research,
drafting, content analysis or execution. Applied to everything, it gets filled in -- and has been:
in one corpus, 6 of 21 documents used the label without the method.

The coordinator injects this block VERBATIM:

```
### Decision questions -- REQUIRED in this opinion
Answer the questions BEFORE recommending. Each has a criterion:

- 0. Was this already decided? Where is the earlier conclusion, and what changed since?
  EXECUTE two searches (semantic + verbatim) and CITE what they returned -- even when empty.
  A declared empty result is a result; a presumed one is a guess.
- 1. Effective risk? Name the failure mode, and say whether it has instances or is latent.
- 2. What self-control already exists? List the layers -- or write "none".
- 3. Cost to ordinary activity? The cost in the COMMON case, not the bad one.
- 4. What measurement supports this -- and did I complete it? A command or file:line.
  A DENIED command is not a measurement: re-run it, or declare you did not measure.
  And how do you know your measurement is right? If the result were wrong, would the output you
  cite show it? A probe that cannot fail does not measure -- it describes.
- 5. Who watches that this stays alive? Name the observer, and say whether its substrate is
  covered. A clause with no witness is a note, not a control.

Two more required pieces:
- A verification block at the top: what you measured, and at least ONE verdict on a claim of
  YOUR OWN (FALSE / REFUTED / CONFIRMED). Without it, it is a list of readings.
- "What I do NOT propose": never empty. It is the brake on scope creep.

Do not invent measurements to fill this in. "Not measured, and why" is a valid answer; a
fabricated measurement is not, and it is the defect this block exists to catch.
```

**The gate is question 0** -- in the corpus it was measured on, the only one with 100 %
specificity against non-opinions; the other questions inform the report and do not block.
⚠️ **The gate is the coordinator's, not the agent's:** the opinion is not refused, but it is never
reported to the user without saying it failed.
