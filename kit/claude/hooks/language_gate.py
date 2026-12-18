#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""language_gate.py -- PreToolUse (Write|Edit) on Markdown: refuse NEW prose written in the
configured language without its diacritics.

WHY: some languages lose meaning without their accents, and a model writing them at speed drops
the accents in whole paragraphs. A rule saying "always write the accents" was in force and was
not enough; a verification script existed and had no trigger. An instrument with no trigger is
worse than none: its existence suppresses the doubt ("accents are covered, there is a script")
while covering nothing. This hook is the trigger.

OFF UNTIL CONFIGURED: set `language_gate.locale_file` in .claude/reachos-kit.json to a locale file
(two examples: kit/tools/locales/pt.example.json, Portuguese, and kit/tools/locales/el.example.json,
Greek). Without one, the hook does nothing.

WHAT IT JUDGES: the DELTA, not the file. Only the lines the write ADDS are judged.
Measured in one deployment, over about a thousand real Markdown files written in three weeks:
judging the WHOLE file blocked 15.6 % of writes, nearly all for legacy debt rather than for the
act in progress -- appending a perfectly accented paragraph to such a file was still refused.
A gate that refuses the correct edit because of text already there is switched off in its first
week, and leaves behind the belief that something is covered. Judging only the added lines, that
same case passes.

THE PREDICATE, on the added lines with fenced code blocks removed:
  1. at least `min_letters` letters (below that nothing is decided: the gate lets it pass);
  2. the text is in the configured language: the share of its words found in the locale's
     `markers` is at least `min_marker_ratio`;
  3. then it FAILS if it holds `max_wrong_forms` or more of the locale's `forms` written without
     their diacritics, or if diacritics are rarer than `min_density` of its letters.
The text is normalised to NFC first, so an accent typed as a separate combining mark counts. With
`skip_all_caps: true` in the locale, words written entirely in capitals are left out of the
judgement (Greek drops the accent on them by rule).

DECLARED LIMITS (properties of the predicate, measured in the deployment it comes from):
  * a single missing accent in one word is not caught -- the gate catches "a block written
    without accents", not "one accent forgotten";
  * a bilingual document can escape: a long block in another language beside unaccented text
    moves the language share below the threshold.

OVERRIDE, anchored and with a reason: a line in the added text that reads
    <!-- LANGUAGE-OVERRIDE: <a reason of at least 20 characters> -->
lets the write through and prints the reason. Anchored to the start of a line so that prose that
merely mentions the marker does not open it.

CONTRACT: exit 0 = let through; exit 2 = refuse, stderr goes to the model. FAIL-OPEN on anything
else (unreadable input, missing locale file, exception): a gate on every Markdown write must not
hold the session because of its own bug.
"""
import difflib
import json
import os
import re
import sys
import unicodedata

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _reachos  # noqa: E402

RE_OVERRIDE = re.compile(r"(?m)^[ \t]{0,3}<!--[ \t]*LANGUAGE-OVERRIDE:[ \t]*(.{20,}?)[ \t]*-->[ \t]*$")
RE_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
RE_INLINE = re.compile(r"`[^`\n]*`")
RE_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def load_locale(cfg):
    sec = _reachos.section(cfg, "language_gate")
    path = _reachos.resolve(cfg, sec.get("locale_file"))
    if not path or not os.path.isfile(path):
        return sec, None
    with open(path, encoding="utf-8") as fh:
        loc = json.load(fh)
    return sec, loc if isinstance(loc, dict) else None


def in_scope(cfg, sec, path):
    if not path.lower().endswith((".md", ".markdown")):
        return False
    norm = path.replace("\\", "/")
    if any(x in norm for x in sec.get("exclude") or []):
        return False
    root = cfg["root"].replace("\\", "/").rstrip("/") + "/"
    if not norm.startswith(root):
        return False
    rel = norm[len(root):]
    return any(rel == s or rel.startswith(s) for s in sec.get("scope") or [])


def after_write(ti, path):
    """(text before, text after) of the write. None after = cannot tell."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            before = fh.read()
    except OSError:
        before = ""
    if ti.get("content") is not None:
        return before, str(ti["content"])
    new, old = ti.get("new_string"), ti.get("old_string")
    if new is None:
        return before, None
    if before and old:
        return before, before.replace(old, new, 1)
    return before, new


def added_lines(before, after):
    return "\n".join(l[2:] for l in difflib.ndiff(before.splitlines(), after.splitlines()) if l.startswith("+ "))


def judge(text, loc, min_letters):
    """Returns None (pass / undecided) or a list of findings (fail)."""
    # NFC first: text typed or pasted in decomposed form (a base letter followed by a combining
    # accent) would otherwise split words at the accent and count no diacritic at all.
    prose = unicodedata.normalize("NFC", RE_INLINE.sub(" ", RE_FENCE.sub(" ", text)))
    raw = RE_WORD.findall(prose)
    if loc.get("skip_all_caps"):
        # Some languages (Greek) drop the accent on words written entirely in capitals; those
        # words are not judged, and their letters do not count towards the density.
        raw = [w for w in raw if not (len(w) > 1 and w.isupper())]
    letters = [c for w in raw for c in w]
    if len(letters) < min_letters:
        return None
    words = [w.lower() for w in raw]
    if not words:
        return None
    markers = {m.lower() for m in loc.get("markers") or []}
    if sum(1 for w in words if w in markers) / len(words) < float(loc.get("min_marker_ratio") or 0.04):
        return None  # not this language, or not enough of it to decide
    forms = {unicodedata.normalize("NFC", a).lower(): b for a, b in loc.get("forms") or []}
    wrong = {}
    for w in words:
        if w in forms:
            wrong[w] = wrong.get(w, 0) + 1
    diacritics = set(unicodedata.normalize("NFC", loc.get("diacritics") or ""))
    density = sum(1 for c in letters if c.lower() in diacritics) / len(letters)
    findings = []
    if sum(wrong.values()) >= int(loc.get("max_wrong_forms") or 2):
        findings += ["%s -> %s (x%d)" % (w, forms[w], n) for w, n in sorted(wrong.items(), key=lambda x: -x[1])[:12]]
    if density < float(loc.get("min_density") or 0.005):
        findings.append("diacritic density %.3f %% (floor %.3f %%)" % (density * 100, float(loc.get("min_density") or 0.005) * 100))
    return findings or None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return 0
    try:
        cfg = _reachos.config()
        sec, loc = load_locale(cfg)
        if loc is None:
            return 0  # not configured
        ti = data.get("tool_input") or {}
        path = ti.get("file_path") or ""
        if not path or not in_scope(cfg, sec, os.path.abspath(path)):
            return 0
        before, after = after_write(ti, path)
        if after is None:
            return 0
        delta = added_lines(before or "", after)
        if not delta.strip():
            return 0
        m = RE_OVERRIDE.search(delta)
        if m:
            sys.stderr.write("[language-gate] override accepted: %s\n" % m.group(1).strip()[:120])
            return 0
        found = judge(delta, loc, int(sec.get("min_letters") or 300))
        if not found:
            return 0
        sys.stderr.write(
            "[language-gate] REFUSED: the NEW text in %s is %s written without its diacritics.\n"
            "%s\n\n"
            "What to do: rewrite the new text with the accents of %s.\n"
            "If it is not prose (terminal output, a literal quotation, a pasted log), put it in a fenced\n"
            "code block -- code blocks are not judged, and that is the right markup for it.\n"
            "If it really must stay as it is, add one line to the new text:\n"
            "  <!-- LANGUAGE-OVERRIDE: <a reason of at least 20 characters> -->\n"
            "Only the ADDED text was judged; what was already in the file does not count.\n"
            % (os.path.basename(path), loc.get("language") or "the configured language",
               "\n".join("  - " + f for f in found), loc.get("language") or "that language"))
        return 2
    except Exception:  # noqa: BLE001 -- fail open
        return 0


if __name__ == "__main__":
    sys.exit(main())
