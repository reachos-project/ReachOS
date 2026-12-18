#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Modification notice (Apache-2.0 s4(b)): newly written for ReachOS; implements a mechanism
# that descends from freskhu/genesis (Apache-2.0). No upstream file is reproduced. See NOTICE.
"""quality_check.py -- the minimal mechanical verifier behind the quality-gate skill.

The skill holds the judgement; this holds the checks a script can decide. Four checks, each a
sub-command, each on ONE file:

  adjacent-dupes FILE   a paragraph (> 10 chars) identical to the next one -- the classic residue
                        of a document conversion that emits a caption twice
  refs-check FILE       Markdown links and images to LOCAL targets that do not exist; in-file
                        anchors (#section) that match no heading
  format-check FILE     Markdown tables whose rows have the wrong number of cells, a header and
                        delimiter that disagree, and a code fence that is never closed
  hallmarks FILE        typical machine-writing residue: lines of `***`, bullets typed as the
                        bullet character, and the stock phrases in HALLMARK_PHRASES
  all FILE              every check above, one line each

EXIT CODES -- read the code, not only the text:
  0  examined and conforming (or nothing to examine: printed as N/A)
  1  examined, there is a finding                    -> a BLOCKING item fails
  2  usage error -- it never ran                     -> fix the call and repeat
  3  NOT MEASURED: there is matter and it was not examined (for example a format these checks do
     not read). It is neither PASS nor FAIL: the item does not score, and the recommendation
     cannot be SHIP while it stands. A verifier that approved what it never examined is the
     failure this code exists to prevent.

Only Markdown is examined. Any other format returns 3 with the reason, never 0.
"""
import os
import re
import sys
import unicodedata

HALLMARK_PHRASES = [
    "Certainly!", "Of course!", "I'd be happy to", "It is important to note that", "In conclusion,",
    "As an AI", "I hope this helps",
]
MD = (".md", ".markdown")


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def without_code(text):
    """Text with fenced code blocks blanked (line numbers kept)."""
    out, fence = [], False
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            out.append("")
            continue
        out.append("" if fence else line)
    return out


def adjacent_dupes(path, text):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text)]
    hits = [p[:80] for a, p in zip(paras, paras[1:]) if len(p) > 10 and a == p]
    return hits


def slug(h):
    h = unicodedata.normalize("NFKD", h.strip().lower())
    h = "".join(c for c in h if not unicodedata.combining(c))
    return re.sub(r"[^\w\- ]", "", h).replace(" ", "-")


def refs_check(path, text):
    lines = without_code(text)
    body = "\n".join(lines)
    anchors = {slug(m.group(1)) for m in re.finditer(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", body)}
    hits = []
    for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", body):
        target = m.group(1)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
            continue  # http:, mailto:, etc. -- not local
        if target.startswith("#"):
            if slug(target[1:]) not in anchors:
                hits.append("anchor %s" % target)
            continue
        local = target.split("#", 1)[0]
        if local and not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(path)), local)):
            hits.append("missing %s" % local)
    return hits


def cells(row):
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return len(re.split(r"(?<!\\)\|", row))


def format_check(path, text):
    hits, raw = [], text.splitlines()
    fences = sum(1 for l in raw if re.match(r"^\s*(```|~~~)", l))
    if fences % 2:
        hits.append("a code fence is never closed")
    lines = without_code(text)
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            n = cells(lines[i])
            if cells(lines[i + 1]) != n:
                hits.append("L%d header has %d cells, delimiter %d" % (i + 1, n, cells(lines[i + 1])))
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                if cells(lines[j]) != n:
                    hits.append("L%d has %d cells, header %d" % (j + 1, cells(lines[j]), n))
                j += 1
            i = j
        else:
            i += 1
    return hits


def hallmarks(path, text):
    hits = []
    for n, line in enumerate(without_code(text), 1):
        if re.match(r"^\s*\*{3,}\s*$", line):
            hits.append("L%d `***` separator" % n)
        if line.lstrip().startswith("•"):
            hits.append("L%d bullet typed as the bullet character" % n)
        for p in HALLMARK_PHRASES:
            if p.lower() in line.lower():
                hits.append("L%d stock phrase %r" % (n, p))
    return hits


CHECKS = {"adjacent-dupes": adjacent_dupes, "refs-check": refs_check, "format-check": format_check,
          "hallmarks": hallmarks}


def run(name, path):
    if not os.path.isfile(path):
        print("%s: usage error -- no such file: %s" % (name, path))
        return 2
    if not path.lower().endswith(MD):
        print("%s: NOT MEASURED -- only Markdown is examined; %s was not read" % (name, os.path.basename(path)))
        return 3
    hits = CHECKS[name](path, read(path))
    if hits:
        print("%s: FAIL -- %s" % (name, "; ".join(hits[:12])))
        return 1
    print("%s: PASS" % name)
    return 0


def main(argv):
    if len(argv) != 3 or argv[1] not in list(CHECKS) + ["all"]:
        print(__doc__)
        return 2
    if argv[1] != "all":
        return run(argv[1], argv[2])
    codes = [run(n, argv[2]) for n in CHECKS]
    for c in (2, 1, 3):
        if c in codes:
            return c
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
