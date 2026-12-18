---
name: quality-gate
description: "Mandatory quality checklist before a deliverable goes to the user or to third parties. Nine structural checks (blocking) and three content checks (warnings) on one file, plus two informative checks for analytical documents. Logs the result to the store for monthly tracking."
user-invocable: true
allowed-tools: ["Bash", "Read", "Grep", "Glob"]
disallowed-tools: ["Write", "Edit", "MultiEdit"]
context: fork
---

<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
     that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE. -->

# Quality gate

Implements Rule 4 of the coordinator file: **if it does not pass, it does not ship.** The
judgement lives here; the checks a script can decide live in `tools/quality_check.py`.

## When to run

- **Mandatory** before any deliverable leaves for the user, colleagues, external stakeholders or
  the deliverables folder.
- **Mandatory** for quality-sensitive deliverables (visual, client-facing, publication), with a
  higher bar (below).
- **Optional** for internal drafts and private notes.

## Input

- **Argument 1:** the path of the file to check.
- **Argument 2 (optional):** deliverable type -- `notes`, `docx`, `code`, `report`, `slides`,
  `markdown`, ...

## Exit codes of every scripted check -- read the code, not only the text

| rc | Meaning | How it enters the report | Counts for the /12 score? |
|---|---|---|---|
| `0` | examined, conforming (or nothing to examine: `N/A`) | `PASS` | yes, one point |
| `1` | examined, there is a finding | `FAIL` under **BLOCKING** | yes, zero |
| `2` | usage error -- it never ran | fix the call and repeat | -- |
| `3` | **NOT MEASURED**: there is matter and it was not examined | section **NOT MEASURED** | **does not score** |

⛔ **`rc=3` is neither FAIL nor PASS.** Not FAIL, because no defect was observed -- asserting a
defect you did not measure spends the signal you will need on the day it is real. Not PASS,
because nothing was checked. It is "not approved, reason: not measured". The item does not
score, and the recommendation cannot be SHIP while it stands. Either remove the cause and run
again until it gives 0 or 1, or tell the user that item stays unmeasured, and why. What is never
acceptable is the `3` vanishing from the report.

Why this exists, measured in one deployment: a document in a forbidden font renamed to `.md`
came out `rc=0 SKIP`; another without explicit fonts came out `rc=0 WARN` while saying itself
that it could be inheriting the very default the rule exists to forbid; and the invocation the
skill documented exited with a usage error, so that check had never run as written. A bank of
counterfactual fixtures measured 17/17 on the corrected verifier and 8/17 on the old one -- that
difference is what shows it measures the target and not itself.

## Nine STRUCTURAL checks (blocking)

1. **Naming.** `YYYY-MM-DD_<task-slug>_<descriptor>.<ext>`, in the right folder, unique.
2. **Metadata.** Markdown: **not applicable** (it neither passes nor fails, and leaves the
   denominator) -- the H1 title and the date in the file name already do that job, and a
   front-matter block with no reader was, in the deployment this comes from, satisfied by 3 % of
   deliverables and ignored by whoever ran the gate. A blocking item that passes only when the
   evaluator skips it corrupts the whole score. Exception: memory notes, whose front matter has a
   real reader (see the memory-writing rule). DOCX/PDF: document properties (title, author) --
   blocking; images: alt text when embedded -- blocking.
3. **No adjacent duplicated text.** `python3 tools/quality_check.py adjacent-dupes <file>`.
4. **Images flow.** Each image has a unique caption; no image straight under a heading with no
   text in between, except purely visual documents.
5. **Callout convention, if the coordinator adds interpretation.** Every interpretation box
   carries its own specific source at its end; a legend at the top explains the convention; no
   unmarked interpretation that could be mistaken for the author's voice.
6. **Language and style.** One language variant throughout; correct diacritics; the user's tone;
   no emoji in deliverables beyond the agreed callout markers (code blocks and internal files
   exempt); the house font for documents, if there is one, checked by a script on the source
   format.
7. **Cross-references valid.** `python3 tools/quality_check.py refs-check <file>`. Links, images
   and in-file anchors decide; mentions of paths in prose only inform. ⛔ The judge never
   replaces the rc with its own reading.
8. **Tables and blocks well formed.** `python3 tools/quality_check.py format-check <file>`.
9. **No machine-writing hallmarks.** `python3 tools/quality_check.py hallmarks <file>` for the
   mechanical part (`***` separators, typed bullet characters, stock phrases); read for the rest:
   repetitive parallel structure, unnatural hedging. `---` in Markdown is syntax, not a hallmark.
   Internal files (memories, scripts, logs) are exempt.

## Three CONTENT checks (warnings, not blocking)

10. **Density.** No empty section, no unresolved placeholder.
11. **Actionability.** Follow-up actions have an owner and a date; open questions are marked.
12. **Style.** Coherent with the user's style profile, if one exists.

## Two informative checks (warnings that do NOT count for the /12 score)

13. **Epistemic humility** -- analytical deliverables only (opinions, reports, analyses,
    recommendations): the closing block "Confidence and the boundary of what is known" is
    present. Absent -> WARN, never FAIL.
14. **Decision questions** -- only for an OPINION that supports a decision (a change to a control,
    rule or envelope, or a recommendation the user will adopt). Question 0 ("was this already
    decided? where is the earlier conclusion, and what changed since?") executed and cited, even
    when the search came back empty. Its absence is reported; the gate belongs to the
    coordinator, not to the agent: the opinion is not refused, but it is never reported to the
    user without saying it failed.

⛔ Anti-sycophancy is **not** checked here: it is a norm of interaction, measured by the user's
corrections in periodic audit, never by grepping the artefact.

## Report

```
=== QUALITY GATE: <filename> ===
Type: <type> · Size: <KB>
Structural: X/9 · Content: Y/3 · Total: Z/12

### BLOCKING
- [item] FAIL: reason
### NOT MEASURED
- [item] NOT MEASURED (rc=3): reason -- the item does not score
### WARNINGS
- [item] WARN: reason
### RECOMMENDATION
- SHIP          (>= 10/12, zero blocking, zero not-measured)
- FIX FIRST     (blocking items exist)
- MEASURE FIRST (rc=3 items: remove the cause and repeat, or declare them to the user)
- REVIEW        (warnings only)
```

## When to ship

**At least 10/12 and zero blocking items** (11/12 for quality-sensitive deliverables, plus the
user's visual review before it leaves). Below that: fix, re-run, count the round; after two
rounds, escalate to the user.

## Log

```bash
python3 tools/store.py deliverable-add --filepath "<path>" --type "<type>" \
  --structural <0-9> --content <0-3> --blockers <n> --rounds <n> --tag "<tag>"
```

After the user has seen an approved deliverable, ask once, in one short sentence, for a 1-10
rating; record it with `python3 tools/store.py deliverable-rate --id <id> --rating <1-10>`. If they ignore the question, do not insist: the field stays
empty and is left out of the average. A deliverable scoring 12/12 that the user rates 6/10 is a
signal that the checklist misses something -- that divergence is the point of collecting both.
