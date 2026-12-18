# Pre-apply validation -- changes to protected configuration

**Origin:** in the deployment this comes from, the coordinator proposed applying an amendment
without cross-checking it against a hotfix that had already made it obsolete. Applying it would
have shrunk the deny block from 92 entries to 9.

---

## Principle

**Before proposing to the user the apply of any amendment to protected configuration,** run a dry
run that validates its assumptions. If the state the amendment assumes differs from the current
state, **HALT** and re-assess the amendment before asking the user to act.

## Scope

| Kind of amendment | Files |
|---|---|
| Sandbox / permissions | user and project `settings.json`, `settings.local.json` |
| Hooks | `.claude/hooks/*`, hook entries in settings |
| Doctrine | the coordinator file, `.claude/rules/*.md` |
| Agents | `.claude/agents/*.md` |
| Scripts run at session start | anything the opening hook invokes |
| Critical memory | the memory index |

Not for: deliverables, drafts, anything that does not change operational files.

## The dry run (required)

### 1. Items to REMOVE exist

For each entry the amendment removes: is it there? If any is missing, the amendment is partly
obsolete. Halt and investigate.

### 1b. Permission-rule syntax

The runtime may **silently ignore** permission entries with invalid syntax: the JSON validates,
the matcher rejects the entry at run time with no fatal error, and the defence is off with no
visible warning.

Valid forms: wildcard `Bash(<verb> */<path>/*)`; prefix `Bash(<verb prefix>:*)` -- `:*` **only at
the end**; exact `Bash(<full command>)`. Invalid: `:*` in the middle, `:*` twice.

```bash
grep -nE 'Bash\([^)]*:\*[^)]+\)' <settings file>     # :* not at the end -> STRUCTURAL FAIL
grep -nE 'Bash\([^)]*\*[^)]*:\*\)' <settings file>    # mixed form -> suspect, confirm before apply
```

**After applying (required):** restart the runtime; run the runtime's own settings diagnostic
from a terminal and require zero invalid-rule warnings; then a smoke battery -- at least one
command that must be BLOCKED and one that must be ALLOWED. The diagnostic validates syntax; the
smoke validates intent; neither is enough alone.

⚠️ **A rule that names an external tool inherits that tool's rate of change.** In this
deployment the diagnostic step pointed at an interactive command that, in a later runtime
release, became a model-guided checkup with no permission-syntax check at all. The step ran four
times in two weeks and validated nothing, in silence -- the very failure mode it existed to
catch. Re-check the tool when the runtime updates.

### 2. Items to ADD are absent

For each entry the amendment adds: is it already there? If more than half are, the amendment is
materially applied: halt and mark it superseded.

### 3. Structural assumptions hold

For each structure the amendment assumes ("the deny block does not exist"): assert it. If an
assumption fails, the amendment was built on stale state: halt and re-assess.

### 4. Overlapping pending deliverables

List deliverables still pending review that touch the same scope. If any, check for overlap.

### 5. Recent approvals

List what was approved in the last 24 hours that touches the same file: a recent approval may
already have made the amendment obsolete.

## Outcome

| Result | Action |
|---|---|
| **PASS** | proceed to the normal apply plan (backup, runbook) |
| **DRIFT** | halt; mark superseded, ask the author for a mini-amendment, or re-derive it from the current state |
| **STRUCTURAL FAIL** | halt; return to the author for a full revision |
