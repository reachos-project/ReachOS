# Retired instruments -- drain first, mark only what cannot be drained

**Applies to:** any instrument that stops being in force -- a migrated payload, a retired script,
a disabled hook, a disarmed routine, a replaced verifier, a removed agent.

---

## The problem, measured

A retired instrument that **stays in place** does not become harmless: it becomes a silent trap,
because it **still reads as the instrument**.

In one deployment the coordinator read an old copy of a background job's script to understand a
guard, saw the **old** version, and concluded that a fix from the day before had never reached
production. The opposite was true: what ran lived in another folder since a migration, and that
copy was 1 656 bytes behind. The wrong conclusion reached the user before it was undone.

## The order -- and it is not the intuitive one

### 1st -- DRAIN (preferred, almost always possible)

Take the artefact off the path along which people look: archive it **outside the code tree** and
remove it from its place, with a `MANIFEST.sha256` and a `README` giving the **restore order** in
case it is still a safety net for something.

**Before removing:** `grep -rn "<path>"` across the tree to enumerate consumers, and name the
conditional ones (for example a rollback job that runs only if someone reverts).
⚠️ **`grep` finds MENTIONS, not consumers.** A pre-check once stopped a drain for an "external
caller" that was prose inside a payload quoting the script's name -- true to grep, false to fact.
Open the hit before treating it as a dependency.

⭐ **WHERE it goes -- one name.** What stopped being in force lives in `_superseded/` inside the
working folder, with a `MANIFEST.sha256` (**absolute paths** -- with relative names `shasum -c`
resolves against the working directory and reports `FAILED` on everything, which reads as
corruption) and a `README` with the restore order. One name, not three: three names in the same
tree are three habits, and whoever looks for what was drained has to guess which one was used.
`_superseded` because it says the relation (something replaced it), not the age.

⭐ **WHEN a rollback net is drained.** A net -- a verbatim backup, a pre-patch payload -- is not
eternal. Four steps, and the fourth is not optional: (1) patch with a dry run and the net beside
it; (2) the user's dated go-ahead; (3) **validation** that what it touched is stable; (4) **drain
the net AND write the reason and the solution into the domain's manual.** Without step 4 the net
lives forever and nobody watches it -- one count found 99 net folders, two with no consumer at
all. A net with no clock is debt; a net drained before the problem is solved is loss.

⚠️ **Archive the version WITHOUT a marker.** An archived file that says "this is not the copy that
runs" lies on the day it is restored.

### 2nd -- MARK -- only what cannot be drained

When the artefact must stay (it is read by absolute path, it is a rollback net at a fixed path,
it shares a folder with live state), write a header that **asserts no state** and points to a
verifier.

⛔ **Marking is the lesser remedy, for a mechanical reason: a header at the top does not protect
whoever enters in the middle.** In the case above the file was reached by `grep -n` with a path
typed from memory and read from line 566 -- the first line was never seen. That is how code is
read with tools, nearly always.

⛔ **A marker that asserts state lies on the first day the state changes.** One script said
"DRAFT -- NOT APPLIED" when it was live; it was corrected to "LIVE in production"; a migration made
it inert the next day. Two generations, two lies. The third is avoided by not declaring.

### 3rd -- VERIFY by discovery, not by declaration

A verifier that compares what is **in force** with what is in the tree, and that finds new cases
by itself.

⚠️ **It is only worth something if it is silent in the nominal state.** With two copies left to
drain, it reports 2 forever -- and an alarm that fires in the nominal state is learnt to be
ignored. **Draining is what gives the verifier's silence back its meaning.**

## Why this is a rule and not zeal

The cost is not the artefact taking space -- it is **producing a wrong conclusion that looks like
reading the code**. Nothing in the file warns; `grep` finds it; the tool opens it in the middle.
The three defences are the same defence at different points of the path: **take it off the path ·
warn on the path · measure the path.**
