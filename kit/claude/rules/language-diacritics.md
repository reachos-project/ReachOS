# Writing language and diacritics -- REQUIRED (example: a language with accents)

**Applies to:** every agent that writes in `{{PREFERRED_LANGUAGE}}`.
**Enforced by:** `.claude/hooks/language_gate.py` on new Markdown text, with the locale file named
in `language_gate.locale_file` (two examples: `tools/locales/pt.example.json`, Portuguese, and
`tools/locales/el.example.json`, Greek).

---

## Principle

Content written in a language with diacritics **uses its diacritics**. Writing it without them
(the habit of typing on a keyboard set for another language) is forbidden in any deliverable,
even an internal one. This overrides any habit inherited from agent files written without
accents: agent files are instructions, not output models.

## The language variant

Fix the variant (for example European vs Brazilian Portuguese, British vs American English) and
the spelling convention, and write them here. Where two spellings are both correct, the rule names
the one the user uses.

## Verification before delivery

1. Re-read the document.
2. Run the verifier on it (the gate's predicate, or your own checker) -- a count of lines that
   contain an accent is **not** a measure of accentuation: it depends on formatting, and a text
   with dozens of unaccented words spread across a few accented lines passes it.
3. If it fails, rewrite before delivering.

## Exceptions

Content in another language; proper names without accents at the source; international technical
terms; code blocks (variables, commands, paths); literal quotations.

## What the gate does and does not catch

It judges **only the lines a write adds**, and only above a minimum of about 60 words; below that
it lets the text through. It catches "a block written without accents", not "one accent
forgotten in one word". A bilingual document can escape it when a long block in another language
sits next to the unaccented one. A homograph -- a word that is correct both with and without its
accent (Greek `που`/`πού`, Portuguese `esta`/`está`) -- is never judged, so a slip on one passes.
Those limits belong to the predicate, and are declared, not hidden.
